"""Optional build utility, not used by the app.
Install sherpa-onnx 2.0.4, scipy, numpy and onnxruntime; extract the Kokoro archive.
Arguments: path to kokoro-multi-lang-v1_1, path to Moonbox int8/speaker.onnx,
and an empty output folder. No private reference audio needed.
"""
from pathlib import Path
import sys, wave
import sherpa_onnx as sh
import onnxruntime as rt
from scipy.signal import resample_poly
import numpy as np

d, model, dest = map(Path,sys.argv[1:])
dest.mkdir(exist_ok=True,parents=True)
cfg=sh.OfflineTtsKokoroModelConfig(model=str(d/'model.onnx'),voices=str(d/'voices.bin'),
    tokens=str(d/'tokens.txt'),lexicon=str(d/'lexicon-zh.txt'),data_dir=str(d/'espeak-ng-data'),dict_dir=str(d/'dict'))
tts=sh.OfflineTts(sh.OfflineTtsConfig(model=sh.OfflineTtsModelConfig(kokoro=cfg,num_threads=3)))
op=rt.SessionOptions()
op.intra_op_num_threads=3
speaker=rt.InferenceSession(str(model),op,providers=['CPUExecutionProvider'])
for i,sid in enumerate([6,8,12,62]):
    text=('嗨，能听到我说话吗？等一下，我戴上耳机，咱们就可以一起开黑了。' if sid==62
          else '你好，今天的天气真不错。要不要去外面走走？听说山下新开了一家咖啡店，坐在窗边就能看到落日。')
    audio=tts.generate(text,sid=sid,speed=1.04)
    y=resample_poly(np.asarray(audio.samples,np.float32),2,3)
    y*=.85/np.max(np.abs(y))
    pcm=np.floor(y*32768).astype('<i2')
    if sid==62:
        with wave.open(str(dest/'source.wav'),'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm.tobytes())
    else:
        v=speaker.run(None,{'wave':pcm[None].astype(np.float32)/np.float32(32767)})[0]
        np.save(dest/('voice%d.npy'%i),v)
