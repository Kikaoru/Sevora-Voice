"""Small, resolution-independent widgets for the Sevora mixer."""
import math, os
from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import (QColor, QPen, QBrush, QPainter, QPainterPath, QLinearGradient,
                             QRadialGradient, QFont, QPixmap, QIcon)
from PySide6.QtWidgets import QWidget, QPushButton, QComboBox, QStyledItemDelegate
from voice import np

FONT='Microsoft YaHei UI' if os.name=='nt' else 'Noto Sans CJK SC'
LATIN='Segoe UI' if os.name=='nt' else 'DejaVu Sans'
NAMES=['清澈','暖调','轻甜']
WORDS=['自然明晰','柔和偏低','清亮偏高']
PALETTES=[('#7ee9e0','#7699fa','#a793ff'),('#ffdaa3','#ef9998','#cb84d2'),('#ffbedc','#c08aff','#8378f6')]
C=QColor
ALIGN=Qt.AlignVCenter|Qt.AlignLeft
def font(size, weight=500, latin=False):
    f=QFont(LATIN if latin else FONT)
    f.setPixelSize(size)
    f.setWeight(QFont.Weight(weight))
    return f

def caption(p,x,y,w,h,text,px,color,weight=500,flags=ALIGN,latin=False):
    p.setPen(C(color));p.setFont(font(px,weight,latin))
    p.drawText(QRectF(x,y,w,h),flags,text)

def brush_gradient(x1,y1,x2,y2,colors):
    g=QLinearGradient(x1,y1,x2,y2)
    for i,v in enumerate(colors):g.setColorAt(i/(len(colors)-1),C(v))
    return g

