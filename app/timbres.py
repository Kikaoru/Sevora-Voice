"""Local enrollment only. Raw recordings are never added to the database."""
import sqlite3, hashlib, contextlib, re
from pathlib import Path
from voice import F, np, ort, MODELS
HASH='24764e4095c917db72078cf8490947a0d623a61e078b72dbfb8efbc8d76f2b46'

def check_model():
    path=MODELS/'speaker.onnx'
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=HASH:
            raise RuntimeError('音色提取模型不完整，请重新解压。')
    return path

def read_reference(path):
    import soundfile as sf
    if Path(path).suffix.lower() not in ('.wav','.mp3'):
        raise ValueError('请选择 WAV 或 MP3 音频。')
    try:
        with sf.SoundFile(str(path)) as f:
            if f.format not in ('WAV','WAVEX','RF64','MP3'): raise ValueError('文件内容不是 WAV 或 MP3。')
            sr=f.samplerate
            if not 8000<=sr<=192000 or not 1<=f.channels<=2:
                raise ValueError('请使用单声道或双声道、8–192 kHz 的录音。')
            x=f.read(sr*60,dtype='float32',always_2d=True)
    except sf.LibsndfileError as exc:
        raise ValueError('音频无法解码，请重新导出 WAV 或 MP3。') from exc
    if len(x)<sr*3:raise ValueError('音频不足 3 秒。建议选 10–20 秒清晰独白。')
    if not np.isfinite(x).all():raise ValueError('音频包含无效采样。')
    x-=x.mean(axis=0)
    peak_channel=x[:,np.argmax(np.mean(x*x,axis=0))]
    y=x.mean(axis=1)
    if np.mean(y*y)<np.mean(peak_channel**2)*.3:y=peak_channel
    if (abs(y)>.998).mean()>.03:raise ValueError('录音削波严重，请换一段音量更低的录音。')
    hop=round(sr*.02)
    power=(y[:len(y)//hop*hop].reshape(-1,hop)**2).mean(axis=1)
    active=power>max(1e-7,np.percentile(power,95)*.0025)
    if active.sum()<100:raise ValueError('有效声音不足 2 秒，请选择清晰、连续的说话录音。')
    width=min(600,len(active))
    scores=np.convolve(active.astype(int),np.ones(width,int),'valid')
    start=int(np.argmax(scores))
    if scores[start]<100:raise ValueError('语音太分散，请换一段连续独白。')
    idx=np.flatnonzero(active[start:start+width])+start
    y=y[max(0,idx[0]-5)*hop:min(len(active),idx[-1]+6)*hop]
    if sr!=16000:
        # Windowed sinc resampling with a cutoff below the smaller Nyquist frequency.
        scale=min(1.,16000/sr)
        half=int(np.ceil(14/scale))
        w=np.kaiser(2*half+1,8)
        src=np.pad(y,(half,half+1))
        out=np.empty(round(len(y)*16000/sr),F)
        for i in range(0,len(out),2048):
            t=np.arange(i,min(i+2048,len(out)))*sr/16000
            j=t.astype(int)
            k=np.arange(2*half+1)[None,:]
            taps=np.sinc((k-half-(t-j)[:,None])*.94*scale)*w
            out[i:i+len(t)]=(src[j[:,None]+k]*taps).sum(1)/taps.sum(1)
        y=out
    return np.ascontiguousarray(y*(.87/np.max(abs(y))),dtype=F)

def extract(path):
    x=read_reference(path)
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=2
    opt.inter_op_num_threads=1
    opt.enable_cpu_mem_arena=False
    opt.add_session_config_entry('session.intra_op.allow_spinning','0')
    model=ort.InferenceSession(str(check_model()),opt,providers=['CPUExecutionProvider'])
    a=model.run(None,{'wave':x[None]})[0]
    if not valid(a):raise ValueError('音色提取失败，请换一段单人录音。')
    return a.copy()

def valid(a):
    return a.shape==(1,256) and a.dtype==F and np.isfinite(a).all() and .01<float(np.linalg.norm(a))<100

class Bank:
    def __init__(self,folder):self.path=folder/'voices.sqlite3'
    @contextlib.contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS voices(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE NOT NULL, data BLOB NOT NULL)')
            with db:yield db
    def load(self):
        if not self.path.exists():return {}
        result={}
        with self.connect() as db:
            for idx,name,data in db.execute('SELECT id,name,data FROM voices ORDER BY id DESC'):
                if not isinstance(data,bytes) or len(data)!=1024:continue
                a=np.frombuffer(data,dtype='<f4').reshape(1,256).copy()
                if valid(a):result[idx+2]=(name,a)
        return result
    def save(self,name,a=None,idx=None):
        name=re.sub(r'\s+',' ',name).strip()
        if not 1<=len(name)<=32:raise ValueError('音色名称请填写 1 到 32 个字符。')
        try:
            with self.connect() as db:
                if idx is None:
                    if not valid(a):raise ValueError('音色数据无效。')
                    return db.execute('INSERT INTO voices(name,data) VALUES (?,?)',(name,a.astype('<f4').tobytes())).lastrowid+2
                if db.execute('UPDATE voices SET name=? WHERE id=?',(name,idx-2)).rowcount!=1:raise ValueError('音色不存在。')
                return idx
        except sqlite3.IntegrityError:raise ValueError('音色名称已存在，请换个名字。') from None
    def delete(self,idx):
        with self.connect() as db:db.execute('DELETE FROM voices WHERE id=?',(idx-2,))
