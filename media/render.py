"""Motion graphics engine. Device-independent 1920 x 1080 artboard, all PCB dimensions in mm."""
from pathlib import Path
import math,os,sys,time,functools,json
import skia as sk
import numpy as np
import qrcode
from PIL import Image
D=json.loads(Path('evidence.json').read_text(encoding='utf8'))
L=json.loads(Path('timeline.json').read_text(encoding='utf8'))
T=[z['start'] for z in L]+[L[-1]['end']]
END=T[-1]
U='https://github.com/retrt11/pcb-route-lab'
W,H=1920,1080
BG='07191E'; INK='0B2228'; WHITE='F3FAF3'; GRAY='A7C0C2';PAPER='F1F2E8';MUTED='44636A'
BRIGHT='66F6C5'; GREEN='00775E'; AMBER='FFD166'; ORANGE='F7AA52'; RED='FF736A'; DARKRED='BC3538'; AQUA='7ACCF8'
TURQ='25E5B3'; PAD='F8C475'
fonts=[sk.Typeface.MakeFromFile(p) for p in ['CN840.ttf','CN555.ttf',os.getenv('MONO_FONT',str(Path(os.getenv('WINDIR','.'))/'Fonts/consolab.ttf'))]]
if not all(fonts):raise RuntimeError("Set MONO_FONT and run fonts.py before rendering")
@functools.lru_cache(maxsize=400)
def font(s,i):
    f=sk.Font(fonts[i],s)
    f.setSubpixel(True);f.setHinting(sk.FontHinting.kNone)
    return f
def sat(x):return max(0.,min(1.,x))
def ease(x):x=sat(x);return x*x*(3-2*x)
def lerp(x,y,u):return x+(y-x)*u
def smooth(t,start,d=1.):return ease((t-start)/d)
def out(t,start,d=.6):return 1-(1-sat((t-start)/d))**3
def after(i,delay=0,d=.65):return smooth(now,T[i]+delay,d)
def swing(k=1):return .5-.5*math.cos(2*math.pi*now*k)
def color(h,a=1.):return (int(255*sat(a))<<24)|int(h,16)
@functools.lru_cache(maxsize=4096)
def cached(h,alpha,w):
    p=sk.Paint(Color=color(h,alpha/255),AntiAlias=True)
    if w>0:
        p.setStyle(sk.Paint.kStroke_Style);p.setStrokeWidth(w)
        p.setStrokeCap(sk.Paint.kRound_Cap);p.setStrokeJoin(sk.Paint.kRound_Join)
    return p
def paint(h,a=1,w=0):return cached(h,round(sat(a)*255),round(w,2))
def text(s,x,y,size,h=WHITE,i=0,align='l',a=1,wmax=None):
    if a<=0:return
    s=str(s);f=font(size,i);width=f.measureText(s)
    if wmax and width>wmax:
        f=font(round(size*wmax/width,1),i);width=f.measureText(s)
    if align=='c':x-=width/2
    if align=='r':x-=width
    C.drawString(s,x,y,f,paint(h,a))
def box(x,y,w,h,col,r=0,a=1,b=0):
    if a<=0 or w<=0 or h<=0:return
    rec=sk.Rect.MakeXYWH(x,y,w,h)
    if r:C.drawRoundRect(rec,r,r,paint(col,a,b))
    else:C.drawRect(rec,paint(col,a,b))
def dot(x,y,r,col,a=1,b=0):
    if r>.01 and a>0:C.drawCircle(x,y,r,paint(col,a,b))
def segment(x,y,u,v,col,b=3,a=1):
    if a>0:C.drawLine(x,y,u,v,paint(col,a,b))
def line(pts,col,b=3,a=1,progress=1):
    if a<=0 or progress<=0:return
    path=sk.Path();path.moveTo(*pts[0])
    for q in pts[1:]:path.lineTo(*q)
    if progress<.9999:
        pm=sk.PathMeasure(path,False);path=sk.Path();pm.getSegment(0,pm.getLength()*progress,path,True)
    C.drawPath(path,paint(col,a,b))
def at(pts,p):
    ds=[math.dist(a,b) for a,b in zip(pts,pts[1:])];d=sum(ds)*sat(p)
    for a,b,m in zip(pts,pts[1:],ds):
        if d<=m:return (lerp(a[0],b[0],d/m),lerp(a[1],b[1],d/m))
        d-=m
    return pts[-1]
def rectclip(x,y,w,h,r=0):
    C.save()
    C.clipRRect(sk.RRect.MakeRectXY(sk.Rect.MakeXYWH(x,y,w,h),r,r),True)
def pill(x,y,s,bg,fg=INK,size=28,width=0):
    w=width or font(size,0).measureText(s)+44
    box(x,y,w,size+29,bg,11);text(s,x+w/2,y+size+6,size,fg,align='c')
def check(x,y,col,sz=1,a=1):
    line([(x-13*sz,y),(x-4*sz,y+9*sz),(x+14*sz,y-11*sz)],col,5*sz,a)
def cross(x,y,col,sz=1,a=1):
    for d in [-1,1]:segment(x-10*sz,y-10*d*sz,x+10*sz,y+10*d*sz,col,4*sz,a)
def arrow(x,y,x2,y2,col=WHITE,b=5,a=1,sz=16):
    segment(x,y,x2,y2,col,b,a);v=math.atan2(y2-y,x2-x)
    for ang in (v+.63,v-.63):segment(x2,y2,x2-sz*math.cos(ang),y2-sz*math.sin(ang),col,b,a)
def panel(x,y,w,h,light=False):
    box(x,y,w,h,'FCFCF6' if light else '102D32',24)
    box(x,y,w,h,'CDDCD5' if light else '305258',24,1,2)
def grid(x,y,w,h,step,co='9EDACC',a=.07):
    for xx in np.arange(x,x+w,step):segment(xx,y,xx,y+h,co,1,a)
    for yy in np.arange(y,y+h,step):segment(x,yy,x+w,yy,co,1,a)
