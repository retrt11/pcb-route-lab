"""A file-in, file-out test. Input files contain neither task name nor original solution."""
from repair import *
from make_repair_cases import OUT as DATA
from collections import Counter,defaultdict
RES=WORK/"results"/"repair_bench"
def cases():
    return json.loads((DATA/"protocol.json").read_text(encoding="utf8"))["cases"]
def prepare():
    allr=[]
    for case in cases():
        path=WORK/case["file"];out=RES/case["case"]
        assert sha(path)==case["input_hash"]
        rec=examine(path,out,reuse=True)
        print(case["case"],rec["status"],len(rec['edits']),rec["notes"][:2],flush=True)
        allr.append(rec)
    write_json(RES/"plans.json",allr)
    return allr
def process(r):
    try:
        record=apply(r)
    except Exception as e:
        import traceback;traceback.print_exc()
        record=dict(r,status="manual",input_unchanged=hashes(Path(r["source"]))==r['source_sha256'],exception=str(e))
        write_json(Path(r['output_dir'])/'report.json',record)
    print(Path(record['output_dir']).name,record['status'],flush=True)
    return record
def execute(section):
    allr=json.loads((RES/'plans.json').read_text(encoding="utf8"))
    records=[r for r in allr if any(o["kind"]=="detour" for o in r["edits"])==(section=="model")]
    if section=="model":
        prepare_scores(records,1)
        write_json(RES/"model_plans.json",records)
    with cf.ThreadPoolExecutor(3) as pool:checked=list(pool.map(process,records))
    write_json(RES/(section+"_report.json"),checked)
def summarize():
    total=[];by_kind={};nraw=raw=0;unique=set();model_edited=0
    for case in cases():
        c=case['case'];key=case['kind']
        rec=json.loads((RES/c/'report.json').read_text(encoding="utf8"))
        assert rec['input_unchanged'] and sha(WORK/case["file"])==case['input_hash']
        sub=by_kind.setdefault(key,dict(n=0,corrected=0,clean=0,manual=0,one_pass=0))
        sub['n']+=1;sub[rec['status']]+=1
        if rec['status']=='corrected':
            assert rec['after']['errors']==0 and rec['after']['unconnected']==0 and sha(rec['corrected'])==rec["output_hash"]
            sub['one_pass']+=len(rec['attempts'])==1
            if any(o["kind"]=="detour" for o in rec["edits"]):model_edited+=1
        for o in rec["edits"]:
            if o['kind']=="detour":
                nraw+=1;raw+=o['top_geometric_ok'];unique.add(tuple(c['raster'] for c in o["candidates"]))
        total.append(dict(case=c,kind=key,before=rec["before"]["errors"],status=rec["status"],
                          after=rec.get("after",{}).get("errors"),attempts=len(rec.get("attempts",[])),warnings=rec["before"]["warnings"],
                          result_warnings=rec.get("after",{}).get("warnings")))
    r=dict(by_kind=by_kind,cases=len(total),preserved=len(total),raw_rank_legal=raw,rank_total=nraw,distinct_rasters=len(unique),model_corrected=model_edited,records=total)
    write_json(RES/"summary.json",r)
    print({k:v for k,v in r.items() if k!='records'})
if __name__=="__main__":
    for k in sys.argv[1:]:
        if k=="prepare":prepare()
        elif k=="summary":summarize()
        else:execute(k)
