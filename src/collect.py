"""Collect R39 states using Strata's local CUDA engine. Save snapshots at split boundaries."""
from bench import *
from strata_run import MODEL
from time import strftime
PLAN=[("validation","valid",0,384),("fit1","train",0,1536),("fit2","train",1536,3072),("fit3","train",3072,4608),("fit4","train",4608,6144),("eval","test",0,1024),("wide","wide",0,512)]
def collect(which):
    for name,split,a,b in PLAN:
        if which and name not in which:continue
        p=WORK/"data"/f"{name}.npz"
        meta=WORK/"logs"/f"{name}.json"
        if p.exists() and meta.exists() and json.loads(meta.read_text())['n']==b-a:
            print("already cached",name,flush=True)
            continue
        run(name,split,a,b)
if __name__=="__main__":
    collect(sys.argv[1:])
