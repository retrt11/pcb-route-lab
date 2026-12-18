"""Camera, PCB geometry and measured comparisons for the Chinese recut."""
import skia as sk
from pathlib import Path
import os,sys,math,time,functools,json,subprocess as sp,bisect
import numpy as np,imageio_ffmpeg
from PIL import Image
W,H=1920,1080
FPS=30
geo=json.loads(Path('geometry.json').read_text(encoding='utf8'))
pieces=json.loads(Path('pieces.json').read_text(encoding='utf8'))
if Path('edit.json').exists():L=json.loads(Path('edit.json').read_text(encoding='utf8'))
else:L=[dict(name=n,start=i*6,end=i*6+6,subs=[dict(s=x,t=i*6+6*k/len(c),end=i*6+6*(k+1)/len(c)) for k,x in enumerate(c)]) for i,(n,*c) in enumerate(pieces)]
S=[b['start'] for b in L];E=L[-1]['end'];N=math.ceil(E*FPS)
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
def still(n):return sk.Image.open(n)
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
def memory(u,mode,second):
    p=view('south' if mode=='down' else 'north',37.5,27.76,42.5,['SIG5'],{'SIG5':'6BE4BF' if mode=='down' else 'FFCD63'},ox=960,oy=584,ghost='north' if mode=='down' else None,under=.24)
    if mode=='memo':
        box(0,0,1920,1080,'0E151A',0,.3)
    box(80,89,1760,225,'101820',17,.97);box(80,89,8,225,'65DCC5',4)
    txt('银杉光电采集模块    /    SIG5',122,151,31,'98ADBC',1)
    message={'memo':'项目沿用原有布线习惯，帮我选路。','up':'本版的噪声源移到了南边。优先沿最北的空行走。','ask':'上方要加器件，选最下侧的通道。','down':'上方要加器件，选最下侧的通道。'}[mode]
    txt('项目备注' if mode=='up' else '本次要求',122,247,39,'73E3C6')
    l=len(message) if mode in ('up','down') else round(len(message)*tween(u,.08,.66))
    txt(message[:l],369,248,45,'F9F7F0',0,limit=1400)
    if l<len(message):ln(373+font(45,0).measureText(message[:l]),204,373+font(45,0).measureText(message[:l]),251,'E9EFEA',3)
    if mode=='up':
        arrow(570,386,570,499);smalltag(602,422,'沿用项目偏好')
    if mode=='ask':
        a=tween(u,.31,.49)
        box(395,457,337,94,'FDBE74',9,.15*a)
        dashed([(395,457),(732,457),(732,551),(395,551),(395,457)],'FFC578',3,a)
        txt('预留位置',560,449,25,'FFD585',1,'c',a,stroke=2)
    if mode=='down':
        tinykey(164,782,'E7E2D9','原路线');tinykey(510,782,'6BE4BF','本次路线')
        a=tween(u,.1,.34)
        x=788;top=p(31,26.44)[1];bot=p(31,28.44)[1]
        arrow(x,top+5,x,bot-5,'FCE471',4,a);txt('2 mm',x+23,(top+bot)/2+12,36,'FFE673',2,a=a,stroke=4)