def base(light=False):
    C.clear(color(PAPER if light else BG))
    grid(0,0,W,H,80,MUTED if light else '94B7BD',.055 if light else .045)
def header(n,s,sub,light=False):
    co=GREEN if light else BRIGHT;fg=INK if light else WHITE
    pill(90,62,n,co,WHITE if light else INK,26,85)
    text(s,199,103,36,fg)
    text(sub,1830,102,28,MUTED if light else GRAY,2,'r')
    segment(90,145,1830,145,fg,1,.2)
def ring(x,y,r,col=RED,shift=0,labels=None,a=1):
    if a<=0:return
    p=(now*.86+shift)%1
    dot(x,y,r+41*p,col,a*.6*(1-p),3)
    dot(x,y,r,col,a,6);dot(x,y,r-4,col,.09*a)
    for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
        segment(x+dx*(r-5),y+dy*(r-5),x+dx*(r+12),y+dy*(r+12),col,3,a)
    if labels:
        xt,yt,s=labels
        line([(x+r*.71,y-r*.71),(x+r*.71+35,y-r*.71-35),(xt,yt)],col,3,a)
        text(s,xt+10,yt+8,30,col,2,a=a)
def pcb(tag,cx,cy,scale,x0=38,y0=25.4,*,hot=(),omit=(),dim=False,signal=False,progress=1,back=True,detail=True):
    data=D[tag]
    def xy(x,y):return (cx+(x-x0)*scale,cy+(y-y0)*scale)
    def pts(path):return [xy(*q) for q in path]
    X,Y=xy(0,0);s=scale
    box(X+3,Y+11,76*s,50.8*s,'01090B',s*.84,.55)
    box(X,Y,76*s,50.8*s,'0A3935',s*.84)
    box(X,Y,76*s,50.8*s,'51907E',s*.84,1,2)
    if s>31:
        xg=max(X+s, X+math.floor((-X)/s)*s);yg=max(Y+s,Y+math.floor((-Y)/s)*s)
        grid(xg,yg,min(74*s,2050-xg),min(49*s,1250-yg),s,'75BDAD',.089)
    if back:
        for xy0 in data['bottom']:
            if signal and abs(xy0[1]-27.94)>1.51:continue
            u,v=xy(*xy0)
            if -50<u<1970 and -50<v<1130:
                dot(u,v,s*.31,'337573',.68)
                dot(u,v,s*.3,'70B8B0',.65,max(1,s*.022))
                if s>47:segment(u-s*.12,v,u+s*.12,v,'88DDD0',2,.5)
    for name,path in data['paths'].items():
        if name in omit or signal and name!='SIG5':continue
        coords=pts(path);w=data['widths'].get(name,.24)*s
        if min(q[1] for q in coords)>1130 or max(q[1] for q in coords)<-70:continue
        c=AMBER if name in hot else 'DDA968'
        alpha=.3 if dim and name not in hot else 1
        line(coords,'051719',w+.18*s,.65*alpha,progress)
        line(coords,c,w,alpha,progress)
        line(coords,'FFEBB9',max(.65,w*.21),alpha*.43,progress)
    for xx,yy in data['vias']:
        if signal and abs(yy-27.94)>1.51:continue
        u,v=xy(xx,yy)
        if -60<u<1980 and -60<v<1140:
            dot(u,v,s*.41,'11292A')
            dot(u,v,s*.35,'EDBC74')
            dot(u,v,s*.255,'9B753F')
            dot(u,v,s*.177,'06191B')
            dot(u,v,s*.18,'F4D8A7',.83,max(.6,s*.022))
    for name,x,y,w,h,kind in data['pads']:
        if signal and name!='SIG5':continue
        u,v=xy(x,y)
        if kind=='circle':
            dot(u,v,w*s*.5,PAD);dot(u,v,s*.415,'17262A')
        else:
            box(u-w*s/2,v-h*s/2,w*s,h*s,PAD,s*.07)
            if w>=1.5:dot(u,v,s*.415,'17262A')
    for x,y in data['holes']:
        u,v=xy(x,y);dot(u,v,s*1.85,'8BA99B',1,1.5);dot(u,v,s*1.6,'051D21')
    if detail:
        for k in range(8):
            u,v=xy(18.2,25.4+(k-3.5)*5.08)
            box(u-.77*s,v-.43*s,1.54*s,s*.86,'21272B',s*.07)
            for j in [-1,1]:box(u+j*.65*s-.14*s,v-.42*s,.28*s,.84*s,'D6D3BB',s*.04)
            if s>10:text('R'+str(k+1),u,v-.71*s,.72*s,'E4EDC9',2,'c')
        text("PCB ROUTE LAB    /    "+data['name'].upper(),*xy(9.1,4.6),s*1.03,'D9E8CC',2)
        text("8 CH   /   F.Cu     +     B.Cu",*xy(9.1,47.3),s*.9,'CCDDC2',2)
        for k,x in enumerate((4.45,71.55)):
            u,v=xy(x,11.35)
            text("J"+str(k+1),u,v,1.05*s,'E7EEC4',2,'c')
            box(u-1.32*s,v+1.36*s,2.64*s,25.41*s,'D8EACD',.3*s,.88,1.6)
    return xy
def track(xy,points,col=BRIGHT,w=12,p=1,a=1,glow=False):
    pp=[xy(*p0) for p0 in points]
    if glow:
        for b,ap in [(w*2.1,.09),(w*1.5,.17)]:line(pp,col,b,a*ap,p)
    line(pp,col,w,a,p)
    if p>0 and p<1:
        x,y=at(pp,p);dot(x,y,w*1.35,col,.3*a);dot(x,y,w*.67,WHITE,a)
