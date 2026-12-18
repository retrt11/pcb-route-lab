from bench import *
from strata_run import MODEL,ROOT
from time import strftime
def transforms(rows):
    return [rows,[r[::-1] for r in rows],rows[::-1],[r[::-1] for r in rows[::-1]]]
def make_views(split):
    inp=fields(split)
    return [encode(task(transforms(r)[k])) for k in (1,2,3) for r in inp]
def combo(logits):
    """[4, sample, A..D] in native orientations -> average in first view coordinates."""
    assert logits.ndim==3 and logits.shape[0]==4 and logits.shape[2]==4
    return (logits[0]+logits[1]+logits[2,:,::-1]+logits[3,:,::-1])*.25
def run_views(split):
    name=f"{split}_mirror"
    d=WORK/"data"/(name+".npz")
    if d.is_file():return
    extract(name,make_views(split))
if __name__=="__main__":
    for arg in sys.argv[1:]:run_views(arg)
