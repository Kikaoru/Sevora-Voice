"""Windows entry point and optional offline self-test."""
from pathlib import Path
import sys
import os
import traceback

ROOT=Path(__file__).resolve().parents[1]
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ.pop('SD_ENABLE_ASIO',None)
if os.name=='nt':
    # Keep the packaged Qt plug-ins separate from system-wide Python and Qt installs.
    base=ROOT/'runtime'
    qt=base/'Lib'/'site-packages'/'PySide6'
    if (qt/'plugins'/'platforms'/'qwindows.dll').exists():
        os.environ['QT_PLUGIN_PATH']=str(qt/'plugins')
        os.environ['QT_QPA_PLATFORM_PLUGIN_PATH']=str(qt/'plugins'/'platforms')
        os.environ['QT_QPA_PLATFORM']='windows'
        os.environ['PATH']=str(base)+os.pathsep+os.environ.get('PATH','')
        _dll_handles=[os.add_dll_directory(str(f)) for f in [base,qt,qt.parent/'shiboken6']]
if __name__=='__main__' and sys.stdout is None:
    sys.stdout=open(os.devnull,'w')
if __name__=='__main__' and sys.stderr is None:
    sys.stderr=open(os.devnull,'w')

def check():
    from timbres import check_model
    check_model()
    import soundfile as sf
    assert "MP3" in sf.available_formats()
    import platform
    import sounddevice as sd
    import numpy as np
    import onnxruntime as ort
    from audio import get_devices,read_clip
    from voice import Converter,render,read_voice
    from PySide6 import __version__ as qtversion
    from window import Mixer
    print('Sevora Voice   /   Offline diagnostics')
    print(platform.platform(),'Python',sys.version.split()[0],'Qt',qtversion)
    print('NumPy',np.__version__,'ONNX Runtime',ort.__version__,sd.get_portaudio_version()[1])
    ins,outs=get_devices()
    print('Input endpoints',len(ins),'output endpoints',len(outs))
    print('VB-CABLE output route available:',any('cable input' in d.name.lower() for d in outs))
    print('No microphone recording is used in this test.')
    sample=read_clip(ROOT/'samples'/'source.wav')
    for i in range(3):read_voice(i)
    for name,q,fast in [("Fast",False,True),("Balanced",False,False),("Quality",True,False)]:
        e=Converter(q,fast=fast)
        e.warmup(read_voice(0))
        y,t=render(e,sample,read_voice(0))
        peak=float(np.abs(y).max())
        if not np.isfinite(y).all() or peak<.01 or peak>1:raise RuntimeError('Invalid conversion output')
        rtf=t.mean()/(e.stride*10)
        print('Mode',name,'  ms per block (mean / p95)  %.1f / %.1f'%(t.mean(),np.percentile(t,95)),
              '  RTF %.2f'%rtf,'  Peak %.2f'%peak,flush=True)
        if rtf>=1: print('Warning: processing slower than real time.')
        del e
    print('PASS - offline neural conversion. Physical audio devices were not opened.')
    return 0

def start():
    if '--check' in sys.argv:return check()
    from window import QApplication,Mixer,font
    app=QApplication(sys.argv)
    app.setApplicationName('Sevora Voice')
    app.setStyle('Fusion')
    app.setFont(font(14))
    main=Mixer()
    main.show()
    return app.exec()

if __name__=='__main__':
    try:
        sys.exit(start())
    except Exception as e:
        if '--check' in sys.argv or os.name!='nt':raise
        import ctypes
        failure=traceback.format_exc()
        try:
            log=Path(os.environ['LOCALAPPDATA'])/'Sevora Voice'/'startup-error.txt'
            log.parent.mkdir(parents=True,exist_ok=True)
            log.write_text(failure,encoding='utf-8')
            hint='\n详细信息见 '+str(log)
        except OSError:hint=''
        ctypes.windll.user32.MessageBoxW(None,'启动失败。请完整解压后再试。\n'+str(e)[:400]+hint,'Sevora Voice',16)
        sys.exit(3)