def legend(x,y,label,col,light=False):
    dot(x,y-9,9,col)
    text(label,x+23,y,26,INK if light else WHITE,1)
def smallpcb(tag,x,y,w,h,**kwargs):
    rectclip(x,y,w,h,24)
    xy=pcb(tag,x+w/2,y+h/2,**kwargs)
    C.restore()
    box(x,y,w,h,'638E86',24,.6,2)
    return xy
def caption(idx):
    e=L[idx];s=e['caption'].rstrip('。')
    a=min(1,sat((now-e['start']+.085)*14),sat((e['start']+e['length']+.14-now)*11))
    if a>0:
        size=44
        width=min(1710,font(size,0).measureText(s)+96)
        box((1920-width)/2,942,width,87,'001115',17,.94*a)
        text(s,960,1003,size,'FCFFF9',align='c',a=a,wmax=1624)
    box(0,1072,W,8,'183937')
    box(0,1072,W*now/END,8,TURQ)
def qr():
    d=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,border=4,box_size=9)
    d.add_data(U);d.make(fit=True)
    return d.get_matrix()
QR=qr()
def qr_draw(x,y,step=9):
    size=len(QR)*step
    box(x,y,size,size,'FFFFFF',16)
    for j,row in enumerate(QR):
        for i,v in enumerate(row):
            if v:box(x+i*step,y+j*step,step,step,'001D20')

# Map storyboard cue numbers to narration times, including the additional matched control.
REAL_T=T[:]
T=T[:16]+T[19:]
def intro(cover=False):
    base()
    a=1 if cover else after(0,.6,.65)
    b=1 if cover else after(1,0,.58)
    c=1 if cover else after(2,-.3,.94)
    z=103 if cover else (153-46*a-11*b+4*smooth(now,6,4))
    u=48.96 if cover else lerp(50.18,48.92,a)
    v=25.83 if cover else lerp(23.36,25.83,a)
    x=1365 if cover else 1350
    y=556 if cover else 513
    rectclip(765,0,1155,1080)
    xy=pcb('base',x,y,z,u,v,hot=('SIG4','SIG5'),dim=True)
    for j,r in enumerate(D['hits']):
        xx,yy=xy(r['x'],r['y'])
        f=(1 if cover else after(0,.07,.58)) if j==0 else b
        if f>0:
            radius=z*(.72+.19*(1-f))
            ring(xx,yy,radius,RED,j*.34,a=f)
            offset=148 if j==0 else 210
            pos=xx+offset
            h=yy-115 if j==0 else yy-172
            line([(xx+radius*.7,yy-radius*.7),(xx+(104 if j==0 else 109),h),(pos+113,h)],RED,4,f)
            box(pos-51,h-63,136,54,BG,11,.91*f)
            text(r['net'],pos+15,h-21,38,WHITE,2,'c',f)
    C.restore()
    for i in range(265):
        box(764+i,0,1.04,1080,BG,0,1-ease(i/264))
    if cover:
        pill(111,124,'本地大模型实测',BRIGHT,INK,36)
        text('两处短路',103,375,157,WHITE)
        text('AI 能修吗？',98,578,154,AMBER)
        segment(115,678,740,678,'3C585B',2)
        text("61 份板文件",111,791,72,WHITE)
        text("Qwen4   /   KiCad   /   开源复现",116,896,39,GRAY,1)
    else:
        pill(92,78,'PCB ROUTE LAB',BRIGHT,INK,28)
        text("TEST_003   /   F.Cu",96,201,33,GRAY,2)
        text(("两处短路" if c>.3 else "第二条线") if b>.5 else "一条信号线",89,383,112,WHITE)
        text("AI 能修吗？" if c>.3 else ("也短路了" if b>.5 else "撞上了过孔"),88,534,113 if c>.3 else 103,AMBER if c>.3 else RED)
        for j,lab in enumerate(["SIG4   /   GND","SIG5   /   GND"]):
            f=a if j==0 else b
            if f>0:
                dot(113,670+73*j,11,RED,f)
                text(lab,150,684+73*j,42,WHITE,2,a=f)
        text("KiCad 10    /    测试板数据回放",94,865,29,GRAY,1)
def repair_scene():
    base();header("01","文件纠错","test_003   /   base.kicad_pcb")
    left,top,ww,hh=91,189,1212,694
    rectclip(left,top,ww,hh,26)
    z=60+3*smooth(now,T[3],8.3)
    xy=pcb('base',715,530,z,48.5,25.5,hot=('SIG4','SIG5'),omit=('SIG4','SIG5'),dim=True)
    for j,name in enumerate(['SIG4','SIG5']):
        r=D['hits'][j]
        delay=.14 if j==0 else 1.5
        p=after(4,delay,1.1);h=after(4,delay,.35)
        y=r['y'];x=r['x']
        old=D['base']['paths'][name]
        track(xy,old,AMBER,.24*z,1,1-.84*h)
        if h>0:
            new=D['repaired']['paths'][name]
            pp=[[38.3,y]]+[q for q in new if 38.3<q[0]<58]+[[58,y]]
            track(xy,pp,BRIGHT,.24*z,p,1,True)
        if h<1:ring(*xy(x,y),40,RED,.28*j,a=1-h)
        if p>.2:
            for q in D['changes']:
                if q['net']!=name:continue
                low=q['points'][2];u,v=xy(x,low[1])
                segment(u,v,u,v+(-61 if j==0 else 61),WHITE,2,p)
                text("1.750 mm" if j==0 else "0.725 mm",u,v+(-70 if j==0 else 93),28,WHITE,2,'c',p)
        xx,yy=xy(40.55,y)
        box(xx-17,yy-69,122,48,BG,9,.97)
        text(name,xx,yy-35,34,WHITE,2)
    C.restore()
    box(left,top,ww,hh,'46867D',26,.8,2)
    text("两段局部改线",1366,266,52,WHITE)
    for j,(name,label) in enumerate([('SIG4','向上绕行'),('SIG5','向下绕行')]):
        x=1369;y=375+j*144;p=after(4,.65+1.35*j,.55)
        text(name,x,y,39,GRAY,2)
        text(label if p>.4 else '短路',x,y+55,40,BRIGHT if p>.4 else RED)
        if p>.3:check(x+367,y+26,BRIGHT,1.38,p)
        else:cross(x+367,y+26,RED,1.2)
    segment(1368,622,1816,622,GRAY,2,.26)
    text("新增线长合计",1368,693,31,GRAY,1)
    text(f"+{sum(x['extra_mm']*after(4,.79+(1.47 if x['net']=='SIG5' else 0),.73) for x in D['changes']):.2f}",1356,809,108,AMBER,2)
    text("mm",1690,807,47,AMBER,2)