def stroke(p,points,color,width=1.8):
    path=QPainterPath()
    path.moveTo(*points[0])
    for pair in points[1:]:path.lineTo(*pair)
    p.setPen(QPen(C(color),width,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)

def icon(kind,color='#dce4fc',size=20):
    m=QPixmap(size*3,size*3);m.fill(Qt.transparent)
    p=QPainter(m);p.setRenderHint(QPainter.Antialiasing)
    p.scale(size*3/24,size*3/24)
    p.setPen(QPen(C(color),1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if kind=='mark':
        p.setPen(Qt.NoPen)
        p.setBrush(brush_gradient(3,0,20,24,['#7debdf','#7f9aff','#bb94fa']))
        p.drawRoundedRect(QRectF(0,0,24,24),7,7)
        p.setPen(QPen(C('#101a37'),1.95,Qt.SolidLine,Qt.RoundCap))
        for a,b,c in [(5.5,11,14),(8.75,8,16.5),(12,5.75,18.25),(15.25,7.5,15),(18.5,10,13)]:
            p.drawLine(QPointF(a,b),QPointF(a,c))
    elif kind=='mic':
        p.drawRoundedRect(QRectF(8.5,2,7,13),3.5,3.5)
        p.drawArc(QRectF(5,4,14,14),180*16,180*16)
        stroke(p,[(12,18),(12,22)],color);stroke(p,[(9,22),(15,22)],color)
    elif kind=='head':
        p.drawArc(QRectF(3,3,18,18),0,180*16)
        p.drawRoundedRect(QRectF(3,11,5,9),2,2)
        p.drawRoundedRect(QRectF(16,11,5,9),2,2)
    elif kind=='out':
        stroke(p,[(12,4),(6.8,8.5),(3,8.5),(3,15.5),(6.8,15.5),(12,20),(12,4)],color)
        p.drawArc(QRectF(10,7,7,10),-62*16,124*16)
        p.drawArc(QRectF(8,3,13,18),-61*16,122*16)
    elif kind=='guide':
        p.drawEllipse(QRectF(3,3,18,18))
        p.drawArc(QRectF(9.5,7,5,5),0,170*16)
        stroke(p,[(14.5,9.5),(14.1,11),(12,12.5),(12,13.5)],color)
        p.drawPoint(QPointF(12,17))
    elif kind=='play':
        stroke(p,[(6.5,4.5),(18.5,12),(6.5,19.5),(6.5,4.5)],color,2)
    elif kind=='refresh':
        p.drawArc(QRectF(4,4,16,16),50*16,282*16)
        stroke(p,[(13,3),(18,5.5),(15.8,10)],color)
    elif kind=='mute':
        stroke(p,[(3,3),(21,21)],color)
        p.drawArc(QRectF(5,4,14,14),180*16,130*16)
        p.drawArc(QRectF(8.5,2,7,13),-5*16,145*16)
        stroke(p,[(12,18),(12,22)],color);stroke(p,[(9,22),(15,22)],color)
    elif kind=='stop':
        p.setPen(Qt.NoPen);p.setBrush(C(color));p.drawRoundedRect(QRectF(5,5,14,14),3,3)
    elif kind=='wave':
        for i,h in enumerate([3,6,9,5,2.5]):
            stroke(p,[(4+i*4,12-h),(4+i*4,12+h)],color,2.5)
    p.end();m.setDevicePixelRatio(3)
    return QIcon(m)

class Select(QComboBox):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(40)
        self.setMinimumContentsLength(8)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setCursor(Qt.PointingHandCursor)
        self.setMaxVisibleItems(11)
        self.setItemDelegate(QStyledItemDelegate(self))
    def wheelEvent(self,e): e.ignore()
    def paintEvent(self,event):
        # Repaint the selection, with an ellipsis on long endpoint names.
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(C('#7b8fc3' if self.hasFocus() else '#394862' if self.underMouse() else '#2c3952'),1))
        p.setBrush(C('#111a2d' if self.isEnabled() else '#141e32'))
        p.drawRoundedRect(QRectF(.5,.5,self.width()-1,self.height()-1),9,9)
        c='#e5ebff' if self.isEnabled() else '#91a1bf'
        p.setFont(font(13))
        title=p.fontMetrics().elidedText(self.currentText(),Qt.ElideRight,self.width()-47)
        caption(p,12,0,self.width()-42,self.height(),title,13,c)
        x=self.width()-20
        stroke(p,[(x-4,18),(x,22),(x+4,18)],'#a6b5cd',1.6)
        p.end()

class VoiceButton(QPushButton):
    def __init__(self,idx):
        super().__init__()
        self.idx=idx
        self.setAccessibleName(NAMES[idx]+'女声')
        self.setCheckable(True);self.setFixedHeight(65)
        self.setMinimumWidth(85)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(WORDS[idx]+'的合成女声')
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        colors=PALETTES[self.idx]
        w,h=self.width(),self.height()
        on=self.isChecked()
        outline=C(colors[1] if on or self.hasFocus() else '#445573' if self.underMouse() else '#2c3a55')
        bg=C(colors[1] if on else '#263653' if self.underMouse() else '#152037')
        if on:bg.setAlpha(42)
        p.setPen(QPen(outline,1.5 if on else 1))
        p.setBrush(bg);p.drawRoundedRect(QRectF(1,1,w-2,h-2),11,11)
        r=14 if w>105 else 11
        cx=w/2-22 if w>105 else w/2-20
        cy=h/2
        g=QRadialGradient(cx-5,cy-6,r*1.7)
        for t,c in zip([0,.34,.75,1],['#ffffff',*colors]):g.setColorAt(t,C(c))
        p.setPen(Qt.NoPen);p.setBrush(g);p.drawEllipse(QPointF(cx,cy),r,r)
        for j in range(3):
            path=QPainterPath()
            for k in range(33):
                t=(k-16)/16
                y=cy+j*1.55-1.55+3.7*math.sin(t*3+self.idx*.9)
                fn=path.moveTo if k==0 else path.lineTo
                fn(cx+t*(r-1.5),y)
            p.setPen(QPen(C('#aaffffff'),.85));p.setBrush(Qt.NoBrush);p.drawPath(path)
        caption(p,cx+r+8,0,42,h,NAMES[self.idx],15,'#f0f4ff' if on else '#b9c8e2',600)
        if on:
            p.setPen(Qt.NoPen);p.setBrush(C(colors[0]));p.drawEllipse(QPointF(w-10,10),3,3)
        p.end()

class Display(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(126)
        self.setMaximumHeight(172)
        self.voice=0;self.phase='等待开始';self.mic=-120;self.out=-120
        self.clock=0.;self.power=0.;self.info='本地 AI  ·  16 kHz'
        self.progress=-1
        self.trace=np.zeros(128)
    def payload(self,st,live):
        self.phase='已静音' if st.muted else st.phase
        self.mic=max(self.mic-3.5,st.mic_db);self.out=max(self.out-3.5,st.output_db)
        if st.muted:self.mic=self.out=-120
        self.power=self.power*.7+.3*min(1,max(0,(self.out+55)/40))
        self.clock+=.08+self.power*.18
        self.trace=.62*self.trace+.38*np.abs(st.wave)
        self.progress=st.progress if not live and st.phase!='正在加载' else -1
        self.info=(f'单块处理  {st.time_ms:.0f} ms' if st.time_ms>0 else '本地 AI  ·  16 kHz')
        if st.phase=='正在回放':self.info='仅播放到试听设备'
        if st.phase=='请说话':self.info=f'还剩  {max(0.,5-5*st.progress):.1f} 秒'
        self.update()
    def clear(self):
        self.phase='等待开始';self.info='本地 AI  ·  16 kHz'
        self.mic=self.out=-120;self.clock=self.power=0.
        self.trace[:]=0;self.progress=-1
        self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        colors=PALETTES[self.voice]
        p.setPen(QPen(C('#344463'),1))
        p.setBrush(brush_gradient(0,0,w,h,['#1f2c49','#1d2848','#172238']))
        p.drawRoundedRect(QRectF(.5,.5,w-1,h-1),18,18)
        cx,cy=w*.48,h*.5
        glow=QRadialGradient(cx,cy,w*.30)
        tint=C(colors[1]);tint.setAlpha(61)
        glow.setColorAt(0,tint);tint.setAlpha(0);glow.setColorAt(1,tint)
        p.setPen(Qt.NoPen);p.setBrush(glow);p.drawRect(QRectF(4,1,w-8,h-2))
        left=166
        right=w-238
        mid=(right+left)*.5
        # Thin gradient strands with a live output envelope.
        for i in range(20):
            a=i/19
            path=QPainterPath()
            for j in range(129):
                v=j/128
                x=left+(right-left)*v
                field=math.sin(v*math.pi)**1.7
                amp=field*h*(.26+.095*self.power)
                y=cy+amp*(.74*math.sin(v*math.tau*1.65+a*4+self.clock)+.34*math.sin(v*math.tau*3.1-a*2.3-self.clock*.82))
                y+=field*(a-.5)*self.power*min(self.trace[min(j,127)]*110,40)
                (path.lineTo if j else path.moveTo)(x,y)
            gr=brush_gradient(left,0,right,0,colors)
            p.setPen(QPen(QBrush(gr),1.6 if i in (0,19) else 1.05))
            p.setOpacity(.87 if i in (0,19) else .15+.37*(.5+.5*math.cos(a*6.28)))
            p.setBrush(Qt.NoBrush);p.drawPath(path)
        p.setOpacity(1.)
        dot=('#aab9d8' if self.phase=='等待开始' else '#ffa994' if self.phase=='已静音' else '#7be6ce')
        p.setPen(Qt.NoPen);p.setBrush(C(dot));p.drawEllipse(QPointF(29,cy-36),3.5,3.5)
        caption(p,41,cy-48,120,24,self.phase,13,dot)
        title=getattr(self,'custom_name','') or NAMES[self.voice]+'女声'
        size=26 if len(title)<6 else 20
        p.setFont(font(size,600))
        title=p.fontMetrics().elidedText(title,Qt.ElideRight,138)
        caption(p,24,cy-22,142,44,title,size,'#f4f6ff',600)
        caption(p,26,cy+24,145,24,self.info,12,'#aabbd7')
        for j,vol in enumerate([self.mic,self.out]):
            x=w-214;y=cy-43+49*j
            caption(p,x,y,100,21,'麦克风' if not j else '变声输出',12,'#bfcee9')
            value=f'{vol:.0f} dB' if vol>=-70 else '— dB'
            caption(p,x+87,y,101,21,value,12,'#bdcce7',500,Qt.AlignRight|Qt.AlignVCenter,True)
            for i in range(32):
                p.setPen(Qt.NoPen);on=(vol+60)/60*32>i
                p.setBrush(C(('#ffa8a1' if i>28 else colors[2] if j else colors[0]) if on else '#394862'))
                p.drawRoundedRect(QRectF(x+i*5.91,y+26,4.2,6.5),1.5,1.5)
        if self.progress>=0:
            p.setPen(Qt.NoPen);p.setBrush(C(colors[0]))
            p.drawRoundedRect(QRectF(24,h-7,(w-48)*self.progress,2.5),1,1)
        p.end()
