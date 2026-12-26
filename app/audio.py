"""Local signal routing. The audio callbacks never run a model or bypass the converter."""
import collections
import contextlib
import ctypes
import dataclasses
import os
from pathlib import Path
import threading
import time
import wave
from voice import SR, F, Rate, Converter, read_voice, db, ROOT, np

@dataclasses.dataclass(frozen=True)
class Device:
    index: int
    name: str
    host: str
    rate: int
    channels: int
    default: bool = False
    @property
    def cable(self):
        return any(v in self.name.lower() for v in ('cable input','cable output','vb-audio','cable in 16ch','cable-in','cable-out','voicemeeter','virtual cable','virtual audio cable'))
    @property
    def key(self):
        return self.host+' | '+self.name
    @property
    def label(self):
        return self.name+'   ·   '+self.host.replace('Windows ','')

def get_devices(refresh=False):
    import sounddevice as sd
    if refresh:
        # PortAudio snapshots the Windows endpoint list at initialization.
        # Called exclusively by the UI, with all worker streams closed.
        sd._terminate()
        sd._initialize()
    result=[]
    hosts=sd.query_hostapis()
    for direction in ['input','output']:
        choices=[]
        for i,d in enumerate(sd.query_devices()):
            host=hosts[d['hostapi']]
            name=host['name']
            n=d['max_'+direction+'_channels']
            if n<1 or 'WDM-KS' in name or 'ASIO' in name: continue
            if os.name=='nt' and name not in ('Windows WASAPI','Windows DirectSound','MME'): continue
            rate=round(d['default_samplerate'])
            if rate<8000 or rate%100 or rate>96000: rate=48000
            choices.append(Device(i,d['name'],name,rate,min(n,2),host['default_'+direction+'_device']==i))
        choices.sort(key=lambda x:('WASAPI' not in x.host,'MME' in x.host,not x.default,x.name))
        result.append(choices)
    return result

def read_clip(path):
    with wave.open(str(path),'rb') as w:
        if w.getnchannels()!=1 or w.getsampwidth()!=2 or w.getframerate()!=SR:
            raise ValueError('示例格式错误')
        data=w.readframes(w.getnframes())
    return np.frombuffer(data,'<i2').astype(F)/32768.

@dataclasses.dataclass(frozen=True)
class Options:
    voice: int = 0
    gain: int = 0
    gate: int = -54
    bright: int = 0

@dataclasses.dataclass(frozen=True)
class Plan:
    action: str
    mic: Device | None
    out: Device | None
    monitor: Device | None
    quality: bool
    extra: bool = False
    fast: bool = False

class State:
    def __init__(self):
        self.phase='正在加载'
        self.mic_db=self.output_db=-120.
        self.time_ms=0.
        self.drop=0
        self.start=time.monotonic()
        self.progress=0.
        self.error=''
        self.finish=False
        self.muted=False
        self.stopped=threading.Event()
        self.status=''
        self.wave=np.zeros(128,F)
        self.deadline=0

