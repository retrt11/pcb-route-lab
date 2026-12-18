"""Prepare independent file-only repair tasks. The reference design and target defect are not inputs to repair."""
from repair_plan import *
from kicad import check_drc,ROOT,WORK
import concurrent.futures as cf
from datetime import datetime
BASE=ROOT/"demo-scan"
OUT=WORK/"data"/"repair"
DEMO=["ecc83-pp","ecc83-pp_v2","kit-dev-coldfire-xilinx_5213","pic_programmer","sonde xilinx","StickHub"]
def make_inputs():
    OUT.mkdir(exist_ok=True,parents=True)
    data=[]
    def add(src,cid,task,v=None,txt=None):
        p=clone(src,OUT/cid/src.name)
        if txt:p.write_bytes(txt.encode('utf8'))
        data.append(dict(case=cid,kind=task,source=src.name,source_hash=sha(src),file=str(p.relative_to(WORK)).replace("\\","/"),input_hash=sha(p),target_uid=v.uid if v else None))
    for bi,j in enumerate(DEMO):
        src=BASE/j/(j+".kicad_pcb")
        b=PCB(src)
        assert not any(i["severity"]=="error" for i in items(getdrc(src)))
        code=f"ext{bi+1:02}"
        add(src,code+"_clean","clean")
        good=sorted((t for t in b.tracks.values() if t.net and not t.locked and t.length>=3.5 and t.layer in ("F.Cu","B.Cu")),key=lambda t:(-t.length,t.uid))
        # The two longest straight traces in each demo. Never select based on a repair.
        for j,t in enumerate(good[:2]):
            d=np.array(t.start);v=np.subtract(t.end,d)
            pt1,pt2=clean_points([d+v*(.5-min(1.75/t.length,.22)),d+v*(.5+min(1.75/t.length,.22))])
            split=t.replace([t.start,pt1])+"\n\t"+t.replace([pt2,t.end],new=True,seed="inject")
            add(src,f"{code}_gap{j+1}","gap",t,b.edit({t.span:split}))
            if rulefile(src)[1]>.06:
                add(src,f"{code}_width{j+1}","width",t,b.edit({t.span:t.replace([t.start,t.end],width=.05)}))
            # A new unplated drill on the track, placed without consulting the repairer's output.
            center=write_xy(d+v*.5)
            def id_for(s):return str(uuid.uuid5(uuid.NAMESPACE_URL,t.uid+"."+s))
            drill=f'''(footprint "RepairTest:Tooling" (layer "F.Cu") (uuid "{id_for('fp')}") (at {center})
              (property "Reference" "MX{782+j}" (at 0 0 0) (layer "F.SilkS") (hide yes) (effects (font (size 1 1) (thickness 0.16))))
              (attr exclude_from_bom exclude_from_pos_files)
              (pad "" np_thru_hole circle (at 0 0) (size 0.6 0.6) (drill 0.6) (layers "*.Cu" "*.Mask") (uuid "{id_for('pad')}")))'''
            add(src,f"{code}_drill{j+1}","drill",t,b.edit({},[drill]))
    # Additional synthetic boards are supplied as existing KiCad files only.
    recs=json.loads((WORK/"results/test_drc.json").read_text())
    for i,r in enumerate([r for r in recs if r["version"]=="base" and r["shorts"]>0][:16]):
        add(WORK/r["board"],f"own_{r['id']}","via")
    for r in [r for r in recs if r["version"]=="tuned"][:3]:
        add(WORK/r["board"],f"own_{r['id']}_clean","clean")
    protocol=dict(created=datetime.now().astimezone().isoformat(),
        selection="Six bundled KiCad demo layouts with zero baseline DRC errors. First two longest editable exterior-layer straight segments per layout. Holdout each gap, sub-minimum width where defined, and one new unplated drill at the midpoint. No search for repair success. Also the first 16 via-short boards and first three clean controls from the regular set.",
        accounting="Only DRC-confirmed defects count as faulty. Publish all cases including failures and pre-existing warnings. A repair has zero errors, no unconnected items, no new warning fingerprints, and an unchanged source. Model decides paths for detours. Collinear reconnection and minimum width are separate deterministic tools.",
        cases=data)
    (OUT/"protocol.json").write_text(json.dumps(protocol,indent=2,ensure_ascii=False),encoding="utf8")
    return data
def drc_case(x):
    p=WORK/x["file"]
    try:
        summary=check_drc(p)
        return dict(case=x['case'],**summary)
    except Exception as e:return dict(case=x["case"],failure=str(e)[:540])
if __name__=="__main__":
    if (OUT/"protocol.json").exists():cases=json.loads((OUT/"protocol.json").read_text(encoding="utf8"))["cases"]
    else:cases=make_inputs()
    with cf.ThreadPoolExecutor(3) as pool:records=list(pool.map(drc_case,cases))
    (OUT/"before.json").write_text(json.dumps(records,indent=2),encoding="utf8")
    for k in records:print(k["case"],k.get('error_types',k.get('failure')))
