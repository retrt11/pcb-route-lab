"""Geometry shared by the KiCad exporter, analytic checker and result plot. Units are mm."""
from dataclasses import dataclass,field
from math import hypot
from shapely.geometry import LineString,Point,box
from shapely.ops import unary_union
import itertools
W,H=76.0,50.8
PITCH=5.08
GATES=(28.8,46.8)
JX=(4.45,W-4.45)
RX=(17.35,19.05)
MOUNTS=[(x,y) for x in JX for y in (4.45,H-4.45)]
TW=.24
VIA=.70
CLEAR=.2
STEP=1.35
LINE_Y=lambda i:round(H/2+(i-3.5)*PITCH,5)
PIN_Y=lambda i:round(H/2+(i-3.5)*2.54,5)
TAB=lambda r:r-1.5
@dataclass
class Layout:
    name:str
    paths:dict=field(default_factory=dict)
    vias:list=field(default_factory=list)
    bottom:list=field(default_factory=list)
    holes:list=field(default_factory=lambda:list(MOUNTS))
    pads:list=field(default_factory=list)
    commands:list=field(default_factory=list)
    widths:dict=field(default_factory=dict)
    def width(self,name):return self.widths.get(name,TW)
    @property
    def length(self):return sum(LineString(p).length for p in self.paths.values())
    def front_nets(self):
        shapes={}
        for name,pts in self.paths.items():
            shapes.setdefault(name,[]).append(LineString(pts).buffer(self.width(name)/2,quad_segs=24))
        for n,x,y,w,h,shape in self.pads:
            shapes.setdefault(n,[]).append(Point(x,y).buffer(w/2,quad_segs=24) if shape=="circle" else box(x-w/2,y-h/2,x+w/2,y+h/2))
        for x,y in self.vias:
            shapes["GND"].append(Point(x,y).buffer(VIA/2,quad_segs=24))
        return {n:unary_union(gs) for n,gs in shapes.items()}
    def checks(self):
        # Independent geometry audit. Check line to via center, copper intersections,
        # foreign-net clearance, front pad reachability and board/cutout margins.
        collisions=[]
        for n,path in self.paths.items():
            line=LineString(path)
            for j,(x,y) in enumerate(self.vias):
                d=line.distance(Point(x,y))-(self.width(n)+VIA)*.5
                if d<CLEAR-1e-6:collisions.append(dict(net=n,via=j,x=x,y=y,gap=round(d,6)))
            for a,b in zip(path,path[1:]):
                dx,dy=abs(a[0]-b[0]),abs(a[1]-b[1])
                assert dx>0 and (dy<1e-6 or abs(dx-dy)<1e-6),(n,a,b)
        assert all(c["net"].startswith("SIG") for c in collisions)
        netgeo=self.front_nets()
        other=[]
        for a,b in itertools.combinations(netgeo,2):
            if "GND" in (a,b) and (a.startswith("SIG") or b.startswith("SIG")):continue
            if netgeo[a].distance(netgeo[b])<CLEAR-1e-6:other.append([a,b])
        board=box(.5,.5,W-.5,H-.5)
        for x,y in self.holes:
            board=board.difference(Point(x,y).buffer(1.7))
        for n,g in netgeo.items():
            if not g.within(board):other.append([n,"edge"])
            if n!="GND" and g.geom_type!="Polygon":other.append([n,"open"])
        return dict(collisions=collisions,other=other,valid=not collisions and not other,
            touched_nets=sorted(set(c["net"] for c in collisions)),length_mm=round(self.length,3))
def short(points):
    result=[]
    for x,y in points:
        p=(round(float(x),5),round(float(y),5))
        if result and result[-1]==p:continue
        if len(result)>1:
            (a,b),(c,d)=result[-2:]
            if abs((c-a)*(p[1]-d)-(d-b)*(p[0]-c))<1e-6:result.pop()
        result.append(p)
    return result
def layout(board,commands,channel_widths=None):
    """One pass, with no reference solution, checks, search, clipping or retries.
    Commands select transverse positions; fanout and 45 degree interpolation are fixed."""
    assert len(commands)==16 and all(0<=i<=3 and int(i)==i for i in commands)
    out=Layout(board["id"],commands=list(map(int,commands)))
    if channel_widths is not None:
        assert len(channel_widths)==8 and all(.20<=x<=.36 for x in channel_widths)
        out.widths={f"{k}{i+1}":float(w) for k in ("IN","SIG") for i,w in enumerate(channel_widths)}
    for i in range(-1,9):
        yp=PIN_Y(i)
        net="GND" if i in (-1,8) else f"IN{i+1}"
        sig="GND" if i in (-1,8) else f"SIG{i+1}"
        for x,t in zip(JX,(net,sig)):
            out.pads.append((t,x,yp,1.6,1.6,"rect" if i==-1 else "circle"))
        if i<0 or i==8:continue
        y=LINE_Y(i)
        for x,t in zip(RX,(net,sig)):out.pads.append((t,x,y,.96,.98,"rect"))
        f=6.2
        vf=f+abs(y-yp)
        out.paths[net]=short([(JX[0],yp),(f,yp),(vf,y),(RX[0],y)])
        p,q=commands[2*i:2*i+2]
        a,b=y+TAB(int(p)),y+TAB(int(q))
        centre=(GATES[0]+GATES[1])/2
        out.paths[sig]=short([(RX[1],y),(21.4,y),(21.4+abs(a-y),a),(centre-abs(a-b)/2,a),
            (centre+abs(a-b)/2,b),(55.6-abs(b-y),b),(55.6,y),(W-vf,y),(W-f,yp),(JX[1],yp)])
        for j,cx in enumerate(GATES):
            rows=board['fields'][2*i+j]
            for r,row in enumerate(rows):
                for c,s in enumerate(row):
                    xy=(round(cx+(c-(len(row)-1)/2)*STEP,5),round(y+TAB(r),5))
                    if s=="X":out.vias.append(xy)
                    elif s=="o":out.bottom.append(xy)
                    else:assert s=="."
    return out
if __name__=="__main__":
    from bench import boards,code
    for split in ("train","valid","wide"):
        b=boards(split)[0]
        a=[code(row)[0] for row in b['fields']]
        l=layout(b,a)
        print(b["id"],len(l.vias),len(l.bottom),len(l.pads),l.checks())
        a[3]=(a[3]+1)%4
        l=layout(b,a)
        print("negative control",l.checks())