def checks_scene():
    base(True);header("01","重新铺铜，独立复检","KiCad CLI   /   10.0.9",True)
    q=after(7,1.3,1.65)
    text("两个故障点，四条报错",90,275,71,INK)
    panel(90,331,1055,529,True)
    for j,(s,b) in enumerate([('短路','shorting_items'),('铜线至孔壁间隙','hole_clearance'),('未连接','unconnected_items')]):
        y=490+138*j
        text(s,135,y,39,INK)
        text(b,136,y+38,24,MUTED,2)
        text([2,2,0][j],753,y+13,62,DARKRED if j<2 else INK,2,'c')
        arrow(825,y-8,905,y-8,MUTED,3,.7,13)
        row=after(7,.83+j*.5,.5)
        text('0' if row>.5 else '··',1016,y+13,62,GREEN if row>.5 else MUTED,2,'c')
        if j<2:segment(135,y+73,1100,y+73,'D1DFD8',2)
    text('检查项目',135,398,28,MUTED,1)
    text('原板',753,398,28,MUTED,1,'c')
    text('副本',1016,398,28,MUTED,1,'c')
    box(1186,332,646,528,INK,26)
    text('DRC   /   ERROR',1240,419,32,GRAY,2)
    text('4',1236,640,201,RED,2)
    arrow(1410,567,1530,567,GRAY,9,1,30)
    text('0' if q>.6 else '–',1611,640,201,BRIGHT if q>.6 else GRAY,2)
    text('错误数清零' if q>.6 else '等待复检' if now<T[7] else '正在复检',1243,724,41,WHITE)
    p=after(8,-.28,.65)
    if p>0:check(1260,795,BRIGHT,1.02,p);text('原件 SHA-256 未改变',1291,805,32,BRIGHT,1,a=p)
    else:text('板文件 + 工程规则',1243,805,32,GRAY,1)
def choice_scene():
    base();header("02","谁决定走哪条路？","SIG5   /   Qwen4-35B-A3B")
    p=after(10,-.38,.85);q=after(11,.2,1.38);r=after(11,2.0,.93)
    op=D["ops"]["SIG5"];w=103
    text("同一处过孔，四条候选路径",90,263,65)
    rectclip(90,314,1040,539,25)
    xy=pcb("base",600,601,w,47.475,28.44,omit=('SIG5',),dim=True)
    if p<.99:
        track(xy,D['base']['paths']['SIG5'],AMBER,20,1,1-p)
        ring(*xy(47.475,28.44),61,RED,a=1-p)
    for j,op0 in enumerate(op["candidates"]):
        f=after(10,-.25+.38*j,.78)
        y=28.44+op0['offset'];new=op0['points']
        points=[[42.6,28.44]]+new[1:-1]+[[52.5,28.44]]
        col=(BRIGHT if j==3 else AMBER) if j in (0,3) else RED
        alpha=1-r*.57 if j!=3 else 1
        track(xy,points,col,9,f,alpha,j==3 and r>.5)
        if f>.35:
            u,v=xy(47.475,y)
            xx,yy=(u+[-135,-126,-8,130][j],v+[-18,-25,-2,48][j])
            dot(xx,yy-9,21,BG,1.0)
            text('ABCD'[j],xx,yy+2,32,col,2,'c',.96)
    C.restore()
    panel(1174,313,657,541)
    for x,s in [(1214,'路径'),(1374,'模型分数'),(1593,'几何检查')]:
        text(s,x,382,30,GRAY,1)
    for j,k in enumerate(op["logits"]):
        y=474+j*94;f=after(10,-.25+.38*j,.65)
        if j==3:box(1197,y-52,612,74,'1F654F',9,.75*r)
        text('ABCD'[j],1256,y,43,WHITE,2,'c',.2+.8*f)
        text(f"{k:.2f}" if q>.32 else '—',1450,y,42,BRIGHT if j==3 else WHITE,2,'c')
        if r>.2:text(['可选','碰撞','碰撞','采用'][j],1654,y,33,[GRAY,RED,RED,BRIGHT][j],0,'c',r)
    text("碰撞判定含安全间隙    /    分数为原始 logits",116,905,27,GRAY,1)
