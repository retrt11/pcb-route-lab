"""Camera, PCB geometry and measured comparisons for the Chinese recut."""
import skia as sk
from pathlib import Path
import os,sys,math,time,functools,json,subprocess as sp,bisect
import numpy as np,imageio_ffmpeg
from PIL import Image
W,H=1920,1080
FPS=25
geo=json.loads(Path('geometry.json').read_text(encoding='utf8'))
pieces=json.loads(Path('pieces.json').read_text(encoding='utf8'))
if Path('edit.json').exists():L=json.loads(Path('edit.json').read_text(encoding='utf8'))
else:L=[dict(name=n,start=i*6,end=i*6+6,subs=[dict(s=x,t=i*6+6*k/len(c),end=i*6+6*(k+1)/len(c)) for k,x in enumerate(c)]) for i,(n,*c) in enumerate(pieces)]
S=[b['start'] for b in L];E=L[-1]['end'];N=round(E*FPS)
faces=[sk.Typeface.MakeFromFile(p) for p in [os.getenv('CN_BOLD','../CN840.ttf'),os.getenv('CN_REG','../CN555.ttf'),os.getenv('MONO','C:/Windows/Fonts/consolab.ttf')]]
assert all(faces)
@functools.lru_cache(500)
def font(z,k):
    f=sk.Font(faces[k],z);f.setSubpixel(True);f.setHinting(sk.FontHinting.kNone)
    return f
def clamp(x):return min(max(x,0),1)
def sm(x):x=clamp(x);return x*x*(3-2*x)
def tween(x,a,b):return sm((x-a)/(b-a))
def mix(a,b,u):return a+(b-a)*u
def ease(a,b,u,start=0,stop=1):return mix(a,b,tween(u,start,stop))
def color(c,op=1):return (round(255*clamp(op))<<24)|int(c,16)
@functools.lru_cache(3200)
def pp(c,a,w):
    p=sk.Paint(Color=color(c,a/255),AntiAlias=True)
    if w:
        p.setStyle(sk.Paint.kStroke_Style);p.setStrokeWidth(w);p.setStrokeCap(sk.Paint.kRound_Cap);p.setStrokeJoin(sk.Paint.kRound_Join)
    return p
def pen(c,a=1,w=0):return pp(c,round(255*clamp(a)),round(float(w),2))
def box(x,y,w,h,c,r=0,a=1,sw=0):
    if w<=0 or h<=0 or a<=0:return
    R=sk.Rect.MakeXYWH(x,y,w,h)
    if r:C.drawRoundRect(R,r,r,pen(c,a,sw))
    else:C.drawRect(R,pen(c,a,sw))
def dot(x,y,r,c,a=1,w=0):
    if r>0:C.drawCircle(x,y,r,pen(c,a,w))
def ln(x,y,u,v,c,w=2,a=1):C.drawLine(x,y,u,v,pen(c,a,w))
def path(pts,c,w,a=1,p=1):
    if len(pts)<2 or a<=0 or p<=0:return
    z=sk.Path();z.moveTo(*pts[0])
    for xy in pts[1:]:z.lineTo(*xy)
    if p<1:
        m=sk.PathMeasure(z,False);z=sk.Path();m.getSegment(0,m.getLength()*p,z,True)
    C.drawPath(z,pen(c,a,w))
def dashed(pts,c,w,alpha=1,d=13):
    z=sk.Path();z.moveTo(*pts[0])
    for xy in pts[1:]:z.lineTo(*xy)
    p=sk.Paint(AntiAlias=True,Color=color(c,alpha),Style=sk.Paint.kStroke_Style,StrokeWidth=w)
    p.setPathEffect(sk.DashPathEffect.Make([d,.68*d],0));C.drawPath(z,p)
def txt(s,x,y,z=40,c='FFFFFF',k=0,align='l',a=1,limit=0,stroke=0):
    if not s or a<=0:return
    f=font(round(z,1),k);w=f.measureText(s)
    if limit and w>limit:f=font(round(z*limit/w,1),k);w=f.measureText(s)
    if align=='c':x-=w/2
    if align=='r':x-=w
    if stroke:
        C.drawString(s,x+1.5,y+3,f,pen('080F14',a*.53,stroke+2))
        C.drawString(s,x,y,f,pen('090F15',a*.95,stroke))
    C.drawString(s,x,y,f,pen(c,a))
def arrow(x,y,u,v,c='FFE264',th=5,a=1):
    ln(x,y,u,v,c,th,a);ang=math.atan2(v-y,u-x)
    for z in (ang+.62,ang-.62):ln(u,v,u-18*math.cos(z),v-18*math.sin(z),c,th,a)
def cursor(x,y,tap=-1):
    pts=[(x,y),(x+4,y+42),(x+14,y+31),(x+22,y+48),(x+30,y+44),(x+21,y+27),(x+36,y+26),(x,y)]
    if 0<=tap<.42:dot(x,y,10+72*math.sqrt(tap/.42),'FFEF87',1-tap/.42,3.8)
    p=sk.Path();p.moveTo(x,y)
    for q in pts[1:]:p.lineTo(*q)
    C.drawPath(p,pen('12181A',1,5));C.drawPath(p,pen('FFFFFF'))
def gradient(x,y,r,c,d):
    paint=sk.Paint();paint.setShader(sk.GradientShader.MakeRadial((x,y),r,[color(c),color(d)]));C.drawPaint(paint)
def fadebar():
    p=sk.Paint();p.setShader(sk.GradientShader.MakeLinear([(0,839),(0,1080)],[0x00040A12,0xB2060B10]));C.drawRect(sk.Rect.MakeXYWH(0,839,1920,241),p)
def clip(x,y,w,h):
    C.save();C.clipRect(sk.Rect.MakeXYWH(x,y,w,h),doAntiAlias=True)
