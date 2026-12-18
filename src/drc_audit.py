"""Every generated board is independently checked by KiCad and by direct segment geometry."""
from pathlib import Path
import csv,json,concurrent.futures as futures,math,statistics,sys,time,os
from board import layout,LINE_Y,GATES
from kicad import write_board,check_drc
from bench import boards,code,LETTERS,WORK
import numpy as np
RES=WORK/"results"
def worker(job):
    board,model,commands,folder,save=job
    if isinstance(commands,str):commands=[LETTERS.index(c) for c in commands]
    obj=layout(board,commands)
    direct=obj.checks()
    p=write_board(obj,folder/board["id"]/(model+".kicad_pcb"))
    drc=check_drc(p,save=save)
    raw=json.loads(p.with_suffix('.drc.json').read_text(encoding="utf-8-sig"))
    points=set()
    for issue in raw['violations']:
        if issue['type']!="shorting_items":continue
        for item in issue['items']:
            if item['description'].startswith('Via [GND]'):
                points.add((round(item['pos']['x'],4),round(item['pos']['y'],4)))
    geom={(round(c["x"],4),round(c["y"],4)) for c in direct["collisions"]}
    hit_fields=sum(rows[j].count('X')>0 for rows,j in zip(board["fields"],commands))
    assert not direct["other"],(board["id"],direct["other"])
    assert hit_fields>=len(direct["touched_nets"])
    return dict(id=board["id"],version=model,commands="".join(LETTERS[j] for j in commands),
        vias=len(obj.vias),rear_pads=len(obj.bottom),via_hits=len(geom),blocked_fields=hit_fields,affected_channels=len(direct["touched_nets"]),
        total_track_mm=direct["length_mm"],analytic_pass=direct["valid"],kicad_pass=drc['errors']==0 and drc['unconnected']==0,
        errors=drc['errors'],warnings=drc['warnings'],unconnected=drc["unconnected"],shorts=drc["error_types"].get("shorting_items",0),
        independent_match=(points==geom),points=sorted(points),collisions=direct["collisions"],drc=drc,board=str(p.relative_to(WORK)).replace("\\","/"))
def process(jobs,threads=3):
    start=time.monotonic()
    with futures.ThreadPoolExecutor(max_workers=threads) as pool:
        items=[]
        for i,rec in enumerate(pool.map(worker,jobs)):
            if (i+1)%16==0:print(time.strftime("%F %T"),i+1,"/",len(jobs),"boards",round(time.monotonic()-start,1),"s",flush=True)
            items.append(rec)
    return items
def controls():
    jobs=[]
    for b in boards("valid"):
        commands=[code(field)[0] for field in b["fields"]]
        jobs.append((b,'known_good',commands,RES/'controls'/'validation',False))
        neg=commands.copy()
        for k in (1,4,10):neg[k]=(neg[k]+1)%4
        jobs.append((b,'known_bad',neg,RES/'controls'/'validation',False))
    rec=process(jobs)
    (RES/"controls"/'validation_audit.json').write_text(json.dumps(rec,indent=2),encoding="utf8")
    print("correct DRC classification",sum(k["kicad_pass"]==(k['version']=='known_good') for k in rec),len(rec))
    print("all short positions match",sum(k["independent_match"] for k in rec),"/",len(rec))
    print("unexpected warnings",sum(k["warnings"] for k in rec))
    for k in rec:
        if k['warnings'] or k['kicad_pass']!=k['analytic_pass'] or not k['independent_match']:print(k["id"],k["version"],k["drc"],k["independent_match"])
    assert all(k["kicad_pass"]==k["analytic_pass"]==(k['version']=='known_good') for k in rec)
def audit(split):
    chosen=json.loads((RES/"selection.json").read_text())['record']['selected']
    inputs=boards(split)
    cmds=json.loads((RES/f"{split}_{chosen}_commands.json").read_text())
    assert len(cmds)==len(inputs) and all(b['id']==c['id'] for b,c in zip(inputs,cmds))
    jobs=[(b,m,c[m],RES/"boards",True) for b,c in zip(inputs,cmds) for m in ("base","tuned")]
    records=process(jobs)
    (RES/f"{split}_drc.json").write_text(json.dumps(records,indent=2),encoding="utf8")
    keys=[key for key in records[0] if key not in ('points','collisions','drc')]
    with open(RES/f"{split}_drc.csv","w",newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(records)
    stats=json.loads((RES/f"{split}_metrics.json").read_text())[chosen]
    summary={}
    for m in ("base","tuned"):
        samples=[k for k in records if k['version']==m]
        known=stats[m]
        assert len(samples)==known["board_total"]
        assert sum(k['analytic_pass'] for k in samples)==known["board_ok"]
        assert sum(8-k['affected_channels'] for k in samples)==known['channel_ok']
        assert sum(16-k['blocked_fields'] for k in samples)==known['right']
        summary[m]=dict(boards=len(samples),pass_count=sum(k['kicad_pass'] for k in samples),errors=sum(k["errors"] for k in samples),
                        warnings=sum(k["warnings"] for k in samples),shorts=sum(k["shorts"] for k in samples),
                        unconnected=sum(k["unconnected"] for k in samples),median_errors=statistics.median(k['errors'] for k in samples),
                        median_hits=statistics.median(k["via_hits"] for k in samples),matched=sum(k["independent_match"] for k in samples))
        for k in samples:
            if k['warnings'] or not k['independent_match'] or k["analytic_pass"]!=k["kicad_pass"]:
                print("check",k["id"],m,k["drc"],k["independent_match"])
    ok=[(a,b) for a,b in zip(records[::2],records[1::2]) if b["kicad_pass"] and b['analytic_pass']]
    if ok:
        a,b=min(ok,key=lambda item:abs(item[0]["errors"]-summary["base"]["median_errors"]))
        summary["representative"]=a["id"]
    summary["selection"]=chosen
    summary["all_agree"]=all(k["kicad_pass"]==k["analytic_pass"] and k["independent_match"] for k in records)
    summary["quality_gate"]=bool(stats['tuned']['channel']>=.9 and summary["tuned"]["pass_count"]/len(inputs)>=.75 and
       (summary['tuned']['pass_count']-summary['base']['pass_count'])/len(inputs)>=.1 and ok and summary["all_agree"])
    (RES/f"{split}_drc_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf8")
    print(split,summary,flush=True)
    return summary
if __name__=="__main__":
    for s in sys.argv[1:]:
        if s=='controls':controls()
        else:audit(s)