def eight(u):
    gradient(480,245,1510,'25303D','111821')
    plate('换成整板，八根线要同时做对',95,120,'4 块底板，每块 3 组要求   ·   微调 35B + 查表 + 规则')
    data=groupBoards
    for i,j in enumerate(data):
        x=112+int(i%4)*311;y=256+int(i//4)*202
        vis=tween(u,.035+i*.026,.15+i*.026)
        ok=j['all_actions'] and j['all_constraints'] and j.get('drc_pass',False)
        co=('63E3BB' if ok else 'F7A485')
        box(x,y,272,165,'21323B',7,.9)
        for z in range(8):
            yy=y+22+17*z;off=4*(1 if (z+i)%2 else -1)
            path([(x+22,yy),(x+62,yy),(x+72,yy+off),(x+168,yy+off),(x+178,yy),(x+250,yy)],co,3,vis,vis)
        dot(x+243,y+28,18,'0E171D',vis)
        if ok:path([(x+234,y+28),(x+241,y+34),(x+252,y+22)],co,4,vis)
        else:txt('!',x+243,y+37,25,co,2,'c',vis)
    txt('8 / 12',1578,548,112,'FFF0C4',0,'c',tween(u,.40,.52))
    txt('整板全部符合',1578,620,39,'F1F3F4',1,'c',tween(u,.46,.57))
    txt('每格代表一次任务。动作、走线、线宽、规则检查全部通过才记成功。',114,889,29,'C0CED7',1)
groupBoards=json.loads(Path('boards.json').read_text(encoding='utf8'))['boards']
assert len(groupBoards)==12 and sum(bool(z['all_actions'] and z.get('drc_pass')) for z in groupBoards)==8
sortedOrbits=[str(x) for x in sorted(Path('orbit').glob('k*.png'))]

def draw(r,u,t):
    n=r['name'];mid=timed(r,1)
    both=['SIG4','SIG5']
    if n=='hook':
        if u<mid:overview(u/mid)
        elif u<timed(r,2):
            p=view('repaired',49.05,25.02,107,both,dict(SIG4='F7B560',SIG5='F7B560'))
            plate('模型选的路线');cursor(1244+math.cos(5*u)*192,248+u*113)
        else:compare_scene(u)
    elif n in ['find','short','two']:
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
    elif n=='model':
        y=tween(u,mid,.77);sc=103-9*y
        p=view('repaired',49.75,24.96,sc,['SIG4','SIG5'],dict(SIG4='68E4BE',SIG5='68E4BE'),ghost='base')
        plate('修复副本    /    模型选路')
        x,v=p(50.175,21.61);arrow(x+265,v+73,x+88,v+9,a=y)
        if y>.7:smalltag(x+275,v+83,'往上绕')
        cursor(ease(650,x-30,u,.21,.63),ease(348,v+23,u,.2,.61))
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
    elif n=='shift':
        gradient(1070,300,1250,'32424F','0F151D')
        cadpic("correct.png",1396,513,1580+36*u)
        txt('那模型能干嘛？',100,465,84,'FFEA8D',0,stroke=3)
        txt('换个问题试试',107,564,41,'F2F6FB',1,a=tween(u,mid,mid+.17),stroke=3)
    elif n in ('memo','up','ask','down'):memory(u,n,mid)
    elif n=='limit':eight(u)
    elif n=='end':
        p=view('shortest',49.13,25.4,ease(103,84,u),both,dict(SIG4='64EBC3',SIG5='64EBC3'))
        plate('默认设置   /   优先走最短可行路径',sub='模型建议保留作对照')
        if u>mid:dashed([p(x,y) for x,y in geo['repaired']['paths']['SIG4']],'F6DBA3',5,.95,15)
    elif n=='out':
        gradient(1200,275,1170,'465461','0D151F')
        cadpic('angle.png',1400,476,1550+75*sm(u))
        txt('PCB Route Lab',102,390,86,'FFF5D6',0,stroke=3)
        txt('github.com/retrt11/pcb-route-lab',109,483,40,'FFFFFF',2,stroke=2)
        txt('示例板  /  own_test_003',108,592,37,'99E8CF',1,stroke=3)
        txt('数字样板  ·  KiCad 复检  ·  未打样',110,667,30,'F1F5F8',1)
        txt('配音  Qwen3-TTS  /  Serena',111,758,24,'B4C5D2',1)
    else:raise KeyError(n)
def frame(t,scale=1,cover=False):
    global C
    out=np.zeros((round(H*scale),round(W*scale),4),np.uint8)
    surf=sk.Surface(out,colorType=sk.ColorType.kBGRA_8888_ColorType)
    C=surf.getCanvas();C.scale(scale,scale)
    if cover:
        gradient(1360,440,1480,'33505F','0D1723')
        cadpic('board.png',1415,555,1734)
        txt('AI 修好了短路',87,382,104,'FFFDF4',0,stroke=6)
        txt('我把它关了',82,570,139,'FFE362',0,stroke=6)
        txt('结果线更短了',88,760,123,'FFFFFF',0,stroke=6)
        txt('KiCad  实测',98,917,47,'9ADBCD',0,stroke=3)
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
    proof=Image.new('RGB',(3*480,7*270),'#24303A')
    for j,r in enumerate(L):
        for u in [.12,.32,.57,.78]:
            z=snap(mix(r['start'],r['end'],u),.25)
            if u==.78:proof.paste(z,(480*(j%3),270*(j//3)))
    proof.paste(snap(0,.25,True),(480,1620));proof.save('frames.jpg',quality=92)
    snap(0,1,True).save('cover.png')
def encode():
    exe=imageio_ffmpeg.get_ffmpeg_exe()
    dest='PCB-Route-Lab-v2.mp4'
    cmd=[exe,'-y','-hide_banner','-loglevel','warning','-f','rawvideo','-pix_fmt','bgra','-s','1920x1080','-r',str(FPS),'-i','pipe:0','-i','mix.wav','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-map','0:v','-map','1:a','-c:v','libx264','-preset','veryfast','-threads','10','-crf','16','-profile:v','high','-level:v','4.1','-g','60','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-movflags','+faststart','-ar','48000','-c:a','aac','-b:a','192k','-metadata','title=AI 修好了短路，我把它关了再试一次','-metadata','comment=PCB Route Lab. Original CAD renders and Qwen3-TTS narration. https://github.com/retrt11/pcb-route-lab',dest]
    proc=sp.Popen(cmd,stdin=sp.PIPE,bufsize=8*1024*1024)
    t0=time.perf_counter()
    try:
        for i in range(N):
            proc.stdin.write(memoryview(frame(i/FPS)))
            if i%150==149:print(time.strftime('%H:%M:%S'),i+1,N,'fps',round((i+1)/(time.perf_counter()-t0),2),flush=True)
    finally:
        proc.stdin.close();rc=proc.wait()
    assert not rc and i+1==N
    print('complete',dest,N,E,flush=True)
if __name__=='__main__':
    if 'encode' in sys.argv:encode()
    else:test()
