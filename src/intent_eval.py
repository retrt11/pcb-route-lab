"""Factorial benchmark, with raw intent accuracy separated from deterministic CAD execution."""
from instruction_data import *
from intent_train import OUT
from train import Tail,restore,states,torch
from export_pack import PACK,file_sha
from board import layout
from kicad import check_drc,write_board
import time,csv,concurrent.futures as cf
def dump(filename,data):
    (OUT/filename).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
def counts(hits):
    z=np.asarray(hits,dtype='bool')
    return dict(n=int(len(z)),ok=int(z.sum()),rate=float(z.mean()))
@torch.no_grad()
def predict(m,x):
    return torch.cat([m(m.normalize(v)) for v in x.split(256)]).cpu().numpy()
def compare_board(x,y):
    # Row data consist of four paired requests per channel, 8 channels on each of 32 boards.
    d=np.array(y,dtype=float)-np.array(x,dtype=float)
    blocks=d.reshape(-1,32).mean(1)
    idx=np.random.default_rng(SEED2).integers(0,len(blocks),size=(10000,len(blocks)))
    lo,hi=np.quantile(blocks[idx].mean(1),[.025,.975])
    return dict(delta=float(d.mean()),ci_95=[float(lo),float(hi)],gain=int((d>0).sum()),loss=int((d<0).sum()))
def physical_check(q,answer,board):
    if q["target"]=="E":return answer['status']=="hold"
    if answer["status"]!="route":return False
    if abs(answer["width_mm"]-q["width_mm"])>1.e-6 or answer["layer"]!="F.Cu":return False
    f=board["fields"][2*q["channel"]:2*q["channel"]+2]
    options=[[j for j,row in enumerate(grid) if 'X' not in row] for grid in f]
    routes=list(itertools.product(*options))
    u=tuple(answer['rows'])
    if u not in routes:return False
    if q["target"]=="A":return all(u[k]==min(options[k]) for k in range(2))
    if q["target"]=="B":return all(u[k]==max(options[k]) for k in range(2))
    if q["target"]=="C":return all('o' not in f[k][j] for k,j in enumerate(u))
    if q["target"]=="D":
        # Verify using the actual length of realized 45-degree track segments in millimetres.
        from shapely.geometry import LineString
        def length(ab):
            cs=[0]*16;j=q["channel"]
            cs[2*j:2*j+2]=ab
            return LineString(layout(board,cs).paths[f"SIG{j+1}"]).length
        return length(u)<=min(map(length,routes))+1.e-6
    raise ValueError(q['target'])
def board_job(args):
    group,b,records=args
    rec=dict(id=b['id'],group=group,submitted=all(k['answer']['status']=='route' for k in records),
            width_and_route_compliant=all(k['physical_ok'] for k in records),intents_correct=all(k['intent_ok'] for k in records))
    if not rec['submitted']:return rec
    widths=[r['answer']['width_mm'] for r in records]
    commands=[v for r in records for v in r["answer"]["rows"]]
    g=layout(b,commands,widths)
    path=write_board(g,OUT/"boards"/b["id"]/(group+".kicad_pcb"))
    drc=check_drc(path,save=True)
    rec.update(drc=drc,analytic=g.checks(),file=str(path.relative_to(WORK)).replace("\\","/"))
    # KiCad re-serializes the board to its current file format. Check the widths after saving.
    import re
    doc=path.read_text(encoding='utf8')
    segs=doc.split("(segment")[1:]
    actual={}
    for part in segs:
        net=re.search(r'\(net "([^"]+)"\)',part)
        w=re.search(r"\(width ([0-9.]+)\)",part)
        if not net or not w:continue
        actual.setdefault(net.group(1),set()).add(float(w.group(1)))
    rec["saved_widths_ok"]=len(actual)==16 and all(actual.get(n)=={v} for n,v in g.widths.items())
    return rec