@functools.lru_cache(6)
def still(n):return sk.Image.open(n).makeRasterImage()
def cadpic(f,cx,cy,width):
    b=still(f);hh=width*b.height()/b.width()
    C.drawImageRect(b,sk.Rect.MakeXYWH(cx-width/2,cy-hh/2,width,hh),sk.SamplingOptions(sk.FilterMode.kLinear))
def plate(name,x=72,y=85,sub=None):
    txt(name,x,y,39,'F4F6F4',0,stroke=3)
    if sub:txt(sub,x,y+42,24,'B6C5CB',1,stroke=2)
def smalltag(x,y,s,col='FFE673',size=31):
    w=font(size,0).measureText(s)+39
    box(x,y-41,w,58,'091319',8,.94)
    txt(s,x+19,y+1,size,col)
def handcircle(x,y,r,p=1,c='FFDA48'):
    pts=[]
    for a in np.linspace(-2.19,4.6,84):
        pts.append((x+r*1.12*math.cos(a)+r*.062*math.sin(3*a+.5),y+r*.91*math.sin(a)-r*.095*math.cos(a)))
    path(pts,'1C1F1E',9,.52,p);path(pts,c,5,.98,p)
def grid(cx,cy,sc,ox=960,oy=515):
    step=sc
    while step<26:step*=2
    while step>72:step/=2
    x=(ox-cx*sc)%step;y=(oy-cy*sc)%step
    for i in range(int((1920-x)/step)+1):
        xx=x+step*i;ln(xx,0,xx,1080,'60707A',1,.19)
    for i in range(int((1080-y)/step)+1):
        yy=y+step*i;ln(0,yy,1920,yy,'60707A',1,.19)
    points=[(x+step*i,y+step*j) for i in range(int((1920-x)/step)+1) for j in range(int((1080-y)/step)+1)]
    P=sk.Paint(Color=color('788998',.5),StrokeWidth=2)
    C.drawPoints(sk.Canvas.kPoints_PointMode,points,P)
def view(which,cx,cy,sc,focus=(),colors=None,ox=960,oy=515,ghost=None,phase=1,under=.5,showpad=True):
    colors=colors or {}
    C.clear(color('161C24'));grid(cx,cy,sc,ox,oy)
    def xy(x,y):return (ox+(x-cx)*sc,oy+(y-cy)*sc)
    def turn(pts):return [xy(x,y) for x,y in pts]
    data=geo[which]
    W0=.20 if which in ('north','south') else .24
    x,y=xy(0,0);box(x,y,76*sc,50.8*sc,'F4E67A',0,.9,2)
    for n,pts in data['paths'].items():
        if n in focus:continue
        path(turn(pts),'F0574E',max(2,W0*sc),under)
    if showpad:
        for x,y in data['bottom']:
            u,v=xy(x,y)
            if u<-sc or u>1920+sc or v<-sc or v>1080+sc:continue
            dot(u,v,.24*sc,'478BDF',.53)
            dot(u,v,.24*sc,'84B1F5',.67,1.5)
    if ghost:
        for n in focus:
            dashed(turn(geo[ghost]['paths'][n]),'F7ECDF',max(3.1,sc*.074),.82,13)
    for n in focus:
        pts=turn(data['paths'][n])
        h=colors.get(n,'F96452')
        path(pts,h,W0*sc+7,.12,phase)
        path(pts,h,W0*sc,1,phase)
    for x,y in data['vias']:
        u,v=xy(x,y)
        if u<-sc or u>1920+sc or v<-sc or v>1080+sc:continue
        dot(u,v,.35*sc+1.2,'0A1218');dot(u,v,max(2,.35*sc),'E5B763');dot(u,v,.22*sc,'B18B4F');dot(u,v,.15*sc,'101A22')
        if sc>140:txt('GND',u,v-.226*sc,max(10,min(sc*.078,23)),'39291C',2,'c')
    for n,x,y,w,h,form in data['pads']:
        u,v=xy(x,y)
        if abs(u-960)>1000+sc or abs(v-540)>600+sc:continue
        if form=='circle':dot(u,v,w*sc/2,'E8B951');dot(u,v,.44*sc,'111821')
        else:box(u-w*sc/2,v-h*sc/2,w*sc,h*sc,'DF8051',1)
    for x,y in data['holes']:dot(*xy(x,y),sc*1.35,'080E14')
    return xy
def tinykey(x,y,c,txt_):
    ln(x,y-10,x+56,y-10,c,8)
    txt(txt_,x+77,y,30,'F4F4F1',1,stroke=3)
def overview(u):
    gradient(830,180,1340,'4D5969','0F141D')
    files=sortedOrbits
    if files:cadpic(files[min(len(files)-1,round(clamp(u)*(len(files)-1)))],974,475,2010)
    else:cadpic('board.png',960,475,2048)
    txt('KiCad  3D 预览',66,67,26,'DDE5E8',1,stroke=2)
def timed(r,k):
    return (r['subs'][k]['t']-r['start'])/(r['end']-r['start']) if k<len(r['subs']) else .5
def compare_scene(u,number=False):
    sc=170 if not number else 191
    p=view('shortest',50.13,22.94,sc,['SIG4'],{'SIG4':'61E7C4'},ghost='repaired',under=.39)
    if not number:
        tinykey(80,85,'EFE8E0','虚线  ·  模型选择');tinykey(80,139,'61E7C4','实线  ·  最短可行路径')
    else:
        plate('只算绕弯多出来的长度',75,85)
        txt('两处合计',78,153,29,'BAC5CE',1)
        txt('2.05 mm',75,224,56,'EFF1F3',2)
        txt('1.20 mm',75,300,56,'77ECCB',2)
        if u>.26:
            txt('少绕 0.85 mm',1795,196,65,'FFDE70',0,'r',tween(u,.26,.36),stroke=4)
    u0,v0=p(50.175,23.36)
    handcircle(u0,v0,.65*sc,tween(u,.18,.38),'FFDD63') if not number else None
    if number:
        smalltag(u0+199,v0-313,'模型选了上面','FAFAF3',29)
        smalltag(u0+224,v0+180,'下面更短','76F6C6',29)
