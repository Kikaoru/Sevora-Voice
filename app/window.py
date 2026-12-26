"""Sevora Voice desktop interface."""
import os, json, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QSize, QUrl, QStandardPaths
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication,QWidget,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QSlider,QCheckBox,QButtonGroup,QSizePolicy,QDialog,QTextBrowser,QMessageBox,QScrollArea)
from visual import font,icon,Select,Display,VoiceButton,NAMES,WORDS,FONT
from audio import State,Run,Options,Plan,EnginePool,get_devices,ROOT

STYLE="""
QWidget { color:#edf2ff; font-size:14px; }
QWidget#main, QDialog, QMessageBox, QWidget#inner, QScrollArea { background:#0e1627; border:none; }
QFrame#panel { background:#182339; border:1px solid #2a3954; border-radius:16px; }
QLabel { background:transparent; border:0; }
QPushButton { background:#202e49; color:#e5ecfa; font-weight:500; border-radius:10px; padding:5px 13px; border:1px solid #344564; }
QPushButton:hover { background:#2a3d5d; border-color:#586f97; }
QPushButton:pressed { background:#314567; }
QPushButton:focus { border-color:#7e9df0; }
QPushButton:disabled { color:#8291aa; background:#172338; border-color:#24314a; }
QPushButton#start { background:#9eadff; color:#101e40; font-size:16px; font-weight:600; border:none; }
QPushButton#start:hover { background:#b6c1ff; }
QPushButton#start:pressed { background:#8799ed; }
QPushButton#start:disabled { background:#43527b; color:#a6b8db; }
QPushButton#stop { background:#ffb3b4; color:#482534; font-size:16px; font-weight:600; border:none; }
QPushButton#stop:hover { background:#ffd0ce; }
QPushButton#small { padding:2px 5px; color:#a7bdee; border:none; border-radius:6px; background:transparent; font-size:13px; }
QPushButton#small:hover { background:#293957; color:#d0e0ff; }
QPushButton#small:disabled { color:#6d7d98; }
QPushButton#mode { border-radius:8px; background:#111a2e; color:#a5b4cd; border:1px solid #2b3851; padding:3px 8px; font-size:13px; }
QPushButton#mode:checked { background:#334775; color:#e0e8ff; border:1px solid #526fae; }
QPushButton#mode:hover { border-color:#7b8dcb; }
QPushButton#mute:checked { background:#633849; border-color:#e3919c; }
QCheckBox { spacing:7px; color:#b9c8e1; font-size:12px; background:transparent; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid #506180; background:#111d32; border-radius:5px; }
QCheckBox::indicator:checked { background:#90a9ff; border:3px solid #394f80; width:10px; height:10px; }
QCheckBox:disabled { color:#8190ac; }
QSlider { min-height:18px; background:transparent; }
QSlider::groove:horizontal { height:5px; border:0; background:#32415e; border-radius:2px; }
QSlider::sub-page:horizontal { background:#91a7fd; border-radius:2px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0px; background:#e4ebff; border-radius:7px; }
QSlider::handle:horizontal:hover { background:#a0fff1; }
QSlider::handle:horizontal:disabled { background:#7d8ead; }
QComboBox { background:#111a2d; border:none; }
QComboBox QAbstractItemView, QAbstractItemView { background:#17243c; color:#e0eaff; padding:5px; border:1px solid #465675; outline:none; selection-background-color:#334b78; selection-color:white; }
QAbstractItemView::item { padding:7px 5px; min-height:22px; }
QTextBrowser {background:#152035; border-radius:12px; border:1px solid #344260; padding:12px; font-size:14px; }
QToolTip { color:#f3f5ff; background:#1c2b47; padding:6px; border:1px solid #536994; }
QScrollBar:vertical { background:#101a2c; width:8px; }
QScrollBar::handle:vertical { background:#435574; border-radius:4px; min-height:30px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0px; }
"""

def label(text,px=14,color='#c8d5ee',weight=500):
    a=QLabel(text)
    a.setTextFormat(Qt.PlainText)
    a.setStyleSheet(f'color:{color};font-size:{px}px;font-weight:{weight};')
    return a

def button(text,kind='',pic=None,height=36):
    b=QPushButton(text)
    b.setFixedHeight(height)
    b.setObjectName(kind);b.setCursor(Qt.PointingHandCursor)
    if pic:
        b.setIcon(icon(pic,'#b6cbed' if kind=='small' else '#dce5fd',17))
        b.setIconSize(QSize(17,17))
    return b

def row(space=8):
    h=QHBoxLayout();h.setSpacing(space);h.setContentsMargins(0,0,0,0)
    return h
