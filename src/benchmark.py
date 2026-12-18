"""Stand-alone scorer (Python standard library only). Scores a complete submission without filtering any failure."""
from pathlib import Path
import argparse,json,hashlib,sys,collections
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data";R=ROOT/"results";P=ROOT/"benchmark"
def obj(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def dump(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding="utf-8")
def readlines(p):return [json.loads(s) for s in p.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
def lines(p,seq):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text("".join(json.dumps(x,ensure_ascii=False,separators=(',',':'))+"\n" for x in seq),encoding='utf-8')
def check(v,reason):
    if not v:raise ValueError(reason)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inputs():
    src=D/"boards.jsonl"
    check(digest(src)==obj(D/"protocol.json")['sha256'],"Geometry hash mismatch")
    b=readlines(src)
    check(len(b)==504,"Invalid board count")
    seen=set()
    for case in b:
        for rows in case["fields"]:
            key=min(tuple(r[::a] for r in rows[::c]) for a in (1,-1) for c in (1,-1))
            check(key not in seen,"Duplicated window");seen.add(key)
            check(sum('X' not in row for row in rows)==1,"Missing or non-unique solution")
    check(len(seen)==8064,"Bad split")
    manifest=obj(D/"instructions/manifest.json")
    for k,h in manifest["hash"].items():check(digest(D/"instructions"/k)==h,k)
    return b,obj(D/"instructions/requests.json")
def target(b):
    return ''.join(next(chr(65+i) for i,row in enumerate(window) if 'X' not in row) for window in b["fields"])
def submit(p):
    a=readlines(p)
    check(len({r['id'] for r in a})==len(a),"Repeated id")
    return {r['id']:r['answer'] for r in a}
def score_geom(boards,answers):
    bb=[x for x in boards if x["split"] in ('test','wide')]
    check({b['id'] for b in bb}==set(answers),"Please include exactly 96 held-out boards")
    table={}
    for split in ("test","wide"):
        a=[b for b in bb if b["split"]==split];h=[]
        for b in a:
            s=answers[b['id']]
            check(isinstance(s,str) and len(s)==16 and set(s)<=set('ABCD'),"Expected 16 characters from ABCD for "+b["id"])
            h.append([x==y for x,y in zip(s,target(b))])
        table[split]=dict(windows=sum(map(sum,h)),total_windows=len(a)*16,
            channels=sum(sum(all(z[i:i+2]) for i in range(0,16,2)) for z in h),total_channels=len(a)*8,
            boards=sum(all(z) for z in h),total_boards=len(a))
    return table
def score_intent(q,answers):
    check(set(answers)=={x['index'] for x in q},"Please include exactly 1,024 integer IDs")
    check(all(isinstance(a,str) and len(a)==1 and a in "ABCDE" for a in answers.values()),"Answers must use one character A..E")
    def part(qs):
        ok=[answers[a['index']]==a['target'] for a in qs]
        return dict(correct=sum(ok),total=len(ok),groups={g:sum(v for row,v in zip(qs,ok) if row['group']==g) for g in ('default','override','alternate','hold')})
    return dict(all=part(q),fresh=part(q[512:]))
def export(boards,qs):
    lines(P/"geometry_train.jsonl",[dict(id=a['id'],fields=a['fields'],answer=target(a),split=a['split']) for a in boards if a['split'] in ("train","valid")])
    lines(P/"geometry_eval.jsonl",[dict(id=a["id"],fields=a["fields"]) for a in boards if a["split"] in ("test","wide")])
    lines(P/"instruction_eval.jsonl",[dict(id=a['index'],board=a['board'],channel=a["channel"],net=a["net"],project=a['project'],text=a['text']) for a in qs])
    dump(P/"instruction_boards.json",obj(D/"instructions/geometry.json"))
    dump(P/"project_cards.json",obj(R/"instructions/typed_snapshot.json"))
    for mode in ("single","four"):
        for arm in ("base","tuned"):
            lines(P/f"geometry_{arm}_{mode}.jsonl",[dict(id=a['id'],answer=a[arm]) for split in ('test','wide') for a in obj(R/f"{split}_{mode}_commands.json")])
    for arm,labels in obj(R/"instructions/router_labels.json").items():
        lines(P/f"intent_{arm}.jsonl",[dict(id=j,answer=v[1]) for j,v in enumerate(labels)])
def audit():
    boards,q=inputs()
    if not (P/"geometry_tuned_four.jsonl").is_file():export(boards,q)
    result={}
    for mode in ("single","four"):
        for arm in ("base","tuned"):
            f=f"geometry_{arm}_{mode}"
            s=score_geom(boards,submit(P/(f+".jsonl")))
            for split,data in s.items():
                z=obj(R/f"{split}_metrics.json")[mode][arm]
                check((data["windows"],data["channels"],data["boards"])==(z["right"],z["channel_ok"],z["board_ok"]),"Geometry score mismatch")
                if mode=="four":
                    drc=[r for r in obj(R/f"{split}_drc.json") if r['version']==arm]
                    check(len(drc)==data["total_boards"] and all(r["independent_match"] for r in drc),"Mismatch in DRC")
                    for rec in drc:
                        doc=obj(ROOT/Path(rec["board"]).with_suffix(".drc.json"))
                        errors=sum(i["severity"]=="error" for i in doc['violations']+doc['unconnected_items'])
                        check(errors==rec["errors"],f"Unexpected DRC count for {rec['id']}")
                    check(sum(z['kicad_pass'] for z in drc)==data["boards"],"DRC tally mismatch")
            result[f]=s
    baseline={b["id"]:target(b) for b in boards if b["split"] in ("test","wide")}
    result["rule_only_row_scan"]=score_geom(boards,baseline)
    original=obj(R/"instructions/router_summary.json")
    for arm,labels in obj(R/"instructions/router_labels.json").items():
        s=score_intent(q,submit(P/f"intent_{arm}.jsonl"))
        for k in ('all','fresh'):check(s[k]["correct"]==original[k][arm]["intent"]["ok"],"Unexpected intent score")
        result[arm]=s
    a=obj(R/"repair_bench/summary.json")
    # Original third-party layouts are not redistributed. Verify aggregate accounting
    # against all anonymized case outcomes and the included self-authored PCB example.
    summary=collections.Counter(r["status"] for r in a["records"])
    check(len({r["case"] for r in a["records"]})==len(a["records"])==61,"Repair case count")
    check(summary=={"manual":4,"clean":9,"corrected":48},"Unexpected repair totals")
    for row in a["records"]:
        if row["status"]=="corrected":
            check(row["before"]>0 and row["after"]==0 and row["warnings"]>=row["result_warnings"],"Bad repair summary")
    rec=obj(R/"repair_bench/own_test_003/report.json")
    check(digest(ROOT/rec["source"])==rec["source_sha256"][rec["name"]],"Changed demo input")
    check(digest(ROOT/rec["corrected"])==rec["output_hash"],"Changed demo correction")
    result['repair']=dict(summary)
    dump(R/"benchmark_replay.json",result)
    for mode in ("single","four"):
        for split in ("test","wide"):
            print(mode,split,"整板通过",[(k,result[f"geometry_{k}_{mode}"][split]["boards"]) for k in ("base","tuned")])
    for k in ("typed_raw","typed_exact","typed_ngram"):print(k,"按板号留出指令答对",result[k]["fresh"]["correct"],"/ 512")
    print("纠错",dict(summary))
    print("已核对 8064 个几何窗口、192 份 KiCad 检查结果、9 套指令预测及 61 项纠错记录汇总，已核验示例文件哈希。")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",nargs="?",choices=["verify","export","geometry","intent"],default="verify")
    p.add_argument("file",type=Path,nargs="?")
    a=p.parse_args()
    if a.command=="verify":audit();return
    boards,q=inputs()
    if a.command=="export":export(boards,q);return
    if not a.file:p.error("Supply a predictions .jsonl file")
    score=score_geom(boards,submit(a.file)) if a.command=="geometry" else score_intent(q,submit(a.file))
    print(json.dumps(score,indent=2))
if __name__=="__main__":main()