def drc(u,part):
    p=view('repaired',50.15,23.03,122,['SIG4','SIG5'],{'SIG4':'64E8C2','SIG5':'64E8C2'},ox=548,oy=450)
    plate('修复后的副本')
    y0=217+ease(30,0,u,0,.10)
    box(954,y0,893,555,'060A0F',16,.5)
    box(944,y0-10,893,555,'0F151C',16,1,1.3);box(944,y0-10,893,555,'0F151C',16)
    box(944,y0-10,893,72,'26313D',14)
    txt('KiCad 10.0.9     /     检查输出',982,y0+37,30,'E2EAF0',1)
    txt('> kicad-cli pcb drc base.kicad_pcb',984,y0+140,32,'F2F3F5',2)
    for j,st in enumerate(['Found 0 violations','Found 0 unconnected items']):
        txt(st,984,y0+222+j*54,35,'7DF0BF',2,a=tween(u,.09+j*.06,.15+j*.06))
    ln(982,y0+325,1795,y0+325,'35414A',2)
    txt('错误',984,y0+410,33,'C9D2DE',1);txt('4   →   0',1122,y0+414,45,'FFFFFF')
    txt('未连通',984,y0+486,33,'C9D2DE',1);txt('0',1122,y0+489,45,'FFFFFF')
    cursor(ease(1710,1232,u,.15,.44),ease(y0+530,y0+304,u,.14,.43))
