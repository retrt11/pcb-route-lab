"""Read actual KiCad track objects, map candidate paths to copper rasters, plan bounded edits."""
from pcb_edit import *
from collections import Counter,defaultdict
from math import sqrt
from shapely.ops import nearest_points
from itertools import product
def rulefile(p):
    cfg=p.with_suffix(".kicad_pro")
    if cfg.is_file():
        r=json.loads(cfg.read_text(encoding="utf-8-sig"))
        board=r.get("board",{}).get("design_settings",{}).get("rules",{})
        classes=r.get('net_settings',{}).get('classes',[])
        c=next((x for x in classes if x.get("name")=="Default"),{})
        return max(.10,float(board.get('min_clearance',.0)),float(c.get('clearance',.2))),float(board.get("min_track_width",.2))
    return .20,.20
def hashes(d):
    return {x.name:sha(x) for x in [d,d.with_suffix('.kicad_pro'),d.with_suffix('.kicad_dru')] if x.exists()}
def fprint(a):
    return (a['type'],a['severity'],tuple(sorted(o['uuid'] for o in a.get("items",[]))))
def items(obj):
    return obj['violations']+obj.get("unconnected_items",[])+obj.get('schematic_parity',[])
def getdrc(path):return json.loads(path.with_suffix(".drc.json").read_text(encoding="utf-8-sig"))
def counts(d):return Counter(fprint(a) for a in items(d))
def deviation(t,path):
    return max(t.centerline.distance(Point(p)) for p in path)
def clean_points(p):
    f=[]
    for a in p:
        a=tuple(round(float(x),6) for x in a)
        if not f or a!=f[-1]:f.append(a)
    return f
def candidate_grid(board,t,hit,clearance,max_offset=3.2):
    """A four-row collision raster of orthogonal local detours. Adjacent, opposite
    layer pads are not obstacles. No DRC call participates in ranking."""
    a=np.array(t.start);b=np.array(t.end)
    if tuple(a)>tuple(b):a,b=b,a
    length=t.length
    if length<.65:return []
    u=(b-a)/length;v=np.array([-u[1],u[0]])
    line=LineString([a,b]);margin=clearance+t.width/2
    cols=[]
    for uid in sorted(hit):
        o=board.objects.get(uid)
        if o is None:continue
        lo,ly,hi,hy=o.shape.bounds
        c=o.shape.intersection(line.buffer(margin+.06))
        if c.is_empty:c=nearest_points(line,o.shape)[1]
        pts=shapely.get_coordinates(c)
        if len(pts):
            proj=(pts-a)@u;cross=(pts-a)@v
            cols.append((proj.min(),proj.max(),cross.min(),cross.max()))
    if not cols:return []
    x=min(z[0] for z in cols);y=max(z[1] for z in cols)
    # Horizontal traces on a 1-mm pitch are common in the training task. Include that
    # pitch and closer, project-specific clearances. No window identifiers or labels.
    room=min(x,length-y)-margin*.48
    if room<.1:return []
    def point(s,d=0):return a+s*u+d*v
    near=board.close(line,max_offset+margin+.1)
    objs=[o for o in near if o.uid!=t.uid and (not t.net or o.net!=t.net)]
    same=[o for o in objs if all_layers(t.layer,o.layers)]
    rear=[o for o in objs if o.kind=='pad' and not all_layers(t.layer,o.layers)]
    def render(path):
        wire=LineString(path)
        grid=['.']*6
        def mark(o,tag):
            dist=wire.distance(o.shape)
            if dist>=(margin if tag=='X' else t.width*.5)-.000001:return
            pt=nearest_points(wire,o.shape)[0]
            c=min(5,max(0,int(6*wire.project(pt)/wire.length)))
            if grid[c]!='X':grid[c]=tag
        for o in rear:mark(o,'o')
        for o in same:mark(o,'X')
        return ''.join(grid)
    rows=[]
    for sign in (-1,1):
        needed=max(z[3] if sign>0 else -z[2] for z in cols)+margin+.055
        raw=[max(.24,needed),.50,.75,1.,1.25,1.50,1.75,2.,2.5,3.,3.2]
        ds=sorted(set(round(float(d),5) for d in raw if .2<=d<=min(room,max_offset)+1e-7))
        for d in ds:
            d*=sign
            pads=[margin*1.52+.05,margin*1.52+.38,1.,1.5,2.,2.7,3.4,4.2,5.25,6.,10.,length]
            options=[]
            for ext in sorted(set(pads)):
                l=max(abs(d),x-ext);r=min(length-abs(d),y+ext)
                if l>r or l>x or r<y:continue
                path=clean_points([a,point(l-abs(d)),point(l,d),point(r,d),point(r+abs(d)),b])
                if path[0]!=t.start:path=path[::-1]
                raster=render(path)
                options.append(dict(offset=d,points=path,raster=raster,extra_mm=round(LineString(path).length-length,5)))
                if 'X' not in raster:break
            if options:
                option=min(options,key=lambda c:c['raster'].count('X'))
                rows.append(option)
    if not rows:return []
    # Include different signs when physically available. Keep blocked lanes to expose
    # the model to obstacles, without any label about which candidate is correct.
    chosen=[]
    for sign in (-1,1):
        side=[o for o in rows if o['offset']*sign>0]
        if side:
            chosen.append(side[0])
            rest=side[1:]
            if rest:chosen.append(next((o for o in rest if 'X' not in o['raster']),rest[-1]))
    if not any('X' not in c['raster'] for c in chosen):return []
    for o in rows:
        if len(chosen)>=4:break
        if o not in chosen:chosen.append(o)
    while len(chosen)<4:chosen.append(dict(offset=None,raster="XXXXXX",points=[],extra_mm=None))
    return sorted(chosen,key=lambda r:r['offset'] if r['offset'] is not None else 999.)