def audit():
    torch.set_num_threads(5)
    lock=json.loads((OUT/"lock.json").read_text(encoding="utf8"))
    assert lock["dataset"]==file_sha(DATA/"manifest.json") and lock["checksum"]==file_sha(OUT/"PCB-instruction.safetensors")
    lib=Experience();assert lib.digest==read("manifest.json")["memory"]
    ix=read('test_index.json')
    X=states("intent_test")
    rowlog=predict(Tail(PACK),states("intent_fields")).reshape(-1,16,4)
    base=predict(Tail(tokens=TOKENS_INTENT),X)
    model=restore(Tail(tokens=TOKENS_INTENT),OUT/"PCB-instruction.safetensors")
    tuned=predict(model,X)
    np.savez(OUT/"scores.npz",base=base,tuned=tuned,route=rowlog)
    predictions={k:{key:np.asarray(list(POLICY))[logit[ids].argmax(1)].tolist() for key,ids in ix.items()} for k,logit in [("base",base),("tuned",tuned)]}
    dump('predictions.json',predictions)
    # Test truth is used only below this line, after final outputs have been persisted.
    requests=read("requests.json");geom=read("geometry.json")
    revisions=read('revision.json')
    revised_truth={r['id']:r['new_intent'] for r in revisions}
    changed_target=[revised_truth[q["pid"]] for q in requests if q['group']=='default']
    groups=['default','override','alternate','hold']
    report={};hits={};assembled={}
    for version in ("base","tuned"):
        for mode in ("raw","exact","ngram"):
            key=version+'_'+mode;ans=predictions[version][mode]
            recs=[]
            for q,action in zip(requests,ans):
                i=q['channel'];bi=q["board"];b=geom[bi]
                f=b['fields'][2*i:2*i+2];l=rowlog[bi,2*i:2*i+2]
                out=plan(f,action,l,q["text"])
                recs.append(dict(**q,pred=action,intent_ok=action==q["target"],answer=out,
                    physical_ok=physical_check(q,out,b),retrieval=lib.lookup(q['project'],mode)))
            hits[key]=[r['intent_ok'] for r in recs]
            assembled[key]=recs
            score=dict(intent=counts(hits[key]),physical=counts([r['physical_ok'] for r in recs]),
                by_group={g:counts([r['intent_ok'] for r in recs if r['group']==g]) for g in groups},
                explicit=counts([r['intent_ok'] for r in recs if r['group'] in ("override","alternate")]),
                changed_wording=counts([r['intent_ok'] for r in recs if r['group']=="default" and not r['canonical']]),
                literal_name=counts([r['intent_ok'] for r in recs if r['group']=="default" and r['canonical']]),
                hit_project=counts([r['pid']==r['retrieval']['matched'] for r in recs if r['group']=='default']),
                switches=counts([all(t["intent_ok"] for t in recs[j:j+2]) for j in range(0,len(recs),4)]),
                overrefusal=sum(r["pred"]=="E" and r["target"]!="E" for r in recs),
                tie_resolved_by_model=sum(r["answer"].get("tie_count",0)>1 for r in recs))
            unique_requests={(r["project"],r["net"],r["text"]):r["intent_ok"] for r in recs}
            score["unique"]=counts(list(unique_requests.values()))
            report[key]=score
            print(key,score["intent"],score["explicit"],score["physical"],flush=True)
    for version in ("base","tuned"):
        out=predictions[version]
        changed=out["changed"]
        orig=out["ngram"][::4]
        both=[a==q["target"] and b==t for a,b,t,q in zip(orig,changed,changed_target,requests[::4])]
        report[version+"_revisions"]=dict(new_card=counts([a==b for a,b in zip(changed,changed_target)]),both=counts(both),
            unknown=counts([k=='E' for k in out["unknown"]]))
    report["comparisons"]={a+"__"+b:compare_board(hits[a],hits[b]) for a,b in [
        ("base_raw","tuned_raw"),("base_ngram","tuned_ngram"),("tuned_raw","tuned_ngram"),("tuned_exact","tuned_ngram")]}
    dump("metrics.json",report)
    dump("decisions.json",assembled)
    recs=assembled["tuned_ngram"]
    with open(OUT/"commands.csv","w",encoding='utf-8-sig',newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["板号","网络","类别","项目检索词","用户指令","检索卡片","检索得分","经验原文","参考意图","模型意图","第一列","第二列","线宽mm","布线符合","暂停原因"])
        for r in recs:
            a=r["answer"];e=r["retrieval"];choices=[LETTERS[i] for i in a["rows"]] if a["status"]=="route" else ["",""]
            writer.writerow([r["board"],r["net"],r["group"],r["project"],r['text'],e["matched"],e["score"],e["note"],MEANING[POLICY.index(r["target"])],
                MEANING[POLICY.index(r["pred"])],*choices,a.get("width_mm"),r["physical_ok"],a.get("reason","")])
    todo=[]
    for g in groups[:3]:
        for j,b in enumerate(geom):
            items=[r for r in recs if r["group"]==g and r["board"]==j]
            assert [r['channel'] for r in items]==list(range(8))
            todo.append((g,b,items))
    with cf.ThreadPoolExecutor(3) as pool:
        checked=list(pool.map(board_job,todo))
    dump("board_audit.json",checked)
    to_submit=[r for r in checked if r['submitted']]
    totals=dict(attempted=len(checked),withheld=len(checked)-len(to_submit),submitted=len(to_submit),
        drc_pass=sum(r["drc"]["errors"]==0 and r["drc"]["unconnected"]==0 for r in to_submit),
        warnings=sum(r["drc"]["warnings"] for r in to_submit),
        widths=sum(r["saved_widths_ok"] for r in to_submit),fully_compliant=sum(r["width_and_route_compliant"] and r["saved_widths_ok"] and r["drc"]["errors"]==0 for r in to_submit))
    report["board_audit"]=totals
    dump("metrics.json",report)
    print("board summary",totals,flush=True)
if __name__=="__main__":audit()