def cohort():
    base(True);header("03","61 份板文件里，谁修好了什么？","FILE REPAIR   /   N = 61",True)
    groups=[('模型参与绕障',24,'157766'),('规则补线、改线宽',24,'2F719E'),('人工复核',4,'C44737'),('正常板保留',9,'697F84')]
    text('52 份故障文件',92,281,68,INK)
    text('另有 9 份正常对照',846,277,34,MUTED,1,'r')
    off=0
    for j,(s,n,col) in enumerate(groups):
        a=after([13,14,15,15][j],[0,0,0,1.6][j],.94)
        for k in range(n):
            m=k+off;x=98+(m%10)*76;y=344+(m//10)*75
            v=ease(a*1.6-k/n*.6)
            box(x,y,59,57,'D2DED7',9)
            if v>0:
                box(x,y,59,57,col,9,v)
                if j<2:check(x+29,y+28,WHITE,.84,v)
                elif j==2:text("!",x+29,y+43,40,WHITE,2,'c',v)
                else:segment(x+17,y+28,x+42,y+28,WHITE,4,v)
        off+=n
        y=378+j*106
        dot(1063,y-11,11,col,.32+.68*a)
        text(s,1096,y,35,INK,0,a=.55+.45*a)
        text(str(n) if a>.35 else "—",1730,y+6,55,col,2,'r')
    text("6 块外部样板注入 36 个故障，另有 16 份自建故障板",95,907,26,MUTED,1)
    text("故障文件修复数",1043,277,34,MUTED)
    segment(1043,744,1730,744,'B9D0C6',2)
    text("48 / 52",1042,862,96,GREEN,2,a=after(14,.6,.8))
    text("KiCad 复检通过",1729,855,31,MUTED,1,'r',after(14,.6,.8))
def control():
    base();header("03","用最短合法路径替换模型排序","SAME CANDIDATES   /   SAME DRC")
    u=REAL_T[16];v=REAL_T[17];w=REAL_T[18]
    text("谁能少绕一点路？",90,276,74)
    pill(1360,211,'修复数相同    48 / 52',BRIGHT,INK,35,469)
    p=smooth(now,v,1.35)
    for j,(name,length,col) in enumerate([('模型排序',44.24675,AMBER),('最短合法路径',29.06581,BRIGHT)]):
        y=433+j*176;a=out(now,u+.27,.98) if not j else p
        text(name,97,y+21,42)
        box(457,y-30,1034,65,'193B3F',11)
        box(457,y-30,1034*length/44.24675*a,65,col,11)
        text(f"{length*a:.2f}",1687,y+24,64,col,2,'r')
        text('mm',1724,y+22,39,col,2)
    segment(95,721,1826,721,'466569',2)
    text("24 份成功绕障板  /  只统计新增线长",94,795,35,GRAY,1)
    text("全部差异来自 16 块自建板",94,861,40,WHITE,a=smooth(now,w-.44,.64))
    text("−34.3%",1819,853,109,BRIGHT,2,'r',smooth(now,v+2.9,.96))

def lane_window(x,y,rows,target,t,grow=1):
    # Test window. A cyan dot is a B.Cu test contact, a ring is a plated via.
    for j,row in enumerate(rows):
        yy=y+61*j
        f=out(now,t+.068*j,.43)
        if j==target:
            box(x-13,yy-27,460,55,'387860',12,grow*.48)
        text("ABCD"[j],x+10,yy+12,36,BRIGHT if j==target and grow>.6 else WHITE,2,'c',f)
        for k,cell in enumerate(row):
            xx=x+81+58*k
            dot(xx,yy,4,GRAY,f*.52)
            if cell=='X':dot(xx,yy,16,PAD,f);dot(xx,yy,8,INK,f)
            if cell=='o':dot(xx,yy,13,'549798',f);dot(xx,yy,7,'488A87',f)
            if cell=='X' and grow>0:dot(xx,yy,21,RED,grow*.9,2.5)
    yy=y+target*61
    line([(x+48,yy),(x+414,yy)],BRIGHT,7,1,grow)
    if grow>.89:check(x+427,yy,BRIGHT,.78)
def benchmark():
    base()
    header("04","自建布线基准","TEST_003   /   8 CHANNELS")
    a=after(16,-.16,.7);b=after(17,-.45,1.35);c=after(18,-.28,1.22);d=after(19,-.2,1.2)
    zoom=lerp(12.2,13.2,after(16,-.2,3.3))
    xy=pcb("tuned",613,536,zoom,hot=('SIG4',),dim=c>.5,progress=out(now,T[16]-.4,2.2))
    for j in range(8):
        y=25.4+(j-3.5)*5.08
        x0,yy=xy(5,y)
        f=after(17,.2+.24*j,.45)
        text(str(j+1).zfill(2),85,yy+9,27,BRIGHT if j==3 else GRAY,2,'c',f)
        if f>0:segment(108,yy,x0-58,yy,BRIGHT,2,.54*f)
    if c>0:
        for j,xg in enumerate([28.8,46.8]):
            x0,y0=xy(xg,22.86)
            box(x0-64,y0-34,128,68,BRIGHT,8,.92*c,3)
            dot(x0,y0-59,19,BRIGHT,c)
            text(j+1,x0,y0-51,24,INK,2,'c',c)
        track(xy,D['tuned']['paths']['SIG4'],BRIGHT,.31*zoom,c,1,True)
    x=1213
    if now<T[18]-.1:
        text("微调有用吗？",x,339,76,WHITE,a=a)
        text("八路信号",x,502,66,BRIGHT,a=b)
        text("16",x-4,663,122,AMBER,2,a=b)
        text("个局部窗口",x+168,658,49,WHITE,a=b)
        text("每个窗口 4 个候选行",x,771,37,GRAY,1,a=b)
    else:
        text("SIG4",x,251,46,BRIGHT,2);text("第二关  /  选哪一行？",x+144,249,36,WHITE)
        lane_window(x+36,360,D['fields'][7],0,T[18]-.1,after(19,1.3,.98))
        dot(x+35,688,15,PAD);dot(x+35,688,8,INK)
        text("顶层过孔，绕开",x+76,701,35,WHITE,1)
        dot(x+35,762,13,'549798')
        text("背面焊盘，可以跨过",x+76,775,35,WHITE,1)
        text("该窗口只有 A 行可通行",x,863,32,BRIGHT,a=after(19,1.7,.73))
def training():
    base(True);header("04","微调的是哪一部分？","STRATA   /   Qwen4-35B-A3B",True)
    a=after(20,-.27,1.34);b=after(21,-.18,.78);c=after(22,-.26,.49)
    text("冻结 40 层主干",90,270,65,INK)
    text("384 块训练板   /   6,144 个窗口",94,337,34,MUTED,1)
    for k in range(40):
        x=98+(k%10)*63;y=400+(k//10)*46
        f=out(now,T[20]-.09+k*.043,.29)
        box(x,y,50,31,'CAE0D8',6)
        box(x,y,50,31,'3C695F',6,f)
        segment(x+13,y+16,x+35,y+16,'CBF3DF',2,f)
    arrow(400,604,400,653,GREEN,4,a,14)
    box(94,677,632,134,INK,20)
    text("末端混合层 + 输出头",125,731,34,BRIGHT)
    text("4,210,688",127,787,44,WHITE,2,a=b)
    text("可训练参数",409,783,31,WHITE,1,a=b)
    text("按板划分样本，另用 24 块板验证",95,879,29,MUTED,1)
    panel(800,202,1031,680,True)
    text("验证集损失",850,277,41,INK)
    text("NLL   /   log scale",1778,275,27,MUTED,2,'r')
    ox=961;oy=778;ww=796;hh=411
    yy=lambda v:oy-hh*(math.log10(v)-math.log10(.04))/(0-math.log10(.04))
    xx=lambda j:ox+j*ww/25
    for v,s in [(1,'1.00'),(.5,'0.50'),(.2,'0.20'),(.1,'0.10'),(.05,'0.05')]:
        segment(ox,yy(v),ox+ww,yy(v),'CBDCD6',1.6)
        text(s,ox-24,yy(v)+8,25,MUTED,2,'r')
    for k in [0,5,10,15,20,25]:
        text(k,xx(k),826,26,MUTED,2,'c')
    text("轮",1803,827,23,MUTED,1,'r')
    p=sat((now-T[20]-.55)/6.18)*25
    curve=D['curve']
    pts=[(xx(j),yy(v)) for j,v in enumerate(curve)]
    m=int(p)
    if m<25:pp=pts[:m+1]+[(xx(p),lerp(pts[m][1],pts[m+1][1],p-m))]
    else:pp=pts
    line(pp,GREEN,5)
    for x0,y0 in pp[:-1]:dot(x0,y0,5,GREEN)
    dot(*pp[-1],9,GREEN)
    if c>0:
        x,y=pts[13];segment(x,y-14,x,500,GREEN,2,c)
        dot(x,y,18,GREEN,.19*c);dot(x,y,9,GREEN,c)
        box(x-169,390,338,107,INK,14,c)
        text("第 13 轮",x,436,30,WHITE,0,'c',c)
        text("0.05125",x,481,36,BRIGHT,2,'c',c)
        text("第 25 轮早停",1768,343,28,GREEN,1,'r',c)
def matrix(x,y,items,t,step=48,light=True,wide=8):
    total=len(items);count=0;seen=0
    for k,v in enumerate(items):
        u=x+(k%wide)*step;w=y+(k//wide)*step
        a=out(now,t+1.5*k/total,.31)
        s=step-8
        box(u,w,s,s,'D9E4DE' if light else '234747',7)
        if a>0:
            box(u,w,s,s,GREEN if v else 'C65A42',7,a)
            if v:check(u+s*.5,w+s*.5,WHITE,s*.018,a)
            else:cross(u+s*.5,w+s*.5,WHITE,s*.020,a)
            if a>.3:seen+=1;count+=int(v)
    return count,seen
def score():
    base(True)
    header("04","同样的 64 块测试板，谁能一次通过？","KICAD DRC   /   TEST",True)
    p=after(23,-.21,1.12)
    names=['原图','左右镜像','上下镜像','旋转 180°']
    if now<T[24]-.17:
        for j,nm in enumerate(names):
            f=out(now,T[23]-.05+.43*j,.46)
            x=296+443*j;y=467+37*(1-f)
            if f>0:
                C.save();C.translate(x,y)
                C.scale(-1 if j in (1,3) else 1,-1 if j in (2,3) else 1)
                pcb("tuned",0,0,4.98,detail=False)
                C.restore()
                text(nm,x,664,37,INK,0,'c',f)
                if j<3:text("+",x+220,485,43,MUTED,2,'c',f)
        text("翻转还原后，合并四次打分",960,264,58,INK,0,'c')
        text("每块板只提交一次结果    /    不按 DRC 反馈重试",960,833,39,GREEN,1,'c',after(23,1.72,.77))
    else:
        for j,(arm,name,when) in enumerate([('base','原模型',T[24]-.17),('tuned','微调后',T[25]-.45)]):
            x=91+887*j
            panel(x,208,849,624,True)
            text(name,x+46,303,53,INK)
            count,seen=matrix(x+47,373,D["test"][arm],when,51)
            text(str(count) if seen else '—',x+613,557,134,GREEN if j else DARKRED,2,'c')
            text("/ 64",x+618,630,56,MUTED,2,'c')
            text("整板通过",x+617,712,36,INK,0,'c')
        legend(103,897,"整板通过",GREEN,True);legend(335,897,"存在报错",'C65A42',True)
        text("单视角对照    原模型 0 / 64    微调后 44 / 64",1826,898,28,MUTED,1,'r')
def limits():
    base()
    header("04","换个对手，再把题目变难","BASELINES   /   TEST + WIDE")
    p=after(26,-.1,.8);q=after(27,-.29,.65)
    text("整板通过数",95,276,65)
    text("常规窗口",971,266,40,WHITE,0,'c')
    text("加宽窗口",1534,266,40,WHITE if q>.3 else GRAY,0,'c')
    text("6 列",971,333,30,GRAY,1,'c')
    text("8 列",1534,333,30,GRAY,1,'c')
    for j,(name,normal,wide,col) in enumerate([('原模型','6 / 64','0 / 32',WHITE),('微调后','64 / 64','31 / 32',BRIGHT),('逐行扫描规则','64 / 64','32 / 32',AMBER)]):
        y=439+143*j
        if j==2:box(88,y-85,1747,124,'1B3938',14,p)
        text(name,131,y,47,col)
        text(normal,970,y+3,65,col,2,'c',p if j==2 else 1)
        text(wide if q>.3 else '—',1534,y+3,65,col if q>.3 else GRAY,2,'c')
        if j<2:segment(94,y+55,1820,y+55,'416061',2,.64)
    text("每个窗口只有一条合法通道，端点和转角规则已固定。",96,856,32,GRAY,1)
    text("微调失误   /   wide_015",1810,855,32,RED,0,'r',q)
def memory(override=False):
    base()
    header("05","项目经验和本次指令，谁优先？","INSTRUCTION_028    /    SIG5")
    x,y,w,h=91,190,1738,422
    rectclip(x,y,w,h,24)
    z=42.5
    xy=pcb('north',962,399,z,37.8,27.94,omit=('SIG5',),signal=True,detail=False)
    north=D['north']['paths']['SIG5'];south=D['south']['paths']['SIG5']
    p=after(31,-.01,1.69);q=after(32,2.34,1.48)
    northPath=[[19.05,27.94]]+north[1:-3]+[[56.2,27.94]]
    southPath=[[19.05,27.94]]+south[1:-3]+[[56.2,27.94]]
    track(xy,northPath,'8EDDC5',5,1,.39)
    track(xy,southPath,'B8CBC5',5,1,.32)
    track(xy,northPath,BRIGHT,10,p,1-.77*q,True)
    track(xy,southPath,AMBER,10,q,1,True)
    for k,xx in enumerate([28.8,46.8]):
        c,d=xy(xx,27.94)
        box(c-192,d-92,384,184,'89DFBE',14,.44,2)
        nm='AB'[k] if q<.44 else 'CD'[k]
        text("窗口 "+str(k+1),c,259,28,'C8EBDC',1,'c')
        if p>.3:
            text("选 "+nm+" 行",c,562,32,BRIGHT if q<.44 else AMBER,0,'c')
    if q>0:
        uu,vv=xy(35.3,26.44)
        arrow(uu,vv+8,uu,vv+80,WHITE,4,q,14)
        text("2 mm",uu-10,vv+131,28,WHITE,2,'c',q)
    C.restore()
    box(x,y,w,h,'467069',24,.9,2)
    text('SIG5    /    0.20 mm',133,253,27,GRAY,2)
    if now<T[29]-.23:
        text("两条路径都能避开过孔",93,754,72)
        text("此时需要理解用户的偏好",95,837,39,BRIGHT,1,a=after(28,.48,.94))
        pill(1439,737,"上或下？",AMBER,INK,43,380)
        return
    panel(90,648,879,246);panel(997,648,835,246)
    text('本次指令',128,708,30,GRAY,1)
    line0=D["req"][1 if override else 0]["text"].split("。")[0]
    start=T[32] if override else T[29]
    piece=line0[:max(1,int(len(line0)*sat((now-start+.18)/1.28)))]
    text(piece,128,789,43,WHITE,wmax=790)
    text("本次指令覆盖项目偏好" if override else "查找项目的默认偏好",130,852,31,AMBER if override else BRIGHT,1,a=out(now,start+1.12,.5))
    text("银杉光电采集模块",1039,710,32,WHITE)
    text("N-GRAM   2/3",1780,710,26,GRAY,2,'r')
    if now<T[30]+1.2:
        for k,s in enumerate(['银杉','光电','采集','采集模','模块']):
            f=out(now,T[30]-.27+.16*k,.45)
            if f>0:
                x0=1039+144*k
                box(x0,762,126,65,'22544E',9,f)
                text(s,x0+63,806,30,BRIGHT,0,'c',f)
    else:
        text("南边有噪声源，优先选最北侧",1038,785,39,BRIGHT if not override else GRAY,0,wmax=739)
        if override:segment(1039,769,1544,769,AMBER,3,.97*q)
        text("经验卡  R13    /    精确命中",1039,851,29,GRAY,1)
def intents():
    base(True);header("05","查表能帮模型听懂多少？","16 BOARDS   /   512 REQUESTS",True)
    if now<T[36]-.14:
        text("留出指令答对数",91,282,65,INK)
        text("同一个六分类模型",1828,278,32,MUTED,1,'r')
        for j,(nm,k) in enumerate(zip(('不查表','精确匹配','字符 N-gram'),D['intent'])):
            start=[T[34],T[34]+2.23,T[35]-.21][j]
            f=out(now,start,1.9)
            y=407+j*163
            text(nm,105,y+24,45,INK)
            box(470,y-28,941,70,'D0DFD9',10)
            box(470,y-28,941*k*f/512,70,['607F84','418995',GREEN][j],10)
            text(f"{round(k*f)} / 512",1756,y+27,58,GREEN if j==2 else INK,2,'r',max(.16,f))
        text("按板号留出，项目名和部分句式重复。",96,873,32,MUTED,1)
        text("+24.4 个百分点",1762,872,35,GREEN,0,'r',after(35,1.35,.65))
    else:
        text("整板满足要求，比单条答对更难",91,278,65,INK)
        for j,(s,val,note) in enumerate([("整板任务",48,'16 块板 × 3 组指令'),("提交且 DRC 通过",28,'另有 20 份未提交'),("满足全部要求",17,'同时满足走向与线宽')]):
            x=92+596*j;f=out(now,T[36]-.25+.72*j,.81)
            panel(x,350,550,462,True)
            text(s,x+40,434,39,INK)
            text(round(val*f),x+39,635,154,GREEN if j==2 else INK,2,a=max(.22,f))
            text(note,x+43,744,32,MUTED,1,a=max(.22,f))
        text("未提交的任务计入分母",93,898,31,MUTED,1)
def outro():
    base()
    p=after(38,-.45,.69)
    if now<T[38]-.31:
        header("06","最后，还差哪一步？","KICAD   /   REVIEW")
        pcb("repaired",612,533,13.25)
        text("通过 DRC",1223,353,80,BRIGHT)
        text("打样前仍需复核",1223,468,66,WHITE)
        for j,s in enumerate(['原理图和电气功能','回流路径与信号完整性','板厂工艺限制']):
            f=after(37,.3+.61*j,.5)
            dot(1240,585+91*j,8,AMBER,f);text(s,1274,598+91*j,37,WHITE,1,a=f)
    else:
        box(88,100,360,62,BRIGHT,11)
        text("PCB ROUTE LAB",265,143,36,INK,2,'c')
        text('把这块板带回去',88,352,110,WHITE)
        text('亲手修一次',86,492,115,AMBER)
        text('代码   /   微调权重   /   自建基准',94,619,42,GRAY,1)
        segment(95,709,1826,709,'3A595E',2)
        text("github.com/retrt11/pcb-route-lab",92,829,61,BRIGHT,2)
        sz=12*len(QR);x0=1563-sz/2
        qr_draw(x0,166,12)
        text('扫码查看 GitHub 仓库',1563,166+sz+47,31,GRAY,0,'c')
        text('Kokoro 合成旁白    /    数据回放',1827,898,24,GRAY,1,'r')
        if p<1:box(0,0,W,H,BG,0,1-p)

import subprocess, bisect, argparse, imageio_ffmpeg
FPS=30
FRAMES=int(math.ceil(END*FPS))
SCENES=dict(hook=intro,repair=repair_scene,check=checks_scene,choices=choice_scene,cohort=cohort,control=control,
            bench=benchmark,fit=training,score=score,limit=limits,memory=memory,override=lambda:memory(True),intent=intents,outro=outro)
CUTS=[L[k]['start']-.05 for k in range(1,len(L)) if L[k]['scene']!=L[k-1]['scene'] and L[k]['scene'] not in ("override",)]
def render(t,scale=1.,cover=False):
    global C, now
    now=t
    idx=max(0,bisect.bisect_right(REAL_T,t+.05)-1)
    idx=min(idx,len(L)-1)
    frame=np.empty((round(H*scale),round(W*scale),4),dtype=np.uint8)
    surf=sk.Surface(frame,colorType=sk.ColorType.kBGRA_8888_ColorType)
    C=surf.getCanvas()
    C.scale(scale,scale)
    if cover:intro(True)
    else:
        C.save()
        SCENES[L[idx]['scene']]()
        C.restore()
        caption(idx)
        # End-of-chapter wipe in the corner, leaving the narration readable.
        last=min(CUTS,key=lambda t0:abs(t0-now))
        if abs(now-last)<.215:
            v=ease((now-last+.215)/.43);x=lerp(-394,2080,v)
            box(x,1067,365,13,AMBER)
    surf.flushAndSubmit()
    return frame
def image(frame):
    return Image.fromarray(frame[:,:,[2,1,0]])
def preview(times=None):
    if not times:times=[1.7,7.3,13.39,17.3,29.3,39.7,55.1,66.7,75.4,82.7,92.3,96.6,102.95,111.1,114.25,119.3,124.82,132.7,142.5,146.39,150.8,158]
    frame=render(7.8,cover=True)
    image(frame).save('cover.png')
    image(frame).resize((960,540),Image.Resampling.LANCZOS).save('cover_small.png')
    sheet=Image.new("RGB",(3*512,288*math.ceil(len(times)/3)),'#182B2C')
    for j,t in enumerate(times):
        panel=image(render(float(t),.5))
        panel.save(f"proof-{j:02}.png")
        sheet.paste(panel.resize((512,288),Image.Resampling.LANCZOS),((j%3)*512,(j//3)*288))
    sheet.save("contact.png")
def encode(file,quality=17,preset="fast",count=0):
    exe=imageio_ffmpeg.get_ffmpeg_exe()
    cmd=[exe,'-y','-hide_banner','-loglevel','warning','-f','rawvideo','-vcodec','rawvideo','-pixel_format','bgra','-video_size','1920x1080',
         '-framerate',str(FPS),'-i','-','-i','master.wav','-map','0:v:0','-map','1:a:0','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
         '-c:v','libx264','-crf',str(quality),'-preset',preset,'-threads','8','-profile:v','high','-level:v','4.1','-g','60',
         '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart','-c:a','aac','-b:a','160k','-ar','48000','-ac','2','-shortest',
         '-metadata','title=两处短路，AI 能修吗？｜PCB Route Lab','-metadata','comment='+U,file]
    pro=subprocess.Popen(cmd,stdin=subprocess.PIPE,bufsize=8*1024*1024)
    t=time.perf_counter();n=count or FRAMES
    try:
        for j in range(n):
            frame=render(j/FPS)
            pro.stdin.write(memoryview(frame))
            if j%150==149:print(f'{j+1:04}/{n}  {(j+1)/(time.perf_counter()-t):.1f} fps  {time.perf_counter()-t:.2f} s',flush=True)
    finally:
        pro.stdin.close()
        rc=pro.wait()
    if rc:raise RuntimeError(f'ffmpeg exited with {rc}')
    print('Encoded',file,round(Path(file).stat().st_size/1024**2,2),'MiB in',round(time.perf_counter()-t,2),'s',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--preview',action='store_true')
    p.add_argument('--cover',action='store_true')
    p.add_argument('--times',nargs='*',type=float)
    p.add_argument('--frames',type=int,default=0)
    p.add_argument('--quality',type=int,default=17)
    p.add_argument('--preset',default='fast')
    p.add_argument('--out',default='pcb-route-lab.mp4')
    a=p.parse_args()
    if a.preview:preview(a.times)
    elif a.cover:image(render(7.8,cover=True)).save('cover.png')
    else:encode(a.out,a.quality,a.preset,a.frames)
