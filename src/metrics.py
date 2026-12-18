"""Aggregate individual predictions into physical channels and complete boards."""
import numpy as np
def metrics(logits,y):
    logits=np.array(logits,dtype=np.float64)
    y=np.asarray(y)
    n=len(y)
    ok=logits.argmax(-1)==y
    nll=np.logaddexp.reduce(logits,axis=-1)-logits[np.arange(n),y]
    d=dict(n=int(n),nll=float(nll.mean()),acc=float(ok.mean()),right=int(ok.sum()))
    for k,s in [(2,"channel"),(16,"board")]:
        if n%k==0:
            a=ok.reshape(-1,k).all(1)
            d[s]=float(a.mean())
            d[s+"_ok"]=int(a.sum())
            d[s+"_total"]=int(a.size)
    return d
def compare(before,after,y,nboot=15000):
    base=np.asarray(before).argmax(1)==y
    tuned=np.asarray(after).argmax(1)==y
    rng=np.random.default_rng(351217)
    ix=rng.integers(0,len(y)//16,size=(nboot,len(y)//16))
    out={}
    for k,name in [(1,"field"),(2,"channel"),(16,"board")]:
        a=base.reshape(-1,k).all(1)
        b=tuned.reshape(-1,k).all(1)
        x=a.reshape(-1,16//k).mean(1)
        z=b.reshape(-1,16//k).mean(1)
        lo,hi=np.quantile((z-x)[ix].mean(1),[.025,.975])
        out[name]=dict(delta=float(z.mean()-x.mean()),ci95=[float(lo),float(hi)],improved=int((b&~a).sum()),regressed=int((a&~b).sum()))
    return out
