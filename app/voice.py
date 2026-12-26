"""Stateful, fixed-cadence MeanVC2 streaming. Only NumPy and ONNX Runtime at run time.
See licenses/MeanVC2-NOTICE.txt and source/RESEARCH.md for the model and method.
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
import hashlib
from pathlib import Path
from collections import deque
import math
import time
import numpy as np
import onnxruntime as ort

ort.disable_telemetry_events()
ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / 'models'
F = np.float32
SR = 16000
# Two original graph files differ by 7 bytes. Store the common data only once.
DIFF = {1275:4,1740:8,1873:12,5122729:12,75781601:8,75781633:19,75781688:8}
DIGEST = {
'content_80ms':'74466705219e625223b0584b5aced1fd0bdf1188149c4c09b5a9b1a029d9ff3c',
'content_160ms':'b0fbc32e871eb5fc8d2d5919ca0e53f7ee2840065e0990316bcc181e27203af4',
'dit_40ms':'cf6ccbddf0f9f720bd7958fd4e000220751828151a14807b35d99f4f11be7d3f',
'dit_120ms':'f3b8cd2443ba551237aca056cfe5cb3bb0bd9aa763b0ec623227ea2cbdc9edb3',
'vocoder':'917645908c142d9f0607a3f99dcf6ead81ac9b2dc4de5603b1af407aed32ea78'}

def model_bytes(name):
    if name == 'content_160ms':
        temp = bytearray(model_bytes('content_80ms'))
        for offset, b in DIFF.items():
            temp[offset] = b
        data = bytes(temp)
    else:
        data = (MODELS/(name+'.onnx')).read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST[name]:
        raise ValueError('模型文件不完整，请重新解压。' + name)
    return data

def session(name, threads):
    opt = ort.SessionOptions()
    opt.inter_op_num_threads = 1
    opt.intra_op_num_threads = threads
    opt.log_severity_level = 3
    opt.add_session_config_entry('session.intra_op.allow_spinning','0')
    opt.add_session_config_entry('session.inter_op.allow_spinning','0')
    opt.enable_mem_pattern = False
    return ort.InferenceSession(model_bytes(name), opt, providers=['CPUExecutionProvider'])

def mel_matrix():
    # Kaldi 80-bin log power filterbank, 25 ms Povey / 10 ms step.
    centres = np.linspace(np.log1p(20/700),np.log1p(8000/700),82)
    xx = np.log1p(np.arange(257) * (16000/512/700))
    return np.maximum(0, 1-abs(xx[None,:]-centres[1:-1,None])/(centres[1]-centres[0])).T.copy()
MEL = mel_matrix()
POVEY = np.hanning(400)**0.85
def fbank(signal):
    w = np.lib.stride_tricks.sliding_window_view(signal,400)[::160].astype(np.float64)
    w -= w.mean(axis=1,keepdims=True)
    w[:,1:] -= w[:,:-1]*.97
    w[:,0] *= .03
    z = np.fft.rfft(w*(POVEY*32768),512,axis=1)
    p = (z.real*z.real + z.imag*z.imag) @ MEL
    return np.log(np.maximum(p, np.finfo(F).eps)).astype(F)[None,:,:]

HANN = np.hanning(641)[:-1]
def reconstruct(real, imag):
    # Centre-padded ISTFT, 40 ms frames with 75 percent overlap.
    z = real[0].T.astype(np.complex128)
    z.imag = imag[0].T
    frames = np.fft.irfft(z,n=640,axis=1)*HANN
    out = np.zeros((len(frames)+3,160))
    norm = np.zeros_like(out)
    for i in range(4):
        out[i:i+len(frames)] += frames[:,i*160:(i+1)*160]
        norm[i:i+len(frames)] += HANN[i*160:(i+1)*160]**2
    return (out[2:-2]/norm[2:-2]).reshape(-1).astype(F)

class Rate:
    """Stateful bandlimited rational resampler for integral 10 ms audio packets."""
    def __init__(self, sr_in, sr_out):
        if sr_in%100 or sr_out%100 or min(sr_in,sr_out)<8000:
            raise ValueError('请将音频设备格式设为 48 kHz 或 44.1 kHz。')
        self.in_n, self.out_n = sr_in//100, sr_out//100
        self.bypass = sr_in==sr_out
        if self.bypass: return
        half = int(math.ceil(13*max(1,sr_in/sr_out)))
        n = 2*half+1
        t = np.arange(self.out_n)*(sr_in/sr_out)
        i = np.floor(t).astype(int)
        offsets = np.arange(n)[None,:]
        x = offsets - half - (t-i)[:,None]
        fc = min(1,sr_out/sr_in)*.93
        h = np.sinc(x*fc)*np.kaiser(n,7.7)[None,:]
        self.h = (h/h.sum(axis=1,keepdims=True)).astype(F)
        self.index = i[:,None]+offsets
        self.history = np.zeros(n-1,F)
    def __call__(self,x):
        if self.bypass: return x
        steps,rest = divmod(len(x),self.in_n)
        if rest: raise ValueError('非完整音频块')
        whole = np.concatenate([self.history,x])
        self.history[:] = whole[-len(self.history):]
        out = np.empty((steps,self.out_n),F)
        for j in range(steps):
            out[j] = np.einsum('ij,ij->i',whole[j*self.in_n:][self.index],self.h)
        return out.ravel()

def db(x):
    return float(10*np.log10(1e-12+np.mean(x*x)))

class Converter:
    """One call consumes and emits exactly 40, 80 or 160 ms, including initial silence."""
    def __init__(self, quality=False, threads=1, steps=None, fast=False):
        self.quality = quality
        self.fast = fast and not quality
        self.encoder_frames = 16 if quality else 8
        self.stride = 4 if self.fast else self.encoder_frames
        self.gen = 12 if quality else 4
        self.samples = self.stride*160
        self.asr = session('content_%dms'%(self.encoder_frames*10),threads)
        self.flow = session('dit_%dms'%(self.gen*10),threads)
        self.vocoder = session('vocoder',threads)
        self.steps = steps or (1 if self.fast else 3 if quality else 2)
        self.timeline = np.linspace(1,0,1+self.steps,dtype=F)
        self.fade = np.sin(np.linspace(0,np.pi/2,320,dtype=F))**2
        self.weights = np.tile(np.arange(1,5,dtype=F)/4,self.encoder_frames//4)[None,:,None]
        self.ramp = np.linspace(0,1,160,dtype=F)
        self.reset()
    def reset(self, seed=314):
        self.rng = np.random.default_rng(seed)
        self.history = np.zeros(1360 if self.fast else 720,F)  # 85 ms or 45 ms of overlap
        self.att = np.zeros((6,4,self.encoder_frames//2,128),F)
        self.conv = np.zeros((6,1,256,8),F)
        self.offset = self.encoder_frames//2
        self.prev = None
        if self.fast:
            self.alternate = (self.att.copy(),self.conv.copy(),self.offset,None)
        self.pending = np.empty((1,0,256),F)
        self.noise = None
        self.k = self.v = np.empty((4,1,2,0,64),F)
        self.pos = 0
        # The 120 ms generator yields 1,1,1,2 chunks in each four-hop cycle.
        # Reserve this many frames to smooth the two independent clocks.
        self.waiting = -np.ones((1,0 if self.fast else self.gen,80),F)
        self.context = -np.ones((1,12,80),F)
        self.tail = np.zeros(320,F)
        self.last_sample = 0.
        self.last_gain = 0.
        self.gate_gain = 0.
        self.hold = 0
        self.env = deque([0.0]* (self.gen+7))
        self.oldspk = None
    def encode(self, x):
        u = np.concatenate((self.history,x))
        self.history[:] = u[-len(self.history):]
        if self.offset >= 4000: self.offset = self.encoder_frames//2
        bn,self.att,self.conv = self.asr.run(None,dict(fbank=fbank(u),offset=np.array(self.offset,np.int64),
                                           att_cache=self.att,cnn_cache=self.conv))
        self.offset += self.encoder_frames//4
        before = np.concatenate((bn[:,:1] if self.prev is None else self.prev,bn[:,:-1]),axis=1)
        self.prev = bn[:,-1:].copy()
        # Streaming interpolation has no dependency on the length of an utterance.
        result = np.repeat(before,4,axis=1) + self.weights*np.repeat(bn-before,4,axis=1)
        if self.fast:
            # Two interleaved encoder histories. Each advances by the model's native
            # 80 ms while the paired streams deliver a new observation every 40 ms.
            current = (self.att,self.conv,self.offset,self.prev)
            self.att,self.conv,self.offset,self.prev = self.alternate
            self.alternate = current
            # Centre the conditioning frames and hold only the last lookahead values.
            return np.concatenate((result[:,2:],np.repeat(result[:,-1:],2,axis=1)),axis=1)
        return result
    def emit_mel(self, cond, spk):
        z = self.rng.standard_normal((1,self.gen+4,80),dtype=F)
        if self.noise is not None: z[:,:4] = self.noise
        self.noise = z[:,-4:].copy()
        args = dict(cond=cond,spk=spk,offset=np.array(self.pos,np.int64),k_cache=self.k,v_cache=self.v)
        for i in range(self.steps):
            t,r = self.timeline[i:i+1], self.timeline[i+1:i+2]
            vel,k,v = self.flow.run(None,dict(args,x=z,t=t,r=r))
            z -= (t-r)*vel
        # Bound memory independent of call duration. K and V enter the graph pre-RoPE.
        # Keep complete chunks, then rebase both projections by the same distance.
        n = self.gen*6
        self.k = np.ascontiguousarray(k[:,:,:,-n:,:])
        self.v = np.ascontiguousarray(v[:,:,:,-n:,:])
        self.pos = self.k.shape[3]
        return z[:,:self.gen]
    def synth(self, mel):
        # Recompute a short shared tail using both earlier and newly arrived context.
        full = np.concatenate((self.context,mel),axis=1)
        self.context = full[:,-12:,:].copy()
        arg = np.ascontiguousarray(((full+1)*.5).transpose(0,2,1))
        y = reconstruct(*self.vocoder.run(None,{'mel':arg}))
        cut = y[-self.samples-320:]
        cut[:320] = self.tail*(1-self.fade) + cut[:320]*self.fade
        self.tail = cut[-320:].copy()
        return cut[:-320].copy()
    def process(self,x,spk,gate=-54,gain=0,bright=0):
        if x.shape != (self.samples,) or spk.shape != (1,256):
            raise ValueError('音频帧或音色数据尺寸错误')
        x = np.nan_to_num(np.asarray(x,dtype=F),nan=0.,posinf=0.,neginf=0.)
        x = np.clip(x,-1,1)
        frames = x.reshape(-1,160)
        level = 10*np.log10(np.mean(frames**2,axis=1)+1e-12)
        # Hysteresis, release and a short look-ahead for consonant onsets.
        for vol in level:
            if vol>=gate or (vol>=gate-5 and self.hold>0):
                self.hold=16
            else: self.hold=max(0,self.hold-1)
            self.env.append(1. if self.hold else 0.)
        features = self.encode(x)
        # Fast mode refreshes the four look-ahead frames on each call.
        self.pending = features if self.fast else np.concatenate((self.pending,features),axis=1)
        if self.oldspk is None: self.oldspk = spk
        parts = [self.waiting]
        while self.pending.shape[1] >= self.gen+4:
            self.oldspk = .35*self.oldspk+.65*spk
            parts.append(self.emit_mel(self.pending[:,:self.gen+4],self.oldspk))
            self.pending = self.pending[:,self.gen:]
        combined = np.concatenate(parts,axis=1)
        self.waiting = combined[:,self.stride:].copy()
        y = self.synth(combined[:,:self.stride])
        if not np.isfinite(y).all(): raise RuntimeError('模型输出异常，已停止变声。')
        # A small FIR tilt, gain smoothing, then a soft-knee peak limiter.
        dy = np.diff(y,prepend=F(self.last_sample))
        self.last_sample = y[-1]
        y += F(bright*.003)*dy
        g = 10**(gain/20)
        y *= np.linspace(self.last_gain,g,self.samples,dtype=F)
        self.last_gain = g
        for block in y.reshape(-1,160):
            v = self.env.popleft()
            v = max(v,*list(self.env)[:4])
            next_gain = 1. if v else self.gate_gain*.68
            if next_gain<0.002: next_gain=0.
            block *= self.gate_gain+(next_gain-self.gate_gain)*self.ramp
            self.gate_gain = next_gain
        hot = np.abs(y)>.78
        y[hot] = np.sign(y[hot])*(.78+.19*np.tanh((np.abs(y[hot])-.78)/.19))
        return y
    def warmup(self,spk):
        for _ in range(5): self.process(np.zeros(self.samples,F),spk)
        self.reset()

def read_voice(number):
    a = np.load(MODELS/('voice%d.npy'%number),allow_pickle=False)
    if a.shape != (1,256) or a.dtype != F or not np.isfinite(a).all():
        raise ValueError('请重新解压音色文件')
    return a

def render(engine, signal, spk, settings=None):
    settings = settings or {}
    n=engine.samples
    x=np.pad(signal.astype(F),(0,(-len(signal))%n+n*(6 if engine.fast else 3)))
    times,outs=[],[]
    for block in x.reshape(-1,n):
        t=time.perf_counter()
        outs.append(engine.process(block,spk,**settings))
        times.append((time.perf_counter()-t)*1000)
    return np.concatenate(outs), np.array(times)
