"""Write editable two-layer boards and run KiCad 10 CLI with a private config."""
from board import *
from paths import WORK, ROOT, KICAD_CLI
from pathlib import Path
from collections import Counter
import sys,os,json,subprocess
EXE=KICAD_CLI
NETS=["","GND"]+[f"IN{i+1}" for i in range(8)]+[f"SIG{i+1}" for i in range(8)]
def fmt(x):
    return f"{x:.5f}".rstrip('0').rstrip('.') if abs(x)>1e-8 else '0'
def xy(p):return " ".join(map(fmt,p))
def net(n):return f'(net {NETS.index(n)} "{n}")'
def fphead(name,ref,val,side,x,y,kind,refpos=None):
    flag=" hide" if refpos is None else ""
    rx,ry=refpos or (0,0)
    mirror=" (justify mirror)" if side=='B' else ""
    return f'''(footprint "{name}" (layer "{side}.Cu") (at {xy((x,y))})
    (attr {kind})
    (fp_text reference "{ref}" (at {xy((rx,ry))}) (layer "{side}.SilkS"){flag} (effects (font (size 0.82 0.82) (thickness 0.13)){mirror}))
    (fp_text value "{val}" (at 0 0) (layer "{side}.Fab") hide (effects (font (size 0.65 0.65) (thickness 0.10)){mirror}))
'''
def zone(side):
    return f'''(zone (net 1) (net_name "GND") (layer "{side}.Cu") (hatch edge 0.5)
    (connect_pads yes (clearance 0.25))
    (min_thickness 0.20) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.35))
    (polygon (pts (xy 0.55 0.55) (xy {W-.55} 0.55) (xy {W-.55} {H-.55}) (xy 0.55 {H-.55}))))'''
def write_board(l,path):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    items=['''(kicad_pcb (version 20221018) (generator pcb_strata_bench)
  (general (thickness 1.6)) (paper "A4")
  (layers
    (0 "F.Cu" signal) (31 "B.Cu" signal)
    (34 "B.Paste" user "B.Paste") (35 "F.Paste" user "F.Paste")
    (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user) (39 "F.Mask" user)
    (44 "Edge.Cuts" user) (46 "B.CrtYd" user "B.Courtyard") (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user) (49 "F.Fab" user))
  (setup (pad_to_mask_clearance 0))''']
    items.extend(net(n) for n in NETS)
    items.append(f'(gr_rect (start 0 0) (end {xy((W,H))}) (stroke (width 0.1) (type solid)) (fill none) (layer "Edge.Cuts"))')
    for i,(x,y) in enumerate(l.holes):
        items.append(fphead("M2.5_hole",f"H{i+1}","M2.5","F",x,y,"exclude_from_pos_files exclude_from_bom")+
                    '  (pad "" np_thru_hole circle (at 0 0) (size 2.7 2.7) (drill 2.7) (layers "*.Cu" "*.Mask")))')
    for j,x in enumerate(JX):
        s=fphead("Header_1x10_P2.54",f"J{j+1}","INPUT" if j==0 else "OUTPUT","F",x,PIN_Y(-1),"through_hole",(0,-2.0))
        pads=[v for v in l.pads if v[1]==x]
        for n,(name,_,y,w,h,shape) in enumerate(pads):
            s+=f'  (pad "{n+1}" thru_hole {shape} (at 0 {fmt(y-PIN_Y(-1))}) (size {fmt(w)} {fmt(h)}) (drill 0.94) (layers "*.Cu" "*.Mask") {net(name)})\n'
        s+='  (fp_rect (start -1.26 -1.26) (end 1.26 24.12) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))\n)'
        items.append(s)
    for i in range(8):
        xmid=sum(RX)*.5
        s=fphead("Resistor_0603",f"R{i+1}","33R","F",xmid,LINE_Y(i),"smd",(0,-1.35))
        for n,(name,x,y,w,h,shape) in enumerate(v for v in l.pads if v[1] in RX and v[2]==LINE_Y(i)):
            s+=f'  (pad "{n+1}" smd {shape} (at {fmt(x-xmid)} 0) (size {fmt(w)} {fmt(h)}) (layers "F.Cu" "F.Paste" "F.Mask") {net(name)})\n'
        s+='  (fp_rect (start -1.59 -0.76) (end 1.59 0.76) (stroke (width 0.10) (type solid)) (fill none) (layer "F.SilkS"))\n)'
        items.append(s)
    if l.bottom:
        s=fphead("Ground_Probe_Array","TP1","REAR_PROBES","B",W/2,H/2,"smd exclude_from_pos_files exclude_from_bom")
        for i,(x,y) in enumerate(l.bottom):
            s+=f'  (pad "{i+1}" smd circle (at {xy((x-W/2,y-H/2))}) (size 0.62 0.62) (layers "B.Cu" "B.Mask") (net 1 "GND"))\n'
        items.append(s+')')
    for x,y in l.vias:
        items.append(f'(via (at {xy((x,y))}) (size {fmt(VIA)}) (drill 0.32) (layers "F.Cu" "B.Cu") (free yes) (net 1))')
    for n,ps in l.paths.items():
        for a,b in zip(ps,ps[1:]):
            items.append(f'(segment (start {xy(a)}) (end {xy(b)}) (width {fmt(l.width(n))}) (layer "F.Cu") (net {NETS.index(n)}))')
    width_note="VAR W" if l.widths else "0.24 mm"
    for text,x,y,size in [("STRATA  /  8CH",W/2,2.55,1.0),("IN",4.45,40,.8),("OUT",W-4.45,40,.8),("F.Cu     "+width_note+"     /     33R     /     "+l.name,W/2,H-2.6,.82)]:
        items.append(f'(gr_text "{text}" (at {xy((x,y))}) (layer "F.SilkS") (effects (font (size {size} {size}) (thickness 0.13))))')
    items.extend([zone('F'),zone('B'),')'])
    p.write_text("\n  ".join(items)+"\n",encoding="utf8")
    # Explicit rules travel with the board. KiCad 10 also checks its default fabrication constraints.
    p.with_suffix(".kicad_dru").write_text('(version 1)\n(rule "Benchmark copper clearance" (constraint clearance (min 0.20mm)))\n(rule "Benchmark track width" (constraint track_width (min 0.20mm)))\n',encoding="utf8")
    project=dict(meta=dict(filename=p.with_suffix(".kicad_pro").name,version=1),
      board=dict(design_settings=dict(rules=dict(min_clearance=.20,min_track_width=.20,min_via_diameter=.50,min_via_annular_width=.12,min_through_hole_diameter=.25,min_copper_edge_clearance=.40,min_hole_clearance=.20,min_hole_to_hole=.25))),
      net_settings=dict(classes=[dict(name="Default",clearance=.20,track_width=.24,via_diameter=.7,via_drill=.32)],meta=dict(version=3)))
    p.with_suffix('.kicad_pro').write_text(json.dumps(project,indent=2),encoding='utf8')
    return p
