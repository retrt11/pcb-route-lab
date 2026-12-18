"""Verify deployed Strata checkpoints by native GPU forward on raw, label-free prompts."""
import sys,time,json
from pathlib import Path
import numpy as np
from strata_run import WORK,ROOT,T,MODEL,extract
from bench import boards,seqs,labels,TOKENS
from views import make_views
from metrics import metrics
from probes import CHECK
from strata_run import encode
RES=WORK/"results"
TARGET=ROOT/"model"/"Qwen4-35B-A3B-PCB.strata"
def verify(tag,model,split,allviews=True):
    data=seqs(split)
    if allviews:data+=make_views(split)
    name=f"native_{tag}_{split}"+("_4" if allviews else "_1")
    out=WORK/"data"/f"{name}.npz"
    if not out.exists():extract(name,data,model=model,mode="score")
    with np.load(out) as f:
        ids,lg=f["ids"],f["logits"]
    # Native jobs compute the first answer before the ignored sentinel. Training does not use this sentinel.
    assert np.isfinite(lg).all() and len(lg)==len(data)
    y=labels(split)
    expect=np.load(RES/f"{split}_scores.npz")[tag].reshape(-1,4)[:len(lg)]
    matches=(ids[:,:,None]==np.array(TOKENS)[None,None,:])
    shares=np.where(matches,lg[:,:,None],-np.inf).max(1)
    have=np.isfinite(shares)
    diff=np.abs(shares[have]-expect[have])
    native_argmax=np.where(have.any(-1),shares.argmax(1),-1)
    realfirst=np.array([TOKENS.index(t) if t in TOKENS else -1 for t in ids[:,0]])
    n=len(y)
    hit=realfirst[:n]==y
    skipped=~have.any(-1)
    native_match=native_argmax==expect.argmax(-1)
    scores=dict(model_file=model.name,split=split,views=len(lg)//n,n=len(lg),full_vocab_valid_fraction=float((realfirst!=-1).mean()),
        native_single_greedy_correct=int(hit.sum()),native_single_total=n,native_single_greedy_acc=float(hit.mean()),
        native_single_greedy_channel_pass=int(hit.reshape(-1,2).all(-1).sum()),native_single_greedy_board_pass=int(hit.reshape(-1,16).all(-1).sum()),
        max_logit_difference=float(diff.max()),mean_logit_difference=float(diff.mean()),common_logits=int(len(diff)),
        at_least_one_coordinate=int((~skipped).sum()),masked_greedy_match=int(native_match.sum()),
        masked_greedy_disagree=int((~native_match&~skipped).sum()),masked_greedy_unavailable=int(skipped.sum()),
        all_four_in_top32=int(have.all(-1).sum()),coordinates=TOKENS)
    if allviews:
        # For truncated scores, compare certified bounds without filling unobserved logits.
        # For each coordinate absent in top-K, the kth (last) score is an upper bound.
        lower=shares.reshape(4,n,4).copy()
        upper=np.where(have,shares,lg[:,-1:]).reshape(4,n,4).copy()
        exact=expect.reshape(4,n,4).copy()
        for t in [lower,upper,exact]:t[2:]=t[2:,:,::-1].copy()
        chosen=exact.mean(0).argmax(-1)
        mx=upper.mean(0)
        mx[np.arange(n),chosen]=-np.inf
        proof=lower.mean(0)[np.arange(n),chosen]>mx.max(-1)
        scores["fourview_implied_by_native_top32"]=int(proof.sum())
    print(name,json.dumps(scores),flush=True)
    (RES/f"{name}.json").write_text(json.dumps(scores,indent=2),encoding="utf8")
    return scores
if __name__=="__main__":
    tag=sys.argv[1];model={"base":MODEL,"tuned":TARGET}[tag]
    for s in sys.argv[2:]:verify(tag,model,s.split(":")[0],not s.endswith(":single"))