def panel():
    w=QFrame(); w.setObjectName('panel')
    layout=QVBoxLayout(w);layout.setContentsMargins(20,15,20,17);layout.setSpacing(0)
    return w,layout

def rename(b,name):
    b.setObjectName(name)
    b.style().unpolish(b);b.style().polish(b)

def read_options(p):
    try:
        v=json.loads(p.read_text(encoding='utf-8'))
        return v if isinstance(v,dict) else {}
    except Exception:return {}

class Mixer(QWidget):
    def __init__(self,devices=None,config=None):
        super().__init__()
        self.setObjectName('main')
        self.setWindowTitle('Sevora Voice  ·  实时变声器')
        self.setWindowIcon(icon('mark',size=64))
        self.pool=EnginePool()
        self.job=None
        self.closing=False
        self.first=True
        self.demo_devices=devices
        self.config=config or Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'preferences.json'
        self.cached=read_options(self.config)
        self.ctl=[]
        self.setup()
        self.load_devices(False)
        self.first=False
        self.changed()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(45)
        self.shortcut=QShortcut(QKeySequence('Ctrl+M'),self)
        self.shortcut.activated.connect(lambda:self.mute.click() if self.mute.isEnabled() else None)
        self.escape=QShortcut(QKeySequence('Escape'),self)
        self.escape.activated.connect(self.stop)
    def setup(self):
        self.setStyleSheet(STYLE)
        self.setMinimumSize(770,510)
        self.resize(936,min(735,max(510,self.screen().availableGeometry().height()-76)))
        main=QVBoxLayout(self);main.setContentsMargins(0,0,0,0);main.setSpacing(0)
        area=QScrollArea()
        area.setFrameShape(QFrame.NoFrame);area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner=QWidget();inner.setObjectName('inner')
        main.addWidget(area,1);area.setWidget(inner)
        l=QVBoxLayout(inner);l.setContentsMargins(26,15,26,5);l.setSpacing(14)
        bar=row(11)
        mark=QLabel();mark.setPixmap(icon('mark',size=36).pixmap(36,36))
        bar.addWidget(mark)
        brand=label('Sevora Voice',21,'#f5f7ff',600)
        bar.addWidget(brand);bar.addSpacing(3)
        bar.addWidget(label('实时变声器',13,'#95a6c8'))
        bar.addStretch(1)
        bar.addWidget(label('●  本地处理',12,'#83d9cb'))
        bar.addSpacing(6)
        guide=button(' 连接指南','','guide',34);guide.clicked.connect(self.guide)
        bar.addWidget(guide);l.addLayout(bar)
        self.hero=Display();l.addWidget(self.hero,2)
        middle=row(16)
        devices,dl=panel();voice,vl=panel()
        middle.addWidget(devices,1);middle.addWidget(voice,1)
        h=row();h.addWidget(label('音频设备',17,'#f3f6ff',600));h.addStretch(1)
        self.refresh=button(' 刷新','small','refresh',29)
        self.refresh.clicked.connect(lambda:self.load_devices(True))
        h.addWidget(self.refresh);dl.addLayout(h)
        self.listen=QCheckBox('同时监听')
        self.listen.setToolTip('只在戴耳机时启用。另一路女声将同时送到试听耳机。')
        self.listen.setCursor(Qt.PointingHandCursor)
        self.listen.toggled.connect(self.changed)
        self.ctl=[self.refresh,self.listen]
        self.boxes=[]
        for i,(s,pic) in enumerate([('麦克风输入','mic'),('变声输出','out'),('试听耳机','head')]):
            dl.addSpacing(10);dl.addStretch(1)
            r=row(6)
            m=QLabel();m.setPixmap(icon(pic,'#9fb1d5',16).pixmap(16,16));r.addWidget(m)
            r.addWidget(label(s,13,'#c3cfe6'));r.addStretch(1)
            if i==2:r.addWidget(self.listen)
            if i==1:
                self.cable=button('虚拟声卡设置','small',None,22)
                self.cable.clicked.connect(self.guide);r.addWidget(self.cable)
            dl.addLayout(r);dl.addSpacing(7)
            box=Select()
            box.setAccessibleName(s)
            box.currentIndexChanged.connect(self.changed)
            self.boxes.append(box);self.ctl.append(box);dl.addWidget(box)
        dl.addSpacing(12); dl.addStretch(1)
        self.devicehint=label('',12,'#98add3')
        self.devicehint.setWordWrap(True)
        self.devicehint.setMinimumHeight(34)
        dl.addWidget(self.devicehint)
        h=row()
        h.addWidget(label('女声音色',17,'#f3f6ff',600))
        h.addStretch(1)
        self.reset=button('恢复默认','small',None,29);self.reset.clicked.connect(self.defaults)
        h.addWidget(self.reset)
        vl.addLayout(h);vl.addSpacing(12)
        self.voice=QButtonGroup(self)
        voices=row(8)
        for i in range(3):
            b=VoiceButton(i)
            self.voice.addButton(b,i);voices.addWidget(b,1)
        num=self.cached.get('voice',0)
        self.voice.button(num if type(num) is int and 0<=num<=2 else 0).setChecked(True)
        self.voice.idClicked.connect(self.changed)
        vl.addLayout(voices)
        vl.addSpacing(13);vl.addStretch(1)
        self.mode=QButtonGroup(self)
        h=row(5);h.addWidget(label('转换模式',13));h.addStretch(1)
        for i,name,tip in [(2,'极速','40 ms 分块，优先降低通话延迟。'),(0,'均衡','80 ms 分块，兼顾清晰度和响应。'),(1,'高音质','160 ms 分块，适合语速适中的录音和直播。')]:
            b=button(name,'mode',None,31);b.setCheckable(True);b.setFixedWidth(68)
            b.setToolTip(tip);self.mode.addButton(b,i);h.addWidget(b);self.ctl.append(b)
        selected = self.cached.get('mode',0)
        self.mode.button(selected if type(selected) is int and selected in (0,1,2) else 0).setChecked(True)
        self.mode.idClicked.connect(self.changed)
        vl.addLayout(h)
        self.sliders=[]
        self.values=[]
        self.defs=[(0,-18,12,'输出增益','调节转换后送出的声音大小。'),(0,-100,100,'明亮度','向左更柔和，向右增加高频细节。'),(-54,-78,-30,'静音门限','背景声较多时向右调。说话断断续续时向左调。')]
        for i,(val,lo,hi,name,tip) in enumerate(self.defs):
            vl.addSpacing(9);vl.addStretch(1)
            h=row(10);h.addWidget(label(name,13));h.addStretch(1)
            v=label('',12,'#a9befe',600);h.addWidget(v);self.values.append(v)
            vl.addLayout(h);vl.addSpacing(2)
            s=QSlider(Qt.Horizontal);s.setRange(lo,hi)
            s.setAccessibleName(name);s.setToolTip(tip);s.setCursor(Qt.PointingHandCursor)
            num=self.cached.get('s'+str(i),val)
            s.setValue(num if type(num)==int and lo<=num<=hi else val)
            s.valueChanged.connect(self.changed)
            self.sliders.append(s);vl.addWidget(s)
        vl.addSpacing(7);vl.addStretch(1)
        self.stable=QCheckBox('增加缓冲，减少卡顿')
        self.stable.setCursor(Qt.PointingHandCursor);self.stable.setToolTip('多缓冲约 60 ms，应对游戏或直播时的处理抖动。')
        self.stable.setChecked(bool(self.cached.get('extra',False)))
        self.ctl.append(self.stable);vl.addWidget(self.stable)
        l.addLayout(middle,3)
        footer=QVBoxLayout()
        footer.setContentsMargins(26,6,26,19);footer.setSpacing(11)
        self.tip=label('',13,'#a7badb');self.tip.setWordWrap(True)
        footer.addWidget(self.tip)
        h=row(10)
        self.demo=button(' 听示例','','play',47);self.demo.setToolTip('播放用均衡模式转换的当前音色样本，不打开麦克风。')
        self.test=button(' 试说 5 秒','','mic',47);self.test.setToolTip('只向耳机回放，试听结束后释放音频，不写入文件。')
        self.mute=button(' 静音','mute','mute',47);self.mute.setCheckable(True)
        self.mute.setToolTip('窗口内按 Ctrl+M 可以切换静音。')
        self.mute.toggled.connect(self.toggle_mute)
        self.primary=button(' 开始变声','start',None,48)
        self.primary.setMinimumWidth(202)
        self.primary.setIconSize(QSize(20,20))
        self.demo.clicked.connect(lambda:self.start('demo'))
        self.test.clicked.connect(lambda:self.start('test'))
        self.primary.clicked.connect(self.primary_click)
        h.addWidget(self.demo);h.addWidget(self.test);h.addStretch(1);h.addWidget(self.mute);h.addWidget(self.primary)
        footer.addLayout(h);main.addLayout(footer)
    def guide(self):
        dialog=QDialog(self)
        dialog.setWindowTitle('连接指南  ·  Sevora Voice')
        dialog.resize(560,510)
        layout=QVBoxLayout(dialog);layout.setContentsMargins(20,18,20,16);layout.setSpacing(14)
        layout.addWidget(label('让对方听到变声后的声音',19,'#eef3ff',600))
        t=QTextBrowser()
        t.setOpenExternalLinks(True)
        t.setHtml("""<style>p{margin-top:6px;margin-bottom:13px;line-height:140%;color:#c6d4ed}b{color:#eff4ff}a{color:#9acaff}</style>
        <b>自己试听</b><p>选真实麦克风和耳机，点「试说 5 秒」。看到「请说话」再开口，回放前会关闭麦克风。试听无需安装虚拟声卡。</p>
        <b>首次接入 QQ、Discord、OBS 或游戏</b>
        <p>如果电脑没有虚拟声卡，点下方「打开驱动文件夹」。将里面的 ZIP 完整解压，右键 VBCABLE_Setup_x64.exe，以管理员身份运行，安装后重启电脑。已有 VB-CABLE 可跳过。</p>
        <p>① 麦克风输入选实体麦克风。<br>② 变声输出选 <b>CABLE Input</b>，点「开始变声」。<br>③ 聊天软件的麦克风选 <b>CABLE Output</b>，扬声器选耳机。关闭软件里其他原声输入，避免双声。</p>
        <b>排查问题</b><p>尽量选 WASAPI 和 48 kHz。听到回声时关掉同时监听和系统的「侦听此设备」。有卡顿可勾选增加缓冲。换设备前请先停下，再点刷新。</p>
        <p>VB-CABLE 由 VB-Audio 提供，属于捐赠软件，欢迎支持开发者。<br><a href="https://vb-audio.com/Cable/">www.vb-cable.com</a>　<a href="https://vb-audio.com/Services/licensing.htm">许可和捐赠</a></p>""")
        layout.addWidget(t)
        h=row()
        openfolder=button('打开驱动文件夹')
        openfolder.clicked.connect(lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'VB-CABLE'))))
        h.addWidget(openfolder);h.addStretch()
        done=button('知道了','start');done.setFixedWidth(100);done.clicked.connect(dialog.accept)
        h.addWidget(done);layout.addLayout(h)
        dialog.exec()
    def load_devices(self,refresh=False):
        if self.job:return
        try:
            ins,outs=self.demo_devices if self.demo_devices is not None else get_devices(refresh)
        except Exception as e:
            ins,outs=[],[]
            QMessageBox.warning(self,'无法读取音频设备',str(e))
        phones=[d for d in outs if not d.cable]
        for i,(b,ls) in enumerate(zip(self.boxes,[ins,outs,phones])):
            old=b.currentData()
            key=old.key if old else self.cached.get('d'+str(i))
            b.blockSignals(True);b.clear()
            for d in ls:b.addItem(d.label,d)
            preferred=next((j for j,d in enumerate(ls) if key==d.key),None)
            if preferred is None:
                if i==1:
                    preferred=next((j for j,d in enumerate(ls) if 'cable input' in d.name.lower()),None)
                    if preferred is None:preferred=next((j for j,d in enumerate(ls) if d.cable),None)
                if preferred is None:preferred=next((j for j,d in enumerate(ls) if not d.cable),0)
            if not ls:b.addItem(['未找到麦克风','未找到输出设备','未找到试听耳机'][i],None)
            b.setCurrentIndex(preferred);b.blockSignals(False)
        self.listen.setChecked(False)
        self.changed()
    def save(self):
        data=dict(voice=self.voice.checkedId(),mode=self.mode.checkedId(),extra=self.stable.isChecked())
        for i,b in enumerate(self.boxes):
            if b.currentData():data['d'+str(i)]=b.currentData().key
        data.update({'s'+str(i):s.value() for i,s in enumerate(self.sliders)})
        try:
            self.config.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.config.with_suffix('.tmp')
            tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
            tmp.replace(self.config)
        except OSError:pass
    def defaults(self):
        for s,setting in zip(self.sliders,self.defs):s.setValue(setting[0])
        self.voice.button(0).setChecked(True)
        if not self.job:
            self.stable.setChecked(False);self.mode.button(0).setChecked(True)
        self.changed()
    def opts(self):
        gain,bright,gate = (s.value() for s in self.sliders)
        return Options(voice=self.voice.checkedId(),gain=gain,gate=gate,bright=bright)
    def changed(self,*args):
        if self.first:return
        v=self.voice.checkedId()
        self.hero.voice=v;self.hero.update()
        for i,(s,t) in enumerate(zip(self.sliders,self.values)):
            n=s.value()
            t.setText((f'{n:+d}' if n>0 else str(n))+(' dB' if i!=1 else ''))
        if self.job:
            self.job.options=self.opts()
            return
        mi,out,hp=[b.currentData() for b in self.boxes]
        for b in self.boxes:b.setToolTip(b.currentText())
        able=bool(out and hp and hp.index!=out.index and hp.name!=out.name)
        self.listen.setEnabled(able)
        if not able and self.listen.isChecked():self.listen.setChecked(False)
        if not out or not mi:
            txt='连接设备后，请点右上方的刷新按钮。'
        elif out.cable:
            txt='语音软件中，麦克风选 CABLE Output，播放设备选耳机。' if 'cable input' in out.name.lower() else '在语音软件中选择对应的虚拟录音设备。'
        else:
            txt='当前直接播放到所选设备。接入语音软件请查看连接指南。'
        self.devicehint.setText(txt)
        self.primary.setEnabled(bool(mi and out))
        self.test.setEnabled(bool(mi and hp));self.demo.setEnabled(bool(hp))
        self.mute.setEnabled(False)
        self.primary.setIcon(icon('wave','#142449'))
        self.tip.setText('戴上耳机后，点「试说 5 秒」听自己的变声效果。' if mi and hp else '请连接麦克风和耳机，然后刷新音频设备。')
    def primary_click(self):
        if self.job:self.stop()
        else:self.start('live')
    def start(self,action):
        if self.job:return
        mi,out,hp=[b.currentData() for b in self.boxes]
        if action=='live' and (not out or not mi):return
        if action=='live' and not out.cable:
            choice=QMessageBox.question(self,'确认输出设备','声音会直接从所选设备播放。请戴好耳机并调低音量，避免扬声器和麦克风产生啸叫。\n\n是否开始？',QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)
            if choice!=QMessageBox.Yes:return
        if action=='live' and not self.listen.isChecked(): hp=None
        plan=Plan(action,mi,out,hp,self.mode.checkedId()==1,self.stable.isChecked(),self.mode.checkedId()==2)
        self.save()
        self.job=Run(plan,self.opts(),self.pool)
        for ctl in self.ctl:ctl.setEnabled(False)
        for ctl in self.voice.buttons()+self.sliders+[self.reset]:ctl.setEnabled(action=='live')
        self.test.setEnabled(False);self.demo.setEnabled(False);self.mute.setEnabled(action=='live')
        self.primary.setEnabled(True)
        self.primary.setText(' 停止变声' if action=='live' else ' 结束试听')
        self.primary.setIcon(icon('stop','#4d2430'));rename(self.primary,'stop')
        self.tip.setText('正在准备音频设备…')
        self.job.start()
    def toggle_mute(self,on):
        if self.job:self.job.state.muted=on
        self.mute.setText(' 取消静音' if on else ' 静音')
    def stop(self):
        if self.job:
            self.job.stop();self.primary.setEnabled(False)
            self.primary.setText(' 正在停止')
    def tick(self):
        if not self.job:return
        s=self.job.state
        if s.finish and not self.job.is_alive():
            self.job=None
            for c in self.ctl+self.voice.buttons()+self.sliders+[self.reset]:c.setEnabled(True)
            self.hero.clear();self.mute.setChecked(False)
            self.primary.setText(' 开始变声');rename(self.primary,'start')
            self.changed()
            if self.closing:self.close()
            elif s.error:
                self.tip.setText('已经停止。请检查设备或音频设置。')
                QMessageBox.warning(self,'Sevora Voice',s.error[:600])
            return
        live=self.job.plan.action=='live'
        self.hero.payload(s,live)
        if s.phase=='正在加载':
            text='正在准备音频设备和模型，请稍候…'
        elif s.phase=='请说话':text='现在请正常说话。录完后会自动通过耳机回放女声。'
        elif s.phase=='正在回放':text='只播放到试听耳机，未向聊天软件发送声音。'
        elif s.muted:text='已静音，按 Ctrl+M 恢复。'
        else:
            elapsed=int(time.monotonic()-s.start)
            text=f'已运行 {elapsed//60:02d}:{elapsed%60:02d}    ·    缓冲异常 {s.drop} 次'
            if s.time_ms>=s.deadline*.85:text+='    ·    处理负载较高，建议关闭其他大型程序。'
            elif s.drop>4 and not self.stable.isChecked():text+='    ·    若有卡顿，停止后勾选增加缓冲。'
            else:text+='    ·    Ctrl+M 静音，Esc 停止'
        self.tip.setText(text)
    def closeEvent(self,event):
        if self.job:
            self.closing=True;self.stop();event.ignore()
        else:
            self.save();event.accept()
