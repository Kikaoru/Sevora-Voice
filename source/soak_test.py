"""Run with runtime/python.exe source/soak_test.py after extracting the app.
No microphone and no third party downloads. Exercise the model and DSP in real blocks.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from voice import np, time, F, SR, Converter, Rate, ROOT, read_voice
from audio import read_clip, Device, Sink, State
def rate_test():
    for rate in [16000,32000,44100,48000,96000]:
        d=Rate(rate,SR);u=Rate(SR,rate)
        x=np.sin(2*np.pi*730*np.arange(rate)/rate).astype(F)
        y=np.concatenate([u(d(v)) for v in np.split(x,100)])
        assert len(y)==rate and np.isfinite(y).all() and np.std(y)>.67
        if rate>=32000:
            hi=np.sin(2*np.pi*12400*np.arange(rate)/rate).astype(F)
            assert np.std(d(hi)[120:])<.002
    print('PASS rate conversion and anti-alias')
def sink_test():
    st=State()
    sink=Sink(Device(2,'Speaker','test',48000,2),st,0,8)
    out=np.zeros((480,2),dtype=F)
    sink.put(np.ones(1280,F)*.2)
    sink.callback(out,480,None,False)
    assert np.max(out)>.15
    st.muted=True
    sink.callback(out,480,None,False)
    assert not np.any(out)
    st.muted=False
    for i in range(1000):sink.put(np.zeros(1280,F))
    assert len(sink.data)<=sink.cap
    st.stopped.set()
    sink.callback(out,480,None,False)
    assert not np.any(out)
    print('PASS mute, stop and bounded output')
def soak(quality,seconds,fast=False):
    voices=[read_voice(i) for i in range(3)]
    e=Converter(quality,fast=fast)
    e.warmup(voices[0])
    zero=np.zeros(e.samples,F)
    for _ in range(5):assert not np.any(e.process(zero,voices[0]))
    x=read_clip(ROOT/'samples'/'source.wav')
    sig=np.resize(x,(seconds*SR//e.samples,e.samples))
    t=[]
    peak=0.
    for i,block in enumerate(sig):
        start=time.perf_counter()
        y=e.process(block,voices[(i//101)%3],gate=-54,bright=5)
        t.append(1000*(time.perf_counter()-start))
        assert len(y)==e.samples and np.isfinite(y).all()
        assert e.k.shape[3]<=6*e.gen and len(e.env)==e.gen+7
        assert e.waiting.shape[1]<=e.gen and e.pending.shape[1]<e.gen+4
        peak=max(peak,float(np.max(np.abs(y))))
    assert .1<peak<=.971
    for _ in range(16):y=e.process(zero,voices[0])
    assert not np.any(y)
    a=np.array(t)
    print('PASS','Fast' if fast else 'Quality' if quality else 'Balanced',seconds,'seconds, mean / p50 / p95 / max (ms)',
           np.round([a.mean(),*np.percentile(a,[50,95,100])],2),'RTF',round(a.mean()/(10*e.stride),3),
           'peak',round(peak,3),'missed deadlines',sum(a>10*e.stride))
if __name__=='__main__':
    rate_test()
    sink_test()
    soak(False,170,True)
    for q in [False,True]:soak(q,170)
