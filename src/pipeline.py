"""Serial GPU stages. An existing result is reused only with its metadata and required files."""
import sys,os,json,time,subprocess
from strata_run import WORK,MODEL,ROOT,extract,encode
from pathlib import Path
from bench import seqs
from views import make_views
from probes import TRAIN,CHECK
import numpy as np
def stage(log,*args):
    (WORK/"logs").mkdir(exist_ok=True)
    with open(WORK/"logs"/f"{log}.log","wb") as f:
        print(time.strftime("%F %T"),"stage",log,*args,flush=True)
        p=subprocess.run([sys.executable,"-X","utf8","-u",*map(str,args)],cwd=WORK,stdout=f,stderr=subprocess.STDOUT)
        if p.returncode:raise RuntimeError((log,p.returncode))
def complete(name):
    return (WORK/"data"/f"{name}.npz").is_file() and (WORK/"logs"/f"{name}.json").is_file()
def split_run(name,batch,model=MODEL):
    lengths=[len(v) for _,v in batch]
    if all(complete(n) for n,_ in batch):return
    if not complete(name):
        extract(name,[s for _,L in batch for s in L],model=model)
    meta=json.loads((WORK/"logs"/f"{name}.json").read_text())
    assert meta['n']==sum(lengths)
    parts=np.split(np.load(WORK/"data"/f"{name}.npz")["states"],np.cumsum(lengths)[:-1])
    start=0
    for (sub,req),part in zip(batch,parts):
        assert len(part)==len(req)
        np.savez(WORK/"data"/f"{sub}.npz",states=part)
        (WORK/"logs"/f"{sub}.json").write_text(json.dumps(dict(parent=name,start=start,n=len(req),end=start+len(req)),indent=2),encoding="utf8")
        start+=len(req)
def final_train():
    assert all(complete(f"fit{i}") for i in range(1,5)) and complete("validation")
    if not (WORK/"results"/"final_4.json").is_file() or len(json.loads((WORK/"results"/"final_4.json").read_text()))<6:
        stage("full_train","src/experiments.py",4,"cuda","final","head","norm","mixer","up","down","regularized")
def validate():
    split_run('validation_views',[('valid_mirror',make_views("valid")),("format_probes",[encode(t) for t in TRAIN+CHECK])])
    (WORK/"data"/"format_probes.json").write_text(json.dumps(dict(train=TRAIN,checks=CHECK),ensure_ascii=False,indent=2),encoding='utf8')
def deploy():
    d=json.loads((WORK/"results"/"final_4.json").read_text())
    assert len(d)==6
    winner=min(d,key=lambda j:d[j]["val"]["nll"])
    ckpt=WORK/"results"/"checkpoints"/winner/"weights.safetensors"
    output=WORK/"results"/"Qwen4-35B-A3B-PCB.safetensors"
    if not (WORK/"results"/"calibration.json").exists():
        stage("calibration","src/calibrate.py",ckpt)
    if not (ROOT/"model"/"Qwen4-35B-A3B-PCB.strata").exists():
        stage("export_pack","src/export_pack.py",output)
    stage("lock","src/evaluate.py","lock")
def heldout():
    assert (WORK/"results"/"selection.json").is_file()
    for split,sub in (("test","eval"),("wide","wide")):
        # The tuned pack shares exactly the same R39 tensors. Load the exported
        # file in Strata for the held-out runs, then replay both original and new suffixes.
        split_run(split+"_views",[(sub,seqs(split)),(split+"_mirror",make_views(split))],
                  model=ROOT/"model"/"Qwen4-35B-A3B-PCB.strata")
        stage("evaluate_"+split,"src/evaluate.py",split)
if __name__=="__main__":
    stages={"train":final_train,"views":validate,"export":deploy,"test":heldout}
    for name in sys.argv[1:] or stages:
        print(time.strftime("%F %T"),'begin',name,flush=True)
        stages[name]()
        print(time.strftime("%F %T"),'done',name,flush=True)