def simple_gap(b,t,u,clearance,max_gap=12.):
    if not t.net or t.net!=u.net or t.layer!=u.layer or abs(t.width-u.width)>1.e-6:return
    d,a,z=min((hypot(x[0]-y[0],x[1]-y[1]),x,y) for x,y in product((t.start,t.end),(u.start,u.end)))
    if d<=.01 or d>max_gap:return
    vec=(np.array(z)-a)/d
    for track,pt,sign in ((t,a,1),(u,z,-1)):
        anchor=track.start if track.end==pt else track.end
        if np.dot(np.subtract(pt,anchor)/track.length,vec)*sign<.999999:return
    if b.obstacles(t,[a,z],clearance):return
    return [a,z]
def width_fix(board,t,msg,minimum):
    m=re.search(r'\bmin(?:imum)? width\s+([0-9.]+)\s*mm',msg)
    if not m:return
    required=max(minimum,float(m[1]))
    if t.width>=required:return
    nearby=[q.width for q in board.tracks.values() if not q.locked and q.net==t.net and q.layer==t.layer and
            q.uid!=t.uid and (q.start in (t.start,t.end) or q.end in (t.start,t.end)) and q.width>=required]
    return min(nearby) if nearby else required
def plan_from_board(board,drc,protect=(),max_offset=3.2,max_gap=12.):
    spans={};out=[];notes=[];gapids=set()
    clearance,w=rulefile(board.path)
    def eligible(t):return bool(t.net) and not t.locked and t.net not in protect and t.length>.001
    for issue in items(drc):
        if issue['severity']!="error":continue
        ids=[o["uuid"] for o in issue.get('items',[])]
        ts=[board.tracks[i] for i in ids if i in board.tracks and eligible(board.tracks[i])]
        tp=issue['type']
        if tp in ('shorting_items','clearance','hole_clearance','hole_to_hole','holes_co_located','track_crossing','tracks_crossing','copper_edge_clearance') and ts:
            main=max(ts,key=lambda t:t.length)
            spans.setdefault(main.uid,set()).update(x for x in ids if x!=main.uid)
        elif tp=="unconnected_items" and len(ts)==2 and not gapids.intersection(ids):
            p=simple_gap(board,*ts,clearance,max_gap)
            if p:
                out.append(dict(kind='bridge',track=ts[0].uid,points=p,net=ts[0].net,layer=ts[0].layer,width=ts[0].width))
                gapids.update(ids)
            else:notes.append('未找到同层、同宽、共线且间隙允许的断点')
        elif tp=='track_width' and len(ts)==1:
            t=ts[0];val=width_fix(board,t,issue['description'],w)
            if val is not None:out.append(dict(kind='width',track=t.uid,points=[t.start,t.end],net=t.net,layer=t.layer,old_width=t.width,width=val))
            else:notes.append('未获得明确的最小线宽约束')
        else:notes.append(f"{tp} 需人工处理，或涉及锁定、保护对象")
    for uid,hit in spans.items():
        t=board.tracks[uid]
        grid=candidate_grid(board,t,hit,clearance,max_offset)
        if grid:
            out.append(dict(kind='detour',track=uid,net=t.net,layer=t.layer,obstacles=sorted(hit),width=t.width,
                            candidates=grid,original=[t.start,t.end],clearance=clearance))
        else:notes.append(f"{t.net} 的局部空间或几何信息不足")
    return out,notes
