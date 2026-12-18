"""Evaluate three levels of retrieval, direct instruction, and an explicit preference table.
Physical tie-break is fixed lexicographic order, so the instruction effect is isolated.
"""
from policy_router import *
from intent_eval import board_job,physical_check,counts,read,dump
from instruction_data import test_ids,DATA
from instruction import plan,MEANING,LETTERS
from local_predict import logits
from strata_run import ROOT
from collections import Counter
import concurrent.futures as cf
import numpy as np,csv
def data(boards):
    ix=read("test_index.json")
    ix={mode:ix[mode][:boards*32] for mode in ("raw","exact","ngram")}
    n=max(map(max,ix.values()))+1
    d=ROOT/"captures"/"intent_blind"
    tokens=test_ids()
    with (d/"requests.jsonl").open(encoding="utf8") as inp:
        assert all(json.loads(next(inp))["full_ids"]==tokens[i] for i in range(n))
    z=np.stack([np.fromfile(d/f"r{i:06}.R39.f32",dtype="<f4") for i in range(n)])
    if not (z.shape==(n,8192) and np.isfinite(z).all()):raise ValueError("Incomplete inference")
    return z,ix
def readout(recs):
    def count(f,t="intent_ok"):return counts([r[t] for r in recs if f(r)])
    return dict(n=len(recs),intent=count(lambda q:True),physical=count(lambda q:True,"physical_ok"),
            groups={g:count(lambda q:q['group']==g) for g in ("default","override","alternate","hold")},
            changed_names=count(lambda q:q['group']=='default' and not q['canonical']),
            exact_names=count(lambda q:q['group']=='default' and q['canonical']),
            pair_correct=counts([recs[j]['intent_ok'] and recs[j+1]['intent_ok'] for j in range(0,len(recs),4)]),
            explicit=count(lambda q:q['group'] in ('override','alternate')),
            accepted_missing=sum(r['pred']!='E' and r['target']=='E' for r in recs),
            excessive_hold=sum(r['pred']=='E' and r['target']!='E' for r in recs),
            retrieval_hit=sum(r['retrieval']['matched']==r['pid'] for r in recs[::4]),
            unique=len(set((q['project'],q['net'],q['text']) for q in recs)))
