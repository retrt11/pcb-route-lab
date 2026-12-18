"""Local, batchable inference. One shared Strata forward, two literal model suffixes."""
from pathlib import Path
import sys,json,os,hashlib,time,uuid
import numpy as np
from strata_run import WORK,ROOT,MODEL,encode,extract
from bench import LETTERS,task
from views import transforms,combo
from experience import Experience
from instruction import request,MEANING,TOKENS_INTENT,POLICY
PACK=ROOT/"model"/"Qwen4-35B-A3B-PCB.strata"
INTENT=WORK/"results"/"instructions"/"PCB-instruction.safetensors"
def tokenize_field(rows,k):return encode(task(transforms(rows)[k]))
def digest(ids):
    return hashlib.sha256(np.asarray(ids,dtype="<i4").tobytes()).hexdigest()
def small_sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run_seqs(seqs,*,model=PACK,reserve=None,force=False):
    if not seqs:return np.empty((0,8192),dtype='f')
    if reserve is None:reserve=int(os.environ.get('PCB_RESERVE','6400'))
    assert model in (MODEL,PACK)
    # The only changed tensors are downstream of R39. Both packs share the cache.
    cache=ROOT/"captures"/"offline_v1_8f2ee55f"
    cache.mkdir(parents=True,exist_ok=True)
    keys=[digest(s) for s in seqs]
    pending={}
    for k,s in zip(keys,seqs):
        p=cache/(k+".bin")
        if force or not p.is_file() or p.stat().st_size!=32768:pending[k]=s
    if pending:
        for f in ("data","logs"):(WORK/f).mkdir(exist_ok=True)
        rows=extract("local_"+uuid.uuid4().hex[:10],list(pending.values()),model=model,reserve=reserve)["states"]
        for k,row in zip(pending,rows):
            p=cache/(k+".bin");tmp=p.with_suffix(".tmp"+uuid.uuid4().hex)
            tmp.write_bytes(row.astype('<f4').tobytes());tmp.replace(p)
    x=np.stack([np.fromfile(cache/(k+".bin"),'<f4') for k in keys])
    if not np.isfinite(x).all():raise ValueError("Invalid Strata cache")
    return x
def logits(x,kind="route",base=False):
    import torch
    from train import Tail,restore
    torch.set_num_threads(4)
    if kind=="route":model=Tail(MODEL if base else PACK)
    else:
        model=Tail(tokens=TOKENS_INTENT)
        if not base:
            lock=json.loads((INTENT.parent/"lock.json").read_text())
            if lock["checksum"]!=small_sha(INTENT):raise ValueError("指令权重校验失败")
            restore(model,INTENT)
    model.eval()
    with torch.inference_mode():
        return np.vstack([model(model.normalize(q)).numpy() for q in torch.from_numpy(x).split(256)])
def infer(fields=(),requests=(),*,base=False,views=1,reserve=None,force=False):
    assert views in (1,4)
    seqs=[tokenize_field(r,j) for j in range(views) for r in fields]+list(requests)
    x=run_seqs(seqs,model=MODEL if base else PACK,reserve=reserve,force=force)
    n=len(fields)*views
    rows=logits(x[:n],"route",base).reshape(views,-1,4) if n else np.empty((views,0,4))
    choices=combo(rows) if views==4 else rows[0]
    intents=logits(x[n:],"intent",base) if len(requests) else np.empty((0,5))
    return choices,intents
def decision(row):
    v=np.exp(row-row.max());v/=v.sum()
    return dict(token=POLICY[row.argmax()],meaning=MEANING[row.argmax()],score=round(float(v.max()),5),
        logits=[round(float(a),5) for a in row])
