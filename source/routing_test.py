"""Exercise the real UI and stream threads with simulated clocks. Real ORT sessions. No hardware I/O."""
import sys, os, threading, time, tempfile, types
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from audio import Device, ROOT, read_clip, Rate, np, F
from window import QApplication, Mixer, font, QMessageBox
handlers=[]
warnings=[]
class Stream:
    def __init__(self,callback,device,samplerate,channels,blocksize,**rest):
        self.device=device
        self.channels=channels
        self.callback=callback
        self.frames=blocksize
        self.audio=[]
        self.active=False
        self.samples=read_clip(ROOT/'samples'/'source.wav')
        self.samples=Rate(16000,samplerate)(np.resize(self.samples,160*560)).reshape(-1,blocksize)
        self.thread=threading.Thread(target=self.clock,daemon=True)
        handlers.append(self)
    def __enter__(self):
        self.active=True
        self.thread.start()
        return self
    def abort(self):self.active=False
    def __exit__(self,*args):
        self.abort()
        self.thread.join(timeout=1)
    def clock(self):
        i=0
        self.t0=tick=time.perf_counter()
        while self.active:
            y=np.zeros((self.frames,self.channels),F)
            if self.device==0:
                y[:]=self.samples[i%len(self.samples),:,None]
            self.callback(y,self.frames,None,None)
            self.audio.append(y[:,0].copy())
            i+=1
            tick+=.01
            time.sleep(max(0,tick-time.perf_counter()))
sys.modules['sounddevice']=types.SimpleNamespace(InputStream=Stream,OutputStream=Stream,WasapiSettings=lambda **args:None)
a=QApplication([])
a.setStyle('Fusion')
a.setFont(font(14))
devices=([Device(0,'Test Microphone','Windows WASAPI',48000,2,True)],
         [Device(1,'CABLE Input (VB-Audio Virtual Cable)','Windows WASAPI',44100,2),
          Device(2,'Test Headphones','Windows WASAPI',48000,2,True)])
def run_for(duration,until=lambda:False):
    end=time.monotonic()+duration
    while time.monotonic()<end:
        a.processEvents();time.sleep(.008)
        if until():break
def assert_stop():
    run_for(3,lambda:w.job is None)
    assert w.job is None and not warnings,warnings
QMessageBox.warning=lambda *args:warnings.append(args[2])
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'prefs.json'
        w=Mixer(devices,p)
        w.show();run_for(.1)
        assert w.boxes[1].currentData().index==1
        assert w.boxes[2].currentData().index==2
        w.voice.button(2).click();w.sliders[2].setValue(-61)
        assert w.opts().gate==-61 and w.opts().voice==2
        w.defaults()
        w.listen.setChecked(True)
        w.primary.click()
        run_for(12,lambda:w.job is None or w.job.state.phase=='变声中')
        assert w.job is not None,warnings
        run_for(3.)
        assert len(handlers)==3
        print('I/O status',w.job.state.phase,w.job.state.drop,w.job.state.error)
        for h in handlers[:2]:
            assert max(np.abs(np.concatenate(h.audio)))>.1, h.device
        w.mute.click()
        run_for(.6)
        for h in handlers[:2]:
            assert np.max(np.abs(np.concatenate(h.audio[-20:])))==0
        w.mute.click();w.voice.button(1).click();run_for(2.)
        assert np.max(np.abs(np.concatenate(handlers[0].audio[-80:])))>.05
        w.primary.click()
        assert_stop()
        print('PASS live + dual playback + mute + resume + switch + stop')
        handlers.clear()
        w.mode.button(1).click()
        w.test.click()
        run_for(22,lambda:w.job is None)
        assert_stop()
        assert [h.device for h in handlers]==[0,2]
        assert np.max(np.abs(np.concatenate(handlers[1].audio)))>.05
        print('PASS trial to headphones only, quality mode')
        handlers.clear()
        w.demo.click();run_for(1)
        assert [h.device for h in handlers]==[2]
        w.stop();assert_stop()
        print('PASS demo without input and early cancel')
        w.close();run_for(.1)
        assert p.exists() and not any(h.active for h in handlers)
        w=Mixer(([],[]),p)
        assert not w.primary.isEnabled() and not w.test.isEnabled()
        w.close()
        print('PASS settings, missing hardware, stream cleanup')
