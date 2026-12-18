"""Recheck release fixes on previously inspected examples. This is a regression check, not a blind score."""
from pathlib import Path
from guard import guarded
from experience import Experience
from strata_run import WORK
import json,hashlib
def read(p):return json.loads((WORK/p).read_text(encoding='utf8'))
def main():
    q=read("data/challenge/requests.json");p=read("results/challenge/predictions.json")
    lib=Experience(WORK/"data/challenge/library.json")
    assert len(q)==len(p)==144
    changes=[];before=after=0
    for i,(case,record) in enumerate(zip(q,p)):
        entry=lib.lookup(case['project'])
        verdict=guarded(case['text'],record['label'],record['probability'],lib,entry)
        before+=case['target']==record['guard'];after+=case['target']==verdict["action"]
        if record['guard']!=verdict["action"]:
            changes.append(dict(i=i,command=case["text"],old=record['guard'],new=verdict['action'],target=case['target']))
    print("Regression",before,after,len(changes))
    output=dict(protocol="Regression after inspecting prior failures. Frozen study scores are retained separately.",guard_sha=hashlib.sha256((WORK/'src/guard.py').read_bytes()).hexdigest(),n=len(q),before=before,after=after,changes=changes)
    (WORK/"results/challenge/release_regression.json").write_text(json.dumps(output,indent=2,ensure_ascii=False),encoding="utf8")
    assert all(v["new"]==v['target'] for v in changes)
if __name__=="__main__":main()
