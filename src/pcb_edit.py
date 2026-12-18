"""KiCad segment reader and surgical editor. No serialization of unknown PCB objects."""
from dataclasses import dataclass
from math import hypot,sin,cos,radians
from pathlib import Path
import re,json,uuid,hashlib,shutil
import shapely
from shapely.geometry import LineString,Point,box
from shapely.affinity import rotate
import numpy as np
TOKEN=re.compile(r'"(?:[^"\\]|\\.)*"|[()]|;[^\r\n]*')
HEAD=re.compile(r'\(\s*([^\s\(\)]+)')
ATOM=re.compile(r'"(?:[^"\\]|\\.)*"|[^\s()]+')
def children(s):
    depth=0
    for m in TOKEN.finditer(s):
        a=m[0]
        if a=='(':
            if depth==1:start=m.start()
            depth+=1
        elif a==')':
            depth-=1
            if depth==1:
                name=HEAD.match(s,start)
                if name:yield name[1],start,m.end()
            if depth<0:raise ValueError("Invalid board syntax")
    if depth:raise ValueError("Truncated S-expression")
def val(s):
    if s.startswith('"'):
        try:return json.loads(s)
        except ValueError:return s[1:-1]
    return s
def args(s):return [val(x) for x in ATOM.findall(s)[1:]]
def props(s,skip=()):
    return {k:args(s[a:b]) for k,a,b in children(s) if k not in skip}
def one(d,k,default=""):return (d.get(k) or [default])[0]
def xy(a):return tuple(float(i) for i in a[:2])
def ident(d):return one(d,'uuid',one(d,'tstamp'))
def mm(x):return f"{round(x,6):.6f}".rstrip("0").rstrip(".") if abs(x)>.0000004 else "0"
def write_xy(x):return " ".join(map(mm,x))
def islocked(s):return bool(re.search(r'\(locked\s*(?:yes|true|1)?\)|^\(\w+\s+locked\b',s))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def clone(p,dest):
    p=Path(p).resolve();dest=Path(dest).resolve()
    if p==dest:raise ValueError("Cannot write into the original board")
    dest.parent.mkdir(parents=True,exist_ok=True)
    for ext in ('.kicad_pcb','.kicad_pro','.kicad_dru'):
        q=p if ext=='.kicad_pcb' else p.with_suffix(ext)
        if q.exists():shutil.copyfile(q,dest.with_suffix(ext))
    return dest
def all_layers(layer,ls):
    return layer in ls or "*.Cu" in ls or "F&B.Cu" in ls and layer in ("F.Cu","B.Cu")
@dataclass
class Track:
    uid:str;start:tuple;end:tuple;width:float;layer:str;net:str;span:tuple;raw:str;locked:bool=False
    @property
    def length(self):return hypot(self.start[0]-self.end[0],self.start[1]-self.end[1])
    @property
    def centerline(self):return LineString([self.start,self.end])
    def replace(self,points,*,width=None,seed="pcb",new=False):
        """Retain first UUID. Generate deterministic distinct UUIDs on additional segments."""
        if self.locked:raise ValueError("Locked track")
        parts=[]
        for j,(a,b) in enumerate(zip(points,points[1:])):
            if np.linalg.norm(np.subtract(a,b))<.000002:continue
            part=self.raw
            for k,v in [('start',write_xy(a)),('end',write_xy(b)),('width',mm(width if width is not None else self.width))]:
                part,cnt=re.subn(r'\('+k+r'\s+[^()]+\)',f'({k} {v})',part)
                if cnt!=1:raise ValueError(f"Unsupported segment attribute {k}")
            if j or new:
                oid=str(uuid.uuid5(uuid.NAMESPACE_URL,f"pcb-local/{seed}/{self.uid}/{j}/{write_xy(a)}/{write_xy(b)}"))
                def change(m):return '('+m[1]+' "'+oid+'")'
                part,cnt=re.subn(r'\((uuid|tstamp)\s+[^()]+\)',change,part)
                if cnt!=1:raise ValueError("Segment must carry an identifier")
            parts.append(part)
        if not parts:raise ValueError("No replacement geometry")
        return "\n\t".join(parts)
@dataclass
class Obstacle:
    uid:str;net:str;layers:tuple;shape:object;kind:str
