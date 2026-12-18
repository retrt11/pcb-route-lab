"""Route eight channels of a two-layer feed-through board. Disjoint via fields by design."""
import random,hashlib,json,sys
from pathlib import Path
from strata_run import WORK,encode,T,extract
from collections import Counter
import numpy as np
LETTERS="ABCD"
TOKENS=[32,33,34,35]  # Checked against tokenizer on first model call.
SEED=351217
CHANNELS=8
WINDOWS=2
def pattern(rows):
    # Disallow leakage even after a board flip or a reversal of the connector order.
    return min(tuple(x[::a] for x in rows[::b]) for a in (1,-1) for b in (1,-1))
def task(rows):
    return ("PCB F.Cu routing. X = plated GND via (blocked), o = back pad (safe), . = empty. "
            "Route straight across this field without hitting a via. Output only the row letter.\n"
            +"\n".join(k+": "+v for k,v in zip(LETTERS,rows)))
def code(row):
    return [j for j,s in enumerate(row) if "X" not in s]
def build(path=WORK/"data"/"boards.jsonl"):
    seen=set()
    specs=[("train",384,6),("valid",24,6),("test",64,6),("wide",32,8)]
    allboards=[]
    for s,(split,n,w) in enumerate(specs):
        rng=random.Random(SEED+1009*s)
        targets=list(range(4))*(n*CHANNELS*WINDOWS//4)
        rng.shuffle(targets)
        for b in range(n):
            board=dict(split=split,id=f"{split}_{b:03d}",fields=[])
            for i in range(CHANNELS*WINDOWS):
                y=targets.pop()
                while True:
                    rows=[]
                    for r in range(4):
                        # Each row has physical sites, including the clear row. Ground pads on the
                        # opposite layer do not obstruct a top trace. No input field stores its label.
                        ns=rng.choices([1,2,3],[.25,.56,.19])[0] if split!="wide" else rng.choice([2,3,4])
                        vcount=0 if r==y else rng.choices(list(range(1,ns+1)),[1./(i*i) for i in range(1,ns+1)])[0]
                        places=list('X'*vcount+'o'*(ns-vcount)+'.'*(w-ns))
                        rng.shuffle(places)
                        rows.append(''.join(places))
                    key=pattern(rows)
                    if key not in seen:break
                seen.add(key)
                assert code(rows)==[y]
                board['fields'].append(rows)
            allboards.append(board)
    raw=''.join(json.dumps(x,ensure_ascii=True,separators=(',',':'))+"\n" for x in allboards).encode()
    if path.exists() and path.read_bytes()!=raw:raise ValueError("Split lock exists; do not replace it.")
    path.write_bytes(raw)
    protocol=dict(sha256=hashlib.sha256(raw).hexdigest(),seed=SEED,metrics=["gate hit-free fraction","fully clear two-window channels","all eight channels clear","KiCad DRC errors and unconnected items"],
      splits=specs,selection="Choose the valid checkpoint with lowest validation cross-entropy, never on test. Representative test example: earliest board with tuned DRC pass and base error count nearest to median across all test boards.",
      display_gate="show only when in-distribution test >= 90% clean channels, >= 75% fully clean boards, at least 10 pp higher clean-board rate, and example KiCad DRC has no errors",
      protocol="No retry, no routing repair. A/B/C/D give the four possible transverse coordinates, one inference per window. A via at the predicted row is a collision; upper and lower pad centers are 1 mm apart. All F.Cu signal traces are 0.24 mm. Same vertices generator for both models.",
      template=task(["{A}","{B}","{C}","{D}"]))
    (path.parent/"protocol.json").write_text(json.dumps(protocol,indent=2),encoding='utf8')
    print(protocol['sha256'],len(allboards),len(seen),TOKENS)
    for split,_,w in specs:
        fields=[rows for b in allboards if b["split"]==split for rows in b["fields"]]
        lengths=[len(encode(task(x))) for x in fields]
        print(split,len(fields),Counter(code(x)[0] for x in fields),min(lengths),np.mean(lengths),max(lengths))
def boards(split):
    p=WORK/"data"/"boards.jsonl"
    assert hashlib.sha256(p.read_bytes()).hexdigest()==json.loads((p.parent/"protocol.json").read_text())["sha256"]
    return [b for b in map(json.loads,p.read_text().splitlines()) if b['split']==split]
def fields(split):
    return [r for b in boards(split) for r in b['fields']]
def labels(split):
    return np.array([code(r)[0] for r in fields(split)],dtype=np.int64)
def seqs(split):
    return [encode(task(row)) for row in fields(split)]
def run(name,split,start,end,mode="hidden",**kwargs):
    return extract(name,seqs(split)[int(start):int(end)],mode=mode,**kwargs)
if __name__=="__main__":
    if len(sys.argv)==1:build()
    else:run(*sys.argv[1:])