class Sink:
    """One nonblocking FIFO per physical clock. Packets are always 10 ms."""
    def __init__(self, device, state, startup, hop):
        self.device=device
        self.state=state
        self.rate=Rate(SR,device.rate)
        self.frames=device.rate//100
        self.data=collections.deque()
        self.padding=startup
        self.cap=startup+hop+7
        self.active=False
        self.dry=False
        self.last=0.
        self.running=False
        self.fade=np.linspace(0,1,max(2,self.frames//4),dtype=F)
    def put(self, y):
        packets=self.rate(y).reshape(-1,self.frames)
        if not self.active:
            self.data.extend([np.zeros(self.frames,F)]*self.padding)
            self.active=True
        self.data.extend(packets)
        if len(self.data)>self.cap:
            # A stalled endpoint must not accumulate minutes of old speech.
            while len(self.data)>self.cap-4:
                try: self.data.popleft()
                except IndexError: break
            self.state.drop+=1
            self.dry=True
    def callback(self, outdata, frames, timing, status):
        outdata.fill(0)
        if frames!=self.frames:
            self.state.error='设备缓冲长度改变，请重新选择设备。'
            self.state.stopped.set()
            return
        if status and self.running: self.state.drop+=1
        try: packet=self.data.popleft()
        except IndexError:
            if self.active and not self.dry and self.running and not self.state.muted and not self.state.stopped.is_set():
                self.state.drop+=1
                outdata[:len(self.fade)] = (self.last*(1-self.fade))[:,None]
            self.dry=True
            self.last=0.
            return
        if self.state.muted or self.state.stopped.is_set():
            self.last=0.
            self.dry=True
            return
        outdata[:]=packet[:,None]
        if self.dry:
            outdata[:len(self.fade)]*=self.fade[:,None]
        self.last=packet[-1]
        self.dry=False

def stream_params(d):
    import sounddevice as sd
    args=dict(device=d.index,samplerate=d.rate,channels=d.channels,blocksize=d.rate//100,
              dtype='float32',latency='low' if 'MME' not in d.host else 'high')
    if 'WASAPI' in d.host: args['extra_settings']=sd.WasapiSettings(auto_convert=True)
    return args

@contextlib.contextmanager
def thread_audio():
    init=False
    if os.name=='nt':
        init=ctypes.windll.ole32.CoInitializeEx(None,0) in (0,1)
        ctypes.windll.winmm.timeBeginPeriod(1)
    try:
        yield
    finally:
        if os.name=='nt':
            ctypes.windll.winmm.timeEndPeriod(1)
            if init: ctypes.windll.ole32.CoUninitialize()

class EnginePool:
    """Used by a single worker at a time. A stopped session never retains signal state."""
    def __init__(self):
        self.engine=None
        self.voices={n:read_voice(n) for n in range(3)}
    def prepare(self,quality,speaker,fast=False):
        if self.engine is None or self.engine.quality!=quality or self.engine.fast!=fast:
            self.engine=None
            self.engine=Converter(quality,fast=fast)
            self.engine.warmup(self.voices[speaker])
        self.engine.reset()
        return self.engine

class Run(threading.Thread):
    def __init__(self,plan,options,pool):
        super().__init__(daemon=True,name='Audio')
        self.plan=plan
        self.options=options
        self.pool=pool
        self.state=State()
        self.incoming=collections.deque(maxlen=64)
        self.event=threading.Event()
        self.last_mic=0.
    def stop(self):
        self.state.stopped.set()
        self.event.set()
    def capture(self,indata,frames,timing,status):
        st=self.state
        if st.stopped.is_set(): return
        if status or len(self.incoming)==self.incoming.maxlen: st.drop+=1
        if frames!=self.plan.mic.rate//100:
            st.error='输入设备不支持当前帧长，请试用另一个音频接口。'
            self.stop()
            return
        data=indata.copy() if not st.muted else np.zeros_like(indata)
        self.incoming.append(data)
        self.last_mic=time.monotonic()
        self.event.set()
    def show_signal(self,y):
        self.state.output_db=db(y)
        self.state.wave=y[np.linspace(0,len(y)-1,128,dtype=int)].copy()
    def play(self,clip):
        """Play an already-converted clip only to the preview endpoint."""
        import sounddevice as sd
        st=self.state
        if st.stopped.is_set(): return
        d=self.plan.monitor
        if not d or d.cable: raise ValueError('请先选择试听用的耳机。')
        sink=Sink(d,st,0,len(clip)//160+8)
        clip=np.pad(clip,(0,(-len(clip))%160+1600))
        sink.put(clip*.72)
        n=len(sink.data)
        st.phase='正在回放'
        st.progress=0.
        with sd.OutputStream(callback=sink.callback,**stream_params(d)) as stream:
            while sink.data and not st.stopped.wait(.02):
                if not stream.active: raise RuntimeError('试听设备已断开。')
                p=n-len(sink.data)
                st.progress=p/n
                self.show_signal(clip[max(0,p-4)*160:(p+1)*160])
            if st.stopped.is_set(): stream.abort()
            else: st.stopped.wait(.1)
    def run(self):
        try:
            with thread_audio():
                if self.plan.action=='demo':
                    key=self.options.voice
                    if key<3:
                        self.play(read_clip(ROOT/'samples'/('sample%d.wav'%key)))
                    else:
                        self.state.phase='生成示例'
                        e=self.pool.prepare(False,key)
                        x=read_clip(ROOT/'samples'/'source.wav')
                        x=np.pad(x,(0,(-len(x))%e.samples+3*e.samples))
                        parts=[]
                        for b in x.reshape(-1,e.samples):
                            if self.state.stopped.is_set():return
                            parts.append(e.process(b,self.pool.voices[key]))
                        self.play(np.concatenate(parts))
                else:
                    self.capture_and_convert()
        except Exception as e:
            if not self.state.stopped.is_set():
                self.state.error=str(e) or type(e).__name__
        finally:
            self.incoming.clear()
            if self.pool.engine is not None: self.pool.engine.reset()
            self.state.finish=True
    def capture_and_convert(self):
        import sounddevice as sd
        p,st=self.plan,self.state
        test=p.action=='test'
        if not p.mic: raise ValueError('找不到麦克风，请先连接输入设备。')
        if test and (not p.monitor or p.monitor.cable): raise ValueError('请先选择试听耳机。')
        if not test and not p.out: raise ValueError('请选择一个输出设备。')
        if not test and p.mic.cable and p.out.cable: raise ValueError('请用真实麦克风输入，避免虚拟声卡回路。')
        e=self.pool.prepare(p.quality,self.options.voice,p.fast)
        if st.stopped.is_set(): return
        st.deadline=e.stride*10
        rate=Rate(p.mic.rate,SR)
        outs=[] if test else [p.out]
        if not test and p.monitor and not p.monitor.cable and p.monitor.index!=p.out.index:
            outs.append(p.monitor)
        pad=(5 if p.quality else 3)+(6 if p.extra else 0)
        sinks=[Sink(d,st,pad,e.stride) for d in outs]
        clips=[]
        with contextlib.ExitStack() as resources:
            streams=[]
            for sink in sinks:
                try:
                    streams.append(resources.enter_context(sd.OutputStream(callback=sink.callback,**stream_params(sink.device))))
                    sink.running=True
                except Exception as exc:
                    raise RuntimeError('无法打开输出设备 '+sink.device.name+'。请尝试 48 kHz 的 WASAPI 设备。\n'+str(exc)) from exc
            try:
                self.last_mic=time.monotonic()
                mic=resources.enter_context(sd.InputStream(callback=self.capture,**stream_params(p.mic)))
                streams.append(mic)
            except Exception as exc:
                raise RuntimeError('无法打开麦克风。请检查 Windows 麦克风权限或切换音频接口。\n'+str(exc)) from exc
            st.phase='请说话' if test else '变声中'
            st.start=time.monotonic()
            count=0
            loudest=-120.
            was_muted=False
            while not st.stopped.is_set():
                if not all(s.active for s in streams) or time.monotonic()-self.last_mic>2.5:
                    raise RuntimeError('音频设备已断开或没有响应。请刷新设备后重试。')
                if len(self.incoming)<e.stride:
                    self.event.wait(.06)
                    self.event.clear()
                    continue
                if len(self.incoming)>e.stride*2+3:
                    while len(self.incoming)>e.stride: self.incoming.popleft()
                    e.reset()
                    st.drop+=1
                packets=[self.incoming.popleft() for _ in range(e.stride)]
                raw=np.concatenate(packets,axis=0)
                x=raw[:,0]
                if raw.shape[1]>1:
                    other=raw[:,1]
                    mix=(x+other)*.5
                    if np.dot(mix,mix)>.15*max(np.dot(x,x),np.dot(other,other)): x=mix
                    elif np.dot(x,x)<np.dot(other,other): x=other
                x=rate(x)
                st.mic_db=db(x)
                loudest=max(st.mic_db,loudest)
                if st.muted or was_muted:
                    if not was_muted or not st.muted:
                        e.reset()
                        self.incoming.clear()
                        for sink in sinks: sink.data.clear()
                    x.fill(0.)
                was_muted=st.muted
                opt=self.options
                t=time.perf_counter()
                y=e.process(x,self.pool.voices[opt.voice],gate=opt.gate,gain=opt.gain,bright=opt.bright)
                ms=(time.perf_counter()-t)*1000
                st.time_ms=.8*st.time_ms+.2*ms if st.time_ms else ms
                if st.muted: y.fill(0.)
                self.show_signal(y)
                for sink in sinks: sink.put(y)
                if test:
                    count+=len(y)
                    clips.append(y)
                    st.progress=min(1.,count/(5*SR))
                    if count>=5*SR: break
            for sink in sinks: sink.running=False
            for stream in streams:
                try: stream.abort()
                except Exception: pass
        self.incoming.clear()
        if test and not st.stopped.is_set():
            if loudest<self.options.gate-2:
                raise RuntimeError('没有检测到说话声。请检查麦克风，或把静音门限调低。')
            for _ in range(6 if p.fast else 3):
                clips.append(e.process(np.zeros(e.samples,F),self.pool.voices[self.options.voice],
                                       self.options.gate,self.options.gain,self.options.bright))
            self.play(np.concatenate(clips))