class PCB:
    def __init__(self,p):
        self.path=Path(p)
        self.text=self.path.read_bytes().decode('utf-8-sig')
        if not re.match(r'\s*\(kicad_pcb\b',self.text):raise ValueError("请使用 KiCad .kicad_pcb 文件")
        self.tracks={};self.obs=[];self.nets={};self.grouped=set();self.layers=set()
        chunks=[(k,a,b) for k,a,b in children(self.text) if k in ('net','group','segment','via','footprint','module','layers','arc','version')]
        for k,a,b in chunks:
            s=self.text[a:b]
            if k=="net":
                v=args(s)
                if len(v)>1:self.nets[v[0]]=v[1]
            elif k=='group':
                self.grouped.update(props(s).get("members",[]))
            elif k=='layers':
                self.layers.update(x for x in args(s) if x.endswith(".Cu"))
            elif k=='version':self.version=int(args(s)[0])
        for k,a,b in chunks:
            if k not in ("segment","via","footprint","module","arc"):continue
            s=self.text[a:b]
            if k in ('module','footprint'):
                self._pads(s)
                continue
            d=props(s);uid=ident(d);net=self.getnet(d)
            if k=="via":
                self.obs.append(Obstacle(uid,net,("*.Cu",),Point(xy(d['at'])).buffer(float(one(d,"size"))/2),"via"))
            elif k=='arc':
                pts=[xy(d[t]) for t in ('start','mid','end')]
                obj=LineString(pts).convex_hull.buffer(float(one(d,'width'))/2)
                self.obs.append(Obstacle(uid,net,(one(d,'layer'),),obj,'arc'))
            else:
                t=Track(uid,xy(d["start"]),xy(d["end"]),float(one(d,"width")),one(d,"layer"),net,(a,b),s,islocked(s) or uid in self.grouped)
                if uid and uid not in self.tracks:self.tracks[uid]=t
                self.obs.append(Obstacle(uid,net,(t.layer,),t.centerline.buffer(t.width*.5),'track'))
        self.objects={o.uid:o for o in self.obs if o.uid}
        self.tree=shapely.STRtree([o.shape for o in self.obs])
    def getnet(self,d):
        a=d.get('net') or ['']
        if len(a)>1:return a[-1]
        if getattr(self,'version',0)>=20260000:return a[0]
        return self.nets.get(a[0],a[0])
    def _pads(self,s):
        blocks=list(children(s))
        at=next((args(s[a:b]) for k,a,b in blocks if k=='at'),['0','0'])
        x,y=xy(at);rot=float(at[2]) if len(at)>2 and at[2]!="unlocked" else 0.
        u=cos(radians(rot));v=sin(radians(rot))
        for k,a,b in blocks:
            if k!="pad":continue
            raw=s[a:b];d=props(raw,('primitives','options','padstack','teardrops'))
            if 'at' not in d or 'size' not in d:continue
            x0,y0=xy(d['at']);cx=x+u*x0+v*y0;cy=y-v*x0+u*y0
            w,h=xy(d['size']);ang=float(d["at"][2]) if len(d["at"])>=3 else 0.
            obj=box(cx-w/2,cy-h/2,cx+w/2,cy+h/2)
            if re.search(r'\bcircle\s*\(',raw[:140]) and abs(w-h)<1e-6:obj=Point(cx,cy).buffer(w/2)
            elif ang:obj=rotate(obj,-ang,origin=(cx,cy))
            self.obs.append(Obstacle(ident(d),self.getnet(d),tuple(d.get("layers",[])),obj,'pad'))
    def edit(self,replacements,extra=()):
        # Preserve every byte outside modified segment expressions except BOM on old files.
        s=self.text
        for (a,b),data in sorted(replacements.items(),reverse=True):
            if not s[a:b].startswith('(segment'):raise ValueError("Only segment edits allowed")
            s=s[:a]+data+s[b:]
        if extra:
            i=s.rfind(')');s=s[:i]+'\n\t'+'\n\t'.join(extra)+'\n'+s[i:]
        return s
    def close(self,line,margin):
        return [self.obs[int(i)] for i in self.tree.query(line.buffer(margin),predicate="intersects")]
    def obstacles(self,t,path,clearance,omit=()):
        line=LineString(path);out=[]
        for o in self.close(line,clearance+t.width/2+.02):
            if o.uid==t.uid or o.uid in omit or o.net==t.net and t.net or not all_layers(t.layer,o.layers):continue
            if line.distance(o.shape)<clearance+t.width/2-.000001:out.append(o)
        return out