def check_drc(path,save=False):
    p=Path(path).resolve()
    if not EXE.is_file():
        raise FileNotFoundError("KiCad 10 required. Set KICAD_CLI to the absolute kicad-cli path or add its directory to PATH.")
    report=p.with_suffix('.drc.json')
    env=dict(os.environ,KICAD_CONFIG_HOME=str(ROOT/"kicad-config"))
    command=[str(EXE),"pcb","drc","--format","json","--all-track-errors","--refill-zones","--output",str(report)]
    if save:command.append('--save-board')
    a=subprocess.run(command+[str(p)],capture_output=True,env=env,timeout=75)
    if a.returncode!=0:raise RuntimeError((a.returncode,a.stdout.decode("utf8","replace"),a.stderr.decode("utf8","replace")))
    obj=json.loads(report.read_text(encoding='utf-8-sig'))
    issues=obj["violations"]+obj.get("unconnected_items",[])+obj.get("schematic_parity",[])
    err=[i for i in issues if i.get("severity")=="error"]
    warn=[i for i in issues if i.get("severity")=="warning"]
    return dict(errors=len(err),warnings=len(warn),unconnected=len(obj.get('unconnected_items',[])),
        error_types=dict(Counter(i["type"] for i in err)),warning_types=dict(Counter(i["type"] for i in warn)),version=obj.get('kicad_version'))
if __name__=="__main__":
    from bench import boards,code
    b=boards("valid")[0];a=[code(row)[0] for row in b['fields']]
    for flag in ("positive","negative"):
        if flag=="negative":a[3]=(a[3]+1)%4
        l=layout(b,a)
        path=write_board(l,WORK/"results"/"controls"/f"{flag}.kicad_pcb")
        print(flag,l.checks(),check_drc(path))