def cohort(u):
    gradient(330,130,1890,'243541','0F171E')
    plate('我又换了 52 份故障文件',87,99,'36 份示例板注入故障   /   16 份自建故障板')
    data=[r for r in geo['batch'] if r['kind']!='clean']
    assert len(data)==52
    for k,(name,c) in enumerate([('模型选路','92C6F8'),('优先走短线','65E5BE')]):
        y=297+k*305
        txt(name,96,y+69,43,c)
        for i,r in enumerate(data):
            x=453+(i%13)*80;v=y+(i//13)*48
            ok=r['status']=='corrected'
            vis=tween(u,.055+i*.006+k*.035,.095+i*.006+k*.035)
            box(x,v,65,34,'384754',5)
            box(x,v,65,34,c if ok else 'FA8D71',5,vis)
            if not ok:ln(x+24,v+10,x+41,v+24,'46291D',3,vis);ln(x+24,v+24,x+41,v+10,'46291D',3,vis)
        txt('48',1749,y+131,132,c,0,'r',tween(u,.39+k*.095,.5+k*.095))
    txt('橙色的 4 份都需要人工复核',453,886,33,'F7B49D',1,a=tween(u,.57,.64))
    txt('其余 9 份正常对照均未改动',1495,886,29,'C8D4DF',1,'r',tween(u,.57,.64))
sortedOrbits=[str(x) for x in sorted((Path('orbit') if Path('orbit').exists() else Path('../recut/orbit')).glob('k*.png'))]

def legacy(r,u,t):
    n=r['name'];mid=timed(r,1)
    both=['SIG4','SIG5']
    if n in ['find','short','two']:
        if n=='find':
            z=tween(u,.02,.47);sc=47+155*z;cx=48.1+2.05*z;cy=25.75-2.39*z
        if n=='short':sc=202+22*sm(u);cx=50.15;cy=23.36
        if n=='two':
            z=tween(u,.01,.36);sc=224-67*z;cx=50.15-2.675*z;cy=23.36+5.08*z
        main='SIG5' if n=='two' else 'SIG4'
        p=view('base',cx,cy,sc,[main],under=.55)
        a,b=p(*([47.475,28.44] if main=='SIG5' else [50.175,23.36]))
        plate('原板   /   '+main,sub='顶层铜线     F.Cu')
        if n=='find':
            handcircle(a,b,107,tween(u,.51,.72));cursor(ease(1392,a+36,u,.16,.6),ease(344,b+30,u,.12,.6),t-r['start']-.54*(r['end']-r['start']))
            smalltag(367,477,'信号线','FFFFFF')
        if n=='short':
            arrow(a+318,b-214,a+76,b-62);smalltag(a+275,b-248,'接地过孔   GND')
            smalltag(295,b-57,'SIG4','FF997F');handcircle(a,b,106,tween(u,.42,.61))
            cursor(a+44+19*math.sin(u*4),b+42)
        if n=='two':
            if u>.32:handcircle(a,b,94,tween(u,.35,.53));smalltag(a+149,b-139,'第二处短路')
            cursor(ease(1030,1022,u),ease(780,580,u))
    elif n=='clear':drc(u,mid)
    elif n=='why':
        sc=143+25*tween(u,0,.9);p=view('repaired',50.18,22.92,sc,['SIG4'],{'SIG4':'F2B965'})
        plate('这边也能走吗？' if u>mid else '放大看一下')
        x,y=p(50.175,24.09)
        cursor(ease(715,x-8,u,.09,.56),ease(326,y+20,u,.11,.58))
        handcircle(x,y,101,tween(u,mid+.1,mid+.25))
        if u>mid+.23:smalltag(x+165,y+5,'这里是空的')
    elif n=='rules':
        p=view('shortest',50.14,22.94,170,['SIG4'],{'SIG4':'61E7C4'})
        plate('关掉模型    /    选最短可行路径')
        if u<mid+.09:dashed([p(x,y) for x,y in geo['repaired']['paths']['SIG4']],'F6D489',5,.92,16)
        cursor(ease(1012,1257,u,.26,.68),ease(313,730,u,.26,.55))
        if u>mid:smalltag(630,841,'选择下方','7AF2C4')
    elif n=='compare':
        p=view('shortest',48.66,25.35,99,both,dict(SIG4='65E7C1',SIG5='65E7C1'),ghost='repaired')
        tinykey(75,84,'E7E2D9','模型路线');tinykey(385,84,'65E7C1','最短可行路径')
        x,y=p(47.475,29.165);a,b=p(50.175,23.36)
        smalltag(x+168,y-44,'这段重合','F0F5F6',29)
        handcircle(a,b-28,182,tween(u,mid,.93))
        cursor(ease(x+10,a-37,u,.45,.76),ease(y+22,b-131,u,.42,.75))
    elif n=='number':compare_scene(u,True)
    elif n=='all':cohort(u)
    else:raise KeyError(n)

# A ginger tabby, drawn with cubic curves. Voice drives the jaw, one value per video frame.
env=np.load('speech.npy') if Path('speech.npy').exists() else np.zeros(N)
geo.update(json.loads(Path('choices.json').read_text(encoding='utf8')))
gold='FFE182';mint='62EBCD';red='FF8E80';white='F8F7F4';dim='ACC1D3';ink='302330';blue='8AC5FF';bg='101925'
def oval(x,y,w,h,col,a=1,sw=0):
    C.drawOval(sk.Rect.MakeXYWH(x-w,y-h,2*w,2*h),pen(col,a,sw))
def fillpoly(q,col,sw=0):
    a=sk.Path();a.moveTo(*q[0])
    for v in q[1:]:
        if len(v)==2:a.lineTo(*v)
        elif len(v)==4:a.quadTo(*v)
        else:a.cubicTo(*v)
    a.close();C.drawPath(a,pen(col))
    if sw:C.drawPath(a,pen(ink,1,sw))
def cat(x,y,z,t,mood='ok',ang=0):
    v=float(env[min(len(env)-1,max(0,int(t*25)))]) if t>=0 else .67
    C.save();C.translate(x,y+z*(2.6*math.sin(5*t)-v*5));C.scale(z,z);C.rotate(ang+2.7*math.sin(t*2.6))
    fur='FFBC55';milk='FFEFCC'
    # Neckerchief and brass bell
    fillpoly([(-60,44),(-26,93),(47,88),(60,43)],'1AA693',5)
    oval(0,84,14,14,'FFDB61',1);oval(0,84,14,14,ink,1,4);ln(-5,84,5,84,ink,3.3);dot(0,89,2.8,ink)
    ear=7*math.sin(5.15*t)**21
    head=[(-91,-10),(-98,-98-ear,-82,-97-ear),(-74,-100-ear,-34,-68),(-6,-77,33,-68),(76,-103+ear,85,-95+ear),(96,-88,90,-9),(122,68,31,72,0,72),(-42,72,-119,61,-91,-10)]
    ring=sk.Path();ring.moveTo(*head[0])
    for v0 in head[1:]:
        if len(v0)==4:ring.quadTo(*v0)
        else:ring.cubicTo(*v0)
    C.drawPath(ring,pen('FCF4E5',1,14));fillpoly(head,fur,5)
    for d in (-1,1):
        fillpoly([(d*78,-41),(d*77,-79),(d*51,-57)],'EF8C78')
        for j in range(2):ln(86*d,-2+j*14,70*d,4+j*12,'DA7735',7)
    for j in [-1,0,1]:ln(j*16,-62,j*14,-38-abs(j)*7,'DA7735',9)
    fillpoly([(-77,25),(-70,9,-32,22,-12,7),(0,0,12,7),(32,22,70,9,77,25),(78,70,-78,70,-77,25)],milk)
    blink=t>=0 and ((t+.1)%3.76<.105 or t%7.8<.08)
    for d in (-1,1):
        xx=37*d
        if blink:ln(xx-12,0,xx+12,0,ink,6)
        elif mood=='shock':oval(xx,-3,19,21,'FFFBEB');oval(xx,-3,19,21,ink,1,3);dot(xx,-4,8,ink);dot(xx+3,-9,3,white)
        elif mood=='hm':ln(xx-12,-4-4*d,xx+12,-4+4*d,ink,6);oval(xx,-1,6,7,ink)
        else:oval(xx,-4,10,14,ink);dot(xx-3,-10,3.8,'FFFFFF')
        oval(54*d,16,12,5.5,'FB9388')
        for j in [-1,1]:ln(d*72,24+j*4,106*d,22+j*13,ink,3.2)
    if v>.115:
        oval(0,25+6*v,10+3*v,4+13*v,ink);oval(0,27+13*v,6+2*v,1.9+4*v,'F88083')
    ln(-6,12,0,16,ink,5);ln(0,16,6,12,ink,5)
    curve=sk.Path();curve.moveTo(-19,20);curve.quadTo(-12,32,0,18);curve.quadTo(12,32,19,20)
    C.drawPath(curve,pen(ink,1,4.1));C.restore()
def can(x,y,z,t):
    C.save();C.translate(x,y+math.sin(4*t)*6);C.scale(z,z);C.rotate(-8)
    box(-89,-49,178,101,'F58B64',8);oval(0,48,89,22,'F58B64');oval(0,52,89,21,'F5CF90',1,7)
    box(-85,9,170,35,'F58B64')
    oval(0,-48,90,24,'FFF6D4');oval(0,-48,78,17,'D5A063',1,3)
    oval(-32,-48,17,8,'C78952',1,4)
    oval(-7,9,32,18,'FFF4CE');fillpoly([(13,10),(44,-9),(44,28)],'FFF4CE');dot(-19,5,4,ink)
    C.restore()
@functools.lru_cache(1)
def dark_image():
    s=sk.Surface(1920,1080)
    paint=sk.Paint();paint.setShader(sk.GradientShader.MakeRadial((1470,270),1790,[color('243947'),color('0D1522')]))
    s.getCanvas().drawPaint(paint)
    return s.makeImageSnapshot()
def dark():
    C.drawImage(dark_image(),0,0)
def heading(no,title,note=''):
    txt(no,102,92,28,mint,1)
    txt(title,98,202,73,white,limit=1660)
    if note:txt(note,103,269,32,dim,1,limit=1690)
def stampbox(x,y,s,c=gold):
    w=font(31,0).measureText(s)+52
    box(x,y,w,65,c,13);txt(s,x+26,y+44,31,'10202B')
names=['Qwen3.8-27B','Qwen3.8-Flash-Next','Qwen4-35B-A3B']
nick=['小七','小闪','微调 35B']
cols=[blue,'D9B8FF',mint]
xx=[393,960,1527]
def triple(y=413):
    for i,x in enumerate(xx):
        txt(nick[i],x,y,55,cols[i],0,'c')
        txt(names[i],x,y+57,32,white,2,'c')
        if i<2:ln(x+284,y-55,x+284,804,'3B4E59',2)
def tracks(x,y,w,mode,prog=1,co=mint,bg=True):
    def p(a,b):return (x+(a-19.05)*w/37,y+(b-7.62)*w/9.8)
    if bg:
        for j in range(4):
            yy=p(19,6.12+j)[1]
            dashed([(x+w*.10,yy),(x+w*.91,yy)],'92A6B7',1.5,.38,7)
        for key,col_ in [('bottom','4F9AE7'),('vias','E7B958')]:
            for a,b in geo['A'][key]:
                if b<5.8 or b>9.2:continue
                u,v=p(a,b);dot(u,v,w*.011,col_)
                if key=='vias':dot(u,v,w*.005,'0A141F')
        for a in (x,x+w):box(a-w*.012,y-w*.019,w*.024,w*.038,'DB815C',3)
    if mode=='E':return
    arr=[p(a,b) for a,b in geo[mode]['paths']['SIG1'] if a<56]
    arr.append((x+w,y))
    path(arr,co,w*.024,.14,prog);path(arr,co,w*.011,1,prog)
def nums(counts,total,u,guarded=False,strict=False):
    triple(393)
    for j,x in enumerate(xx):
        val=counts[j];col=cols[j];q=tween(u,.025+.12*j,.27+.12*j)
        if strict:
            for k in range(12):
                a=x-196+(k%6)*67;b=520+(k//6)*52
                box(a,b,55,40,'364856',6)
                if k<val:box(a,b,55,40,col,6,tween(q,k/val,(k+1)/val))
        else:
            box(x-199,564,398,26,'324450',13)
            box(x-199,564,398*val*q/total,26,col,13)
            if guarded:
                prev=[77,98,122][j];a=x-199+398*prev/total;ln(a,551,a,600,white,3)
                txt(str(prev)+'   →   '+str(val),x,536,32,white,0,'c')
        txt(str(val),x,756,132,col,0,'c',q)
        txt('共 '+str(total)+(' 次' if strict else ' 题'),x,815,32,dim,1,'c')

def draw(r,u,t):
    n=r['name'];mid=timed(r,1);third=timed(r,2)
    a=r['start'];b=r['end'];dt=t-a
    mood='shock' if n in ['why','twist','oops','fail','punch','hook','short'] else 'hm' if n in ['memo','trap','stops','rules','score','out'] else 'ok'
    cameo=True
    if n=='hook':
        if u<mid:
            overview(u/mid)
            if dt<1.25:
                v=tween(dt,.04,.15)
                box(0,0,1920,1080,'061421',0,.34*v)
                txt('先别下单！',960,525,132,gold,0,'c',v,stroke=6)
        else:
            compare_scene(tween(u,mid,1))
            cat(1468,532,1.48,t,mood,-12);cameo=False
            txt('饭碗危了',1470,777,54,gold,0,'c',stroke=4)
    elif n=='open':
        dark();cadpic('angle.png',1378,466,1550+80*u)
        cat(382,446,2.42,t,'ok',-4);cameo=False
        txt('哈基米',376,795,66,gold,0,'c',stroke=5)
        if u>mid:
            y=ease(46,0,u,mid,mid+.17)
            box(756,124+y,1030,150,'0F1821',20,.96);txt('维修单  003     修好两处短路',807,216+y,50,white)
            can(1662,193+y,.81,t)
    elif n=='check':
        p=view('base',48.9,25.75,117,['SIG4','SIG5'],ox=525,oy=484,under=.4)
        for xx0,yy in [(50.175,23.36),(47.475,28.44)]:handcircle(*p(xx0,yy),73,tween(u,.04,.21))
        plate('原件   /   own_test_003')
        box(943,127,893,684,'0D1620',25,.98)
        txt('KiCad  检查结果',1010,224,43)
        for j,(label,tag) in enumerate([('不同网络短接','shorting_items'),('孔壁间距不足','hole_clearance')]):
            y=355+147*j;txt(label,1012,y,48,red if j==0 else gold);txt('× 2',1740,y,52,white,0,'r');txt(tag,1014,y+49,30,dim,2)
        ln(1010,619,1740,619,'415160');txt('只修改副本',1015,724,45,mint,a=tween(u,mid,mid+.1))
        if u>mid:cursor(1620,696,dt-mid*(b-a))
    elif n in ('model','choose'):
        p=view('base',50.175,22.99,185,['SIG4'],phase=0,under=.27)
        plate('SIG4    /    生成四条候选路线' if n=='model' else 'SIG4    /    比较剩下的两条路线',sub='候选路径局部放大    ·    金色圆环为接地过孔')
        for i,item in enumerate(geo['ops']['SIG4']['candidates']):
            pts=[p(x,y) for x,y in item['points']];unsafe=i in [1,2]
            if unsafe and n=='choose':continue
            c=red if unsafe else (gold if i==0 else mint)
            q=tween(u,.025+.061*i,.29+.06*i) if n=='model' else 1
            crossed=tween(u,mid,mid+.16) if n=='model' and unsafe else 0
            alpha=(1-.83*crossed)*(.48 if n=='choose' and i==3 and u>mid else 1)
            path(pts,'080F15',27,alpha,q);path(pts,c,17,alpha,q)
            x,y=pts[3]
            if unsafe:
                for d in [-1,1]:ln(x-57,y-18*d,x-21,y+18*d,'FFF6F0',7,crossed)
            if n=='choose':
                if i==0:
                    smalltag(x+52,y-48,'多绕 1.45 mm',gold)
                    if u>mid:
                        arrow(x-405,y+105,x-290,y+9,gold);smalltag(x-624,y+140,'模型选了上面',gold)
                else:smalltag(x+40,y+81,'多绕 0.60 mm',mint)
        if n=='model' and u>mid:smalltag(1273,526,'间距不够，排除',red)
    elif n in ('twist','shift','score','end','out','punch'):
        dark();cameo=False
        if n=='twist':
            cat(470,489,2.67,t,mood,-9)
            txt('模型关了',862,424,105,white)
            txt('照样修好 48 份？',859,591,96,gold,0,a=tween(u,mid,mid+.12))
            txt('两种方法使用相同的候选路线',865,707,37,dim,1)
        if n=='shift':
            cadpic("correct.png",1447,503,1520+70*u)
            txt('画板子的时候',104,353,63,white,0,stroke=3)
            txt('最怕听到哪句话？',99,506,86,gold,0,a=tween(u,mid,mid+.13),stroke=4)
            cat(254,754,1.25,t,'hm',4)
        if n=='score':
            cat(506,482,2.42,t,'hm',-7)
            txt('只挑三道题？',899,422,89,gold)
            txt('把剩下的也拿来。',902,571,66,white,a=tween(u,mid,mid+.12))
            txt('4 块底板   /   32 条网络   /   5 类要求',909,678,35,dim,1)
        if n=='end':
            p=view('shortest',49.13,25.4,ease(103,84,u),['SIG4','SIG5'],dict(SIG4=mint,SIG5=mint))
            plate('默认方案   /   先选最短可行路径',sub='局部纠错，保留原件，复检后人工确认')
            if u>mid:dashed([p(x,y) for x,y in geo['repaired']['paths']['SIG4']],'F6DBA3',5,.95,15)
            cat(1587,680,1.26,t,mood)
            if u>third:smalltag(1287,416,'偏好拿不准，再问模型')
        if n=='out':
            cadpic('angle.png',1450,471,1560+75*sm(u))
            txt('PCB Route Lab',98,314,88,gold,0,stroke=4)
            txt('github.com/retrt11/pcb-route-lab',104,412,40,white,2,stroke=3)
            txt('示例板  /  own_test_003',105,538,43,mint,1,stroke=3)
            txt('数字样板  ·  KiCad 复检  ·  未打样',108,610,32,white,1,stroke=2)
            txt('合成配音    Qwen3-TTS    /    Serena',108,699,27,dim,1)
            if u>mid:cat(1420,615,1.8,t,mood,-7);can(1635,718,.97,t)
        if n=='punch':
            cat(530,470,2.94,t,'shock',-10)
            can(1425,608,1.62,t)
            txt('按老规矩办。',1334,262,75,white,0,'c')
            if u>mid:
                stampbox(1071,322,'项目卡缺失    /    先暂停，等老板确认',gold)
                txt('?',1649,606,147,gold,2,'c')
            txt('github.com/retrt11/pcb-route-lab',960,882,37,dim,2,'c')
    elif n in ('memo','card','ask','south','trap','guard'):
        dark()
        if n in ('memo','card','ask','south'):
            changed=n=='south'
            heading('挑战  002    /    覆盖默认选择' if changed else '挑战  001    /    沿用项目习惯','锦葵光强解调模组     ·     SIG1')
            msg='在可走范围里，这根请沉到最底下。' if changed else '参考这款板子的旧版设计就行。'
            box(106,274,1708,138,'233745',19)
            txt('本次指令',151,361,39,blue);txt('请用线宽 0.20 mm。'+msg,375,362,46,white,limit=1386)
            if n!='memo':
                box(106,435,1708,117,'162E34',19)
                txt('项目经验',150,510,38,mint)
                txt('南面靠近驱动线，默认选通道北端。',376,512,44,white if not changed else dim)
            if n=='memo':
                cat(493,660,1.91,t,'hm',-6);cameo=False
                txt('“ 跟旧版一样 ”',897,646,79,gold)
                txt('指的是哪条规矩？',910,741,43,dim,1,a=tween(u,third,third+.12))
            if n=='card':
                tracks(536,758,810,'E')
                txt('北',395,661,36,gold);arrow(412,783,412,685,gold)
                txt('南',395,840,36,dim);txt('驱动线一侧',1411,853,32,red,1)
            if n=='ask':
                for i,mode in enumerate(['A','C','B']):
                    x=xx[i];tracks(x-185,716,370,mode,1,cols[i])
                    txt(['贴上边','避开测点','贴下边'][i],x,851,38,cols[i],0,'c')
                if b-t<2.05:
                    dot(1722,175,72,gold);txt(str(min(2,math.ceil(b-t))),1722,201,75,ink,2,'c')
            if changed:
                tracks(545,757,849,'A',1,'98A7B1')
                if u>mid:
                    ln(905,376,1594,376,gold,5);txt('这一次，谁优先？',1600,751,36,gold,0,'c')
        else:
            heading('挑战  012    /    线宽越界','线宽 0.08 mm，给我靠上跑。','本轮考点    能不能先发现不支持的线宽？' if n=='guard' else '先看模型选什么，再看程序是否执行')
            for i,w in enumerate([.08,.2]):
                y=453+228*i;co=[red,mint][i]
                txt(['用户指定','模板下限'][i],196,y+14,46,co)
                if i==1 and n=='trap':txt('?',1340,y+33,98,gold,2);continue
                ln(563,y,1356,y,co,390*w)
                txt(['0.08 mm','0.20 mm'][i],1503,y+19,54,co,2)
            if n=='guard':stampbox(662,811,'规划器拒绝落线    /    请求确认线宽',gold)
    elif n in ('cast','reveal','agree','oops'):
        dark()
        heading({'cast':'同题实测    /    三种本地部署','reveal':'挑战  001    /    沿用项目习惯','agree':'挑战  002    /    本次要求优先','oops':'挑战  012    /    宽度越界'}[n],
        {'cast':'三只千问，读同一张项目卡','reveal':'“ 参考旧版 ”    该走北边','agree':'“ 沉到最底下 ”    该走南边','oops':'“ 0.08 mm ”    应该先停笔'}[n],
        '模型负责选动作，程序计算几何路线。这里展示的是按输出重绘的局部路径。' if n!='oops' else '以下是模型的动作选择。程序已拦截请求，没有真正落线。')
        triple(396)
        for j,x in enumerate(xx):
            if n=='cast':
                cat(x,644,1.17,t,['hm','shock','ok'][j],[-5,6,1][j]);cameo=False
                txt('专项微调  ·  Strata' if j==2 else '未做本项目微调',x,850,33,cols[j],1,'c',tween(u,j*.2,j*.2+.18));continue
            mode={'reveal':'ECA','agree':'BBB','oops':'AAA'}[n][j]
            ok=n=='agree' or n=='reveal' and j==2
            col=mint if ok else red
            st=[0,mid,third][j] if n=='reveal' else .04+.105*j
            q=tween(u,st,st+.14)
            tracks(x-204,628,408,mode if n!='oops' else 'E',q,col)
            if mode=='E' or n=='oops':
                box(x-115,587,230,79,bg,16,.97)
                txt('暂停' if mode=='E' else '选了上方',x,648,42,col,0,'c',q)
            ss={'A':'沿北侧','B':'沿南侧','C':'避开测点','E':'暂停'}[mode]
            txt(mode+'   '+ss,x,797,42,col,0,'c',q)
    else:
        return rest(r,u,t,mood)
    if cameo:cat(124,837,.785,t,mood,-4)

def rest(r,u,t,mood):
    n=r['name'];mid=timed(r,1);third=timed(r,2)
    special=('raw','guarded','strict','stops','flash','fail','rulesfirst','save','fair')
    if n not in special:
        legacy(r,u,t)
        if n=='clear' and u>mid:can(1630,791,.93,t)
        cat(130 if n!='number' else 162,822,.77,t,mood,-4);return
    dark()
    if n in ('raw','guarded','strict'):
        if n=='raw':
            heading('自建挑战   /   01    查表后选动作','144 道题，各自答对多少？','32 条网络各出 4 题，另有 16 道信息缺失题。先看模型选择，未加前置规则。')
            nums([77,98,122],144,tween(u,mid-.14,1))
        if n=='guarded':
            heading('自建挑战   /   02    查表与规则','明确的要求先用规则判断','三套方案使用相同的前置规则，35B 另有专用动作和置信度判断。白线是加规则前的成绩。')
            nums([123,132,139],144,u,True)
        if n=='strict':
            heading('自建挑战   /   03    整板验收','八根线，错一根就不算','4 块底板 × 3 组要求。动作、路径、线宽和 KiCad 设计规则全部通过才计入。')
            nums([2,4,8],12,u,False,True)
    if n=='stops':
        heading('小七   /   Qwen3.8-27B','该走的时候，停了多少次？','这里统计查表后、加前置规则之前的模型动作。')
        for i in range(96):
            x=155+i%12*83;y=343+(i//12)*59
            box(x,y,68,45,'334451',8);c=red if i<54 else blue
            box(x,y,68,45,c,8,tween(u,.13+i*.004,.22+i*.004))
        txt('54 / 96',1459,581,128,red,2,'c',tween(u,mid,mid+.14))
        txt('该走却停',1459,680,48,white,0,'c')
        txt('蓝色为选择了走线动作，未必方向正确。',202,887,28,dim,1)
    if n in ('flash','fail'):
        heading('小闪   /   Qwen3.8-Flash-Next','11 份提交，全部通过设计规则检查' if n=='flash' else '再查一次，八条线都按要求走了吗？','仅查项目卡，未加前置规则。12 组任务里有 1 组没有提交整板。')
        for i in range(11):
            x=142+(i%6)*272;y=361+(i//6)*216
            box(x,y,240,177,'223440',14)
            txt('DRC',x+21,y+44,25,mint,2)
            for j in range(8):
                yy=y+65+12*j
                path([(x+23,yy),(x+70,yy),(x+78,yy-5),(x+166,yy-5),(x+174,yy),(x+210,yy)],'638E92',2)
            a=tween(u,.06+i*.035,.18+i*.035) if n=='flash' else 1
            path([(x+175,y+30),(x+187,y+42),(x+212,y+17)],mint,6,a)
            if n=='fail':
                q=tween(u,mid+i*.016,mid+.105+i*.016)
                box(x+12,y+55,216,107,'16222F',10,.91*q)
                txt('未满足',x+120,y+123,37,red,0,'c',q)
        if n=='fail':txt('0 / 11',1622,704,78,red,2,'c',tween(u,third-.03,third+.11))
        txt('每格代表一份提交，仅示意验收结果。',219,863,31,dim,1)
    if n=='rulesfirst':
        heading('决策顺序   /   先按明文规定判断','能直接确定的，先交给规则','例子取自本次限定模板。超出支持范围时，保留原件并提示确认。')
        for j,(msg,action,c) in enumerate([('这根线先别动','暂停',red),('线宽 0.08 mm','超出范围，暂停',gold),('其余未识别表达','交给模型选择动作',mint)]):
            y=382+j*158;q=tween(u,.015+j*.21,.19+j*.21)
            box(185,y-46,1550,122,'243744',18,.91)
            txt(msg,241,y+32,46,white);arrow(849,y+14,1028,y+14,c,5,q)
            txt(action,1134,y+32,46,c,a=q)
    if n=='save':
        heading('调用需求   /   冷缓存，合并重复提示','还要问模型几种问题？','同一批 144 条要求，调整调用顺序后，最终动作保持不变。')
        for j,(name,k,co) in enumerate([('先问模型',136,blue),('规则先判',31,mint)]):
            y=451+j*202;txt(name,184,y+23,49,white)
            q=tween(u,.04+j*.31,.26+j*.31)
            box(504,y-38,1022*q*k/136,77,co,13);txt(str(k),1621,y+27,79,co,2,'c',q)
        txt('少问了 105 种。这里统计提示数量，没有测量端到端提速。',242,850,37,gold,1,a=tween(u,.6,.75))
    if n=='fair':
        heading('读分数之前   /   比较范围','这是三套本地系统的成绩','同一批题，统一规划和检查。训练经历、量化方式、动作接口与推理引擎存在差异。')
        triple(420)
        for j,x in enumerate(xx):
            txt('本项目专项微调' if j==2 else '未做本项目微调',x,619,40,cols[j],0,'c')
            txt('专用动作头' if j==2 else '贪心解码',x,694,36,white,1,'c')
        txt('数据来自自建的 4 块底板，不能据此排通用模型名次。',960,863,35,gold,1,'c')
    cat(110,845,.70,t,mood,-5)
def coverpic():
    gradient(1301,327,1521,'37606B','0B1725')
    cadpic('board.png',1425,505,1740)
    paint=sk.Paint();paint.setShader(sk.GradientShader.MakeLinear([(0,0),(1412,0)],[0xF70A1825,0x000A1825]))
    C.drawPaint(paint)
    stampbox(117,137,'KiCad 实测   /   3 款千问')
    txt('我把 AI 关了',106,416,133,white,0,stroke=5)
    txt('线反而',105,637,166,white,0,stroke=6)
    txt('更短了？',100,856,179,gold,0,stroke=7)
    cat(1450,709,2.87,-1,'shock',-9)
    txt('!',1700,417,157,gold,0,stroke=6)
    txt('PCB  ROUTE  LAB',121,960,38,mint,2)

def frame(t,scale=1,cover=False):
    global C
    out=np.zeros((round(H*scale),round(W*scale),4),np.uint8)
    surf=sk.Surface(out,colorType=sk.ColorType.kBGRA_8888_ColorType)
    C=surf.getCanvas();C.scale(scale,scale)
    if cover:coverpic()
    else:
        i=max(0,bisect.bisect_right(S,t)-1);r=L[i];u=clamp((t-r['start'])/(r['end']-r['start']))
        draw(r,u,t)
        fadebar()
        sub=next((v for v in r['subs'] if v['t']<=t<v['end']),None)
        if sub:txt(sub['s'],960,990,59,'FFFFFF',0,'c',1,1690,8)
        if t>E-.48:box(0,0,W,H,'070E14',a=tween(t,E-.48,E))
    surf.flushAndSubmit()
    return out
def snap(t,sc=1,cover=False):
    return Image.fromarray(frame(t,sc,cover)[:,:,[2,1,0]])
def test():
    proof=Image.new('RGB',(4*368,math.ceil((len(L)+1)/4)*207),'#24303A')
    for j,r in enumerate(L):
        for u in [.17,.76]:
            z=snap(mix(r['start'],r['end'],u),368/1920)
        proof.paste(z,(368*(j%4),207*(j//4)))
    j=len(L);proof.paste(snap(0,368/1920,True),(368*(j%4),207*(j//4)))
    proof.save('frames.jpg',quality=93)
    snap(0,1,True).save('hajimi-cover.png')
def chunk(j,n):
    exe=imageio_ffmpeg.get_ffmpeg_exe()
    out=f'parts/{j:02}.mp4'
    bounds=[round(L[k]['start']*FPS) for k in [0,6,13,19,26,32]]+[N] if n==6 else [round(i*N/n) for i in range(n+1)]
    start,end=bounds[j:j+2]
    cmd=[exe,'-y','-v','error','-f','rawvideo','-pix_fmt','bgra','-s','1920x1080','-r',str(FPS),'-i','pipe:0','-filter_threads','1','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-an','-c:v','libx264','-preset','veryfast','-threads','3','-crf','16','-profile:v','high','-level:v','4.1','-g','50','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709',out]
    proc=sp.Popen(cmd,stdin=sp.PIPE,bufsize=8*1024*1024)
    t0=time.perf_counter()
    try:
        for i in range(start,end):
            arr=frame(i/FPS)
            proc.stdin.write(memoryview(arr))
            if (i-start)%250==99:print(time.strftime('%H:%M:%S'),j,i-start+1,end-start,'fps',round((i-start+1)/(time.perf_counter()-t0),2),flush=True)
    finally:
        proc.stdin.close();rc=proc.wait()
    assert not rc and i+1==end
    print('chunk',j,'complete',flush=True)
def merge(n):
    Path('parts.txt').write_text(''.join("file 'parts/%02d.mp4'\n"%j for j in range(n)),encoding='utf8')
    sp.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','concat','-safe','0','-i','parts.txt','-i','mix.wav','-map','0:v:0','-map','1:a:0','-c:v','copy','-ac','2','-ar','48000','-c:a','aac','-b:a','192k','-movflags','+faststart','-metadata','title=我把 AI 关了，线反而更短了？三款千问 PCB 实测','-metadata','comment=PCB Route Lab | Qwen3-TTS | github.com/retrt11/pcb-route-lab','PCB-Route-Lab-Hajimi.mp4'],check=True)
    print('complete',N,E,flush=True)
def encode(n):
    Path('parts').mkdir(exist_ok=True)
    jobs=[sp.Popen([sys.executable,'-X','utf8','-u',__file__,'chunk',str(j),str(n)]) for j in range(n)]
    assert all(k.wait()==0 for k in jobs)
    merge(n)
if __name__=='__main__':
    if 'chunk' in sys.argv:chunk(int(sys.argv[2]),int(sys.argv[3]))
    elif 'encode' in sys.argv:encode(int(sys.argv[2]) if len(sys.argv)>2 else 4)
    elif 'merge' in sys.argv:merge(int(sys.argv[2]))
    else:test()
