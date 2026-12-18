"""Full-vocabulary supervised calibration of the four Qwen token rows for native one-token use.
A tied update to those rows leaves every conditional A/B/C/D logit difference
unchanged before re-quantization. All 248,320 output rows enter the normalizer.
"""
from train import *
from probes import TRAIN,CHECK
from export_pack import file_sha
def load_head(device="cuda"):
    s=Strata(str(MODEL));w=s.tensors[MAP['head']];nr,nc=w['shape']
    a=s.raw(MAP['head']).reshape(nr,-1)
    out=torch.empty((nr,nc),dtype=torch.float32,device=device)
    for i in range(0,nr,2048):
        end=min(nr,i+2048)
        out[i:end]=torch.from_numpy(decode_sk(a[i:end],"S8_K").reshape(end-i,nc))
    del a
    s.e8p=None;s.mm.close();s.f.close()
    return out
@torch.no_grad()
def get_x(model,data):
    return torch.cat([model.mix(model.normalize(x.to(model.head.device))) for x in data.split(256)])
@torch.no_grad()
def other_logsumexp(x,head,toks=MASK):
    lse=[]; peak=[]; peakid=[]
    for b in x.split(256):
        l=F.linear(b,head)
        l[:,toks]=-torch.inf
        values,idx=l.max(-1)
        lse.append(l.logsumexp(1));peak.append(values);peakid.append(idx)
    return torch.cat(lse),torch.cat(peak),torch.cat(peakid)
def stats(x,w,lse,mx,y):
    scores=F.linear(x,w);top,id=scores.max(1)
    v_total=torch.logaddexp(lse,scores.logsumexp(1))
    true=scores.gather(1,y[:,None]).squeeze(1)
    return dict(n=len(y),full_nll=float((v_total-true).mean()),valid_token_rate=float((top>mx).float().mean()),full_accuracy=float(((top>mx)&(id==y)).float().mean()),conditional=check(scores,y))
def calibrate(ckpt,device="cuda"):
    torch.set_num_threads(4)
    model=Tail()
    run=json.loads((ckpt.parent/"run.json").read_text())
    keys=run["setup"]["keys"]
    ref=restore(model,ckpt)
    final=copy.deepcopy(ref)
    model.requantize([k for k in keys if k!="head"])
    model.to(device)
    X,y,V,z=load_data(4);P=states("format_probes")
    y=y.to(device);z=z.to(device)
    with torch.no_grad():
        x=get_x(model,X);v=get_x(model,V);p=get_x(model,P)
        w=model.head.detach().clone()
        H=load_head(device)
        assert torch.allclose(H[MASK],Tail().head.to(device))
        print("Loaded entire LM head",tuple(H.shape),"Vocab CE starting",flush=True)
        torch.set_float32_matmul_precision('highest')
        a0,a1,_=other_logsumexp(x,H)
        b0,b1,_=other_logsumexp(v,H)
        c0,c1,cid=other_logsumexp(p,H)
        wq=torch.from_numpy(s8_roundtrip(w.cpu().numpy())).to(device)
        before=stats(v,wq,b0,b1,z)
        # Ordinary prompts keep their uncalibrated probability for the letter set
        # via a Bernoulli KL term, including prompts on electronics.
        P0=F.linear(p,w).logsumexp(1)-c0
        X0=F.linear(x,w).logsumexp(1)-a0
        base_target=P0.sigmoid()[:len(TRAIN)].detach()
        tg=p[:len(TRAIN)]
        print("Before calibration",before,flush=True)
    d=nn.Parameter(torch.zeros(2048,device=device))
    optim=torch.optim.LBFGS([d],lr=1.,max_iter=15,history_size=25,line_search_fn='strong_wolfe',tolerance_grad=1.e-8,tolerance_change=1.e-11)
    def closure():
        optim.zero_grad(set_to_none=True)
        # Conditional CE is constant with respect to d. This is exactly the remaining CE.
        fmt=F.softplus(-X0-x@d).mean()
        retain=F.binary_cross_entropy_with_logits(P0[:len(TRAIN)]+tg@d,base_target)
        loss=fmt+.20*retain+.0005*d.square().sum()
        loss.backward()
        return loss
    hist=[];best_loss=1e9;best=None
    for i in range(12):
        optim.step(closure)
        obj=float(closure().detach())
        with torch.no_grad():
            wnext=w+d.detach().unsqueeze(0)
            wq=torch.from_numpy(s8_roundtrip(wnext.cpu().numpy())).to(device)
            vc=stats(v,wq,b0,b1,z)
            hist.append(dict(step=i+1,objective=obj,shift_norm=float(d.norm()),val=vc))
            if vc["full_nll"]<best_loss:
                best_loss=vc["full_nll"]
                best=(wnext.clone(),wq.clone(),vc,i+1)
            if len(hist)>2 and abs(hist[-1]['objective']-hist[-2]['objective'])<2.e-8:break
    wt,wq,val,step=best
    with torch.no_grad():
        final.head.copy_(wt.cpu())
        tr=stats(x,wq,a0,a1,y)
        testp=p[len(TRAIN):];refp=get_x(Tail().to(device),P[len(TRAIN):])
        pre=(refp@H.T).argmax(1)
        raw=F.linear(testp,H)
        raw[:,MASK]=F.linear(testp,wq)
        post=raw.argmax(1)
        probes=[dict(prompt=t,base_first=T.decode([int(i)]),tuned_first=T.decode([int(j)]),same=bool(i==j)) for t,i,j in zip(CHECK,pre,post)]
    summary=dict(checkpoint=ckpt.parent.name,checkpoint_hash=file_sha(ckpt),unmodified_valid=before,
                 calibration=hist,train=tr,valid=val,best_step=step,background_probes=probes,
                 description="Full-vocabulary CE with tied A-D row adjustment, plus 32 background prompts, KL and L2. Only the 6144 training targets entered gradients.")
    file=WORK/"results"/"Qwen4-35B-A3B-PCB.safetensors"
    save(final,file,dict(source=ckpt.parent.name,epoch=run['best_epoch'],step=step,quant='S8_K native'),keys)
    summary['sha256']=file_sha(file)
    (WORK/"results"/"calibration.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf8')
    print("After",val,"train",tr,"steps",step,"nontask probes",sum(q["same"] for q in probes),"/",len(probes),flush=True)
    return file
if __name__=="__main__":calibrate(Path(sys.argv[1]))