def run(boards=32,render=True):
    lib=Experience(OUT/"typed_snapshot.json")
    lock=json.loads((OUT/"router_lock.json").read_text())
    assert lib.digest==lock['table']
    x,ix=data(boards)
    qlist=read("requests.json")[:boards*32];geom=read("geometry.json")[:boards]
    version="router" if boards==32 else f"router_dev{boards}"
    arms={}
    for tag,ls,codes in (("base",logits(x,"intent",True),POLICY),("tuned",logits(x,"intent",False),POLICY),("typed",router_logits(x),ROUTE)):
        for mode,ids in ix.items():
            name=tag+"_"+mode
            labels=[codes[v] for v in ls[ids].argmax(1)]
            hits=[lib.lookup(q["project"],mode) for q in qlist]
            preds=[resolve(a,lib,e) for a,e in zip(labels,hits)]
            arms[name]=[dict(**q,retrieval=e,label=c,pred=p) for q,e,c,p in zip(qlist,hits,labels,preds)]
    dump(version+"_labels.json",{k:[(r["label"],r["pred"]) for r in seq] for k,seq in arms.items()})
    summary=dict(boards=boards,inference="Matched prompts. 5-way direct intent vs 6-way including consult memory. Discrete field edited separately. Equal-cost routes use fixed lexicographic order in every arm.",
                 independent="Boards 16..31 only for new router. Earlier first 16 used to diagnose five-way model.",
                 all={},fresh={},paired={})
    for k,seq in arms.items():
        for q in seq:
            b=geom[q['board']];i=q["channel"]
            answer=plan(b['fields'][i*2:i*2+2],q['pred'],np.zeros((2,4)),q['text'])
            q.update(answer=answer,intent_ok=q["pred"]==q["target"],physical_ok=physical_check(q,answer,b))
        summary["all"][k]=s=readout(seq)
        if boards>16:summary["fresh"][k]=readout(seq[512:])
        print(k,s["intent"]["ok"],s["physical"]["ok"],[v["ok"] for v in s["groups"].values()],flush=True)
    for a,b in [("typed_raw","typed_ngram"),("typed_exact","typed_ngram"),("tuned_ngram","typed_ngram"),("base_raw","typed_ngram")]:
        if boards<=16:continue
        delta=np.array([u["intent_ok"]-v["intent_ok"] for u,v in zip(arms[b][512:],arms[a][512:])])
        n=boards-16
        ix2=np.random.default_rng(351221).integers(0,n,(12000,n))
        summary["paired"][a+"__"+b]=dict(diff=float(delta.mean()),ci95=np.quantile(delta.reshape(n,32).mean(1)[ix2].mean(1),[.025,.975]).tolist(),better=int((delta>0).sum()),worse=int((delta<0).sum()))
    r=arms["typed_ngram"]
    # Change only the structured preference, leaving neural inputs and narrative notes identical.
    revs={v['id']:v['new_intent'] for v in read("revision.json")}
    altered=Experience(OUT/"typed_snapshot.json")
    for card in altered.rules:
        if card['id'] in revs:card['preference']=NAMES[POLICY.index(revs[card['id']])]
    summaries={}
    for name,part in [("all",r),("fresh",r[512:])]:
        if not part:continue
        after=[resolve(q['label'],altered,q['retrieval']) for q in part]
        summaries[name]=dict(new_default=counts([a==revs[q["pid"]] for a,q in zip(after[::4],part[::4])]),
                  both_defaults=counts([q['intent_ok'] and a==revs[q["pid"]] for a,q in zip(after[::4],part[::4])]),
                  unchanged_user_override=counts([q['intent_ok'] and a==q['target'] for a,q in zip(after[1::4],part[1::4])]))
    summary["field_change"]=summaries
    dump(version+"_summary.json",summary)
    dump(version+"_decisions.json",r)
    with open(OUT/(version+"_audit.csv"),"w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["板号","网络","项目名","要求","场景","命中","分数","经验内容","原始动作","目标","执行","是否符合要求","线宽mm","行位","原因"])
        for q in r:
            e=q['retrieval'];a=q['answer']
            w.writerow([q['board'],q['net'],q['project'],q['text'],q['group'],e["matched"],e["score"],e["note"],q["label"],
                  MEANING[POLICY.index(q['target'])],MEANING[POLICY.index(q['pred'])],q['physical_ok'],a.get("width_mm"),
                  ''.join(LETTERS[i] for i in a.get("rows",[])),a.get("reason","")])
    if render:
        jobs=[]
        for g in ("default","override","alternate"):
            for bi,b in enumerate(geom):
                qs=[q for q in r if q['group']==g and q['board']==bi]
                jobs.append(("typed_"+g,b,qs))
        with cf.ThreadPoolExecutor(3) as pool:checked=list(pool.map(board_job,jobs))
        dump(version+"_boards.json",checked)
        for k,part in [("all",checked),("fresh",[z for z in checked if int(z['id'].split("_")[-1])>=16])]:
            if not part:continue
            ok=[z for z in part if z["submitted"]]
            fields=dict(requested=len(part),submitted=len(ok),drc_clean=sum(not z['drc']['errors'] and not z['drc']['unconnected'] for z in ok),
              widths=sum(z["saved_widths_ok"] for z in ok),correct=sum(z["width_and_route_compliant"] and z["saved_widths_ok"] and z["drc"]["errors"]==0 for z in ok))
            print(k,fields,flush=True);summary["boards_"+k]=fields
        dump(version+"_summary.json",summary)
if __name__=="__main__":
    run(int(sys.argv[1]) if len(sys.argv)>1 else 32,"--quick" not in sys.argv)
