"""Fine-tune the actual Qwen4 final mixer and/or four LM output rows.
Inputs are cached Strata R39 tensors. The model being fitted is exactly the suffix
of the released model. No classifier, hand-designed features or target-dependent
rules are used at prediction time. Only the four valid coordinate tokens compete.
"""
import argparse,sys,time,copy,math,random
from safetensors.torch import save_file,load_file
from qwen_tail import *
from bench import labels,SEED
from metrics import metrics
def cpu_dict(model):
    return {k:v.detach().cpu().clone().contiguous() for k,v in model.named_parameters()}
def save(tail,path,meta,keys=None):
    payload={MAP[k]:v for k,v in cpu_dict(tail).items() if keys is None or k in keys}
    save_file(payload,str(path),metadata=dict(tokens=json.dumps(tail.tokens),base=MODEL.name,details=json.dumps(meta)))
def restore(tail,path):
    st=load_file(str(path),device="cpu")
    with torch.no_grad():
        for k,key in MAP.items():
            if key in st:getattr(tail,k).copy_(st[key])
    return tail
def states(name):
    with np.load(WORK/"data"/f"{name}.npz") as raw:
        x=raw["states"]
    assert x.ndim==2 and x.shape[1]==8192 and np.isfinite(x).all()
    return torch.from_numpy(x)
def available(name):
    return (WORK/"logs"/(name+".json")).is_file() and (WORK/"data"/(name+".npz")).is_file()
def load_data(n):
    X=torch.cat([states(f"fit{i+1}") for i in range(n)])
    y=labels('train')[:len(X)]
    return X,torch.as_tensor(y),states('validation'),torch.as_tensor(labels('valid'))
def mini_loader(X,y,bs,gen):
    ix=torch.randperm(len(y),generator=gen).to(X.device)
    for b in ix.split(bs):yield X[b],y[b]
def check(logits,y):
    scores=metrics(logits.detach().float().cpu().numpy(),y.detach().cpu().numpy())
    if logits.size(-1)!=4:
        return {k:v for k,v in scores.items() if k in ('n','acc','right','nll')}
    return scores
def fit(name,inputs,device="cpu",mode="mixer",lr=.00022,head_lr=.001,batch=128,epochs=80,patience=9,seed=SEED,dropout=0.,init=None,tokens=MASK,tol=1.e-5):
    start=time.monotonic()
    torch.manual_seed(seed);random.seed(seed);np.random.seed(seed)
    gen=torch.Generator().manual_seed(seed)
    out=WORK/"results"/"checkpoints"/name
    out.mkdir(parents=True,exist_ok=True)
    model=Tail(tokens=tokens).to(device)
    if init:restore(model,init)
    keys={"head":["head"],"norm":["norm","head"],"mixer":["down","up","norm","head"],"up":["norm","up","head"],"down":["norm","down","head"]}[mode]
    for k,w in model.named_parameters():w.requires_grad_(k in keys)
    trainable=sum(w.numel() for w in model.parameters() if w.requires_grad)
    X,y,V,z=(x.to(device) for x in inputs)
    with torch.no_grad():
        X=model.normalize(X);V=model.normalize(V)
        vbase=check(model(V),z)
        if mode=="head":
            X=torch.cat([model.mix(x) for x in X.split(512)])
            V=model.mix(V)
    groups=[dict(params=[getattr(model,k)],lr=head_lr if k=="head" else lr*(3 if k=="norm" else 1)) for k in keys]
    optimizer=torch.optim.AdamW(groups,betas=(.9,.98),weight_decay=.01,fused=(device=="cuda"))
    def predict(x,train=False):
        if mode=="head":return F.linear(F.dropout(x,p=dropout,training=train),model.head)
        m=model.mix(x)
        return F.linear(F.dropout(m,p=dropout,training=train),model.head)
    setup=dict(name=name,mode=mode,lr=lr,head_lr=head_lr,batch=batch,epochs=epochs,patience=patience,seed=seed,trainable=trainable,device=device,dropout=dropout,
            keys=keys,n_train=len(y),n_valid=len(z),base=vbase,tokens=tokens,tol=tol,init=str(init) if init else None)
    print(time.strftime("%F %T"),"FIT",setup,flush=True)
    history=[]
    best_loss=1.e9;anchor=1.e9;age=0;best_epoch=0
    for epoch in range(1,epochs+1):
        model.train()
        a_loss=torch.zeros((),device=device);a_right=torch.zeros((),device=device)
        for h,t in mini_loader(X,y,batch,gen):
            optimizer.zero_grad(set_to_none=True)
            l=predict(h,True)
            loss=F.cross_entropy(l,t)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
            optimizer.step()
            a_loss+=loss.detach()*len(t);a_right+=(l.argmax(-1)==t).sum().detach()
        model.eval()
        with torch.no_grad():
            logits=predict(V)
            val=check(logits,z)
            val_loss=val["nll"]
            assert math.isfinite(val_loss)
            row=dict(epoch=epoch,train_loss=float(a_loss)/len(y),train_acc=float(a_right)/len(y),val=val,sec=time.monotonic()-start)
            history.append(row)
            if val_loss<best_loss:
                best_loss=val_loss;best_epoch=epoch
                best=cpu_dict(model)
            if val_loss < anchor-tol:
                anchor=val_loss;age=0
            else:age+=1
            extra=f" Ch {val['channel']:.4f} Boards {val['board']:.4f}" if 'board' in val else ''
            print(f"{name} e{epoch:03}: Train CE {row['train_loss']:.6f}  Acc {row['train_acc']:.4f}  Val CE {val_loss:.6f} Acc {val['acc']:.4f}{extra} patience {age}/{patience}",flush=True)
            if age>=patience:break
    model.load_state_dict(best)
    save(model,out/"weights.safetensors",dict(name=name,epoch=best_epoch,valid_nll=best_loss),keys)
    float_best=history[best_epoch-1]["val"]
    model.requantize(keys)
    with torch.no_grad():vq=check(predict(V),z)
    summary=dict(setup=setup,history=history,best_epoch=best_epoch,best=float_best,quantized=vq,stop="patience" if age>=patience else "budget",seconds=time.monotonic()-start)
    (out/"run.json").write_text(json.dumps(summary,indent=2),encoding='utf8')
    print(time.strftime("%F %T"),"BEST",name,best_epoch,float_best,"S8",vq,summary['stop'],summary["seconds"],flush=True)
    return summary
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--parts",type=int,default=1)
    p.add_argument("--name",default="pilot")
    p.add_argument("--mode",default="head")
    p.add_argument("--threads",type=int,default=5)
    p.add_argument("--lr",type=float,default=.00012)
    p.add_argument("--head-lr",type=float,default=.0015)
    p.add_argument("--batch",type=int,default=128)
    p.add_argument("--epochs",type=int,default=80)
    p.add_argument("--patience",type=int,default=10)
    p.add_argument("--dropout",type=float,default=0)
    p.add_argument("--seed",type=int,default=SEED)
    a=p.parse_args()
    torch.set_num_threads(a.threads)
    if a.device=="cuda":print(torch.cuda.get_device_name(),flush=True)
    fit(a.name,load_data(a.parts),a.device,a.mode,a.lr,a.head_lr,a.batch,a.epochs,a.patience,a.seed,a.dropout)
if __name__=="__main__":main()
