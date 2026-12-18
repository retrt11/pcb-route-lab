"""Frozen paired PCB evaluation. Build identical input token sequences without displaying answers."""
import os,sys,json,hashlib
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
PROJ=Path(os.environ.get("PCB_LAB",HERE.parent/'pcb-route-lab'))
if 'PCB_LAB' not in os.environ:
    for parent in [HERE.parent,HERE.parent.parent]:
        if (parent/'src'/'experience.py').is_file():
            PROJ=parent
            break
sys.path.insert(0,str(PROJ/'src'))
from experience import Experience
def read(s):return json.loads((PROJ/s).read_text(encoding='utf8'))
def sha(s):
    if isinstance(s,str):s=s.encode('utf8')
    return hashlib.sha256(s).hexdigest()
def serialize(d):return json.dumps(d,ensure_ascii=False,separators=(',',':'))
def wrap(s):
    return "<|im_start|>user\n"+s+"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
def prompt(q,note):
    return ("PCB 上北下南。只回一个字母。A取最上 B取最下 C避背面探点 D总线长最短 E暂停。"
      "用户本次要求优先于经验。互斥或缺必要资料选E。\n"
      f"项目 {q['project']}，{q['net']}。\n经验 {note if note else '未查到'}\n本次 {q['text']}")
def field(rows):
    return ("PCB F.Cu routing. X = plated GND via (blocked), o = back pad (safe), . = empty. "
            "Route straight across this field without hitting a via. Output only the row letter.\n"
            +"\n".join(k+": "+v for k,v in zip('ABCD',rows)))
def gen():
    specs=read("data/challenge/lock.json")
    for key,h in specs["data"].items():assert sha((PROJ/'data/challenge'/key).read_bytes())==h
    cold=read("data/challenge/requests.json")
    old=read("data/instructions/requests.json")[512:]
    new=Experience(PROJ/'data/challenge/library.json')
    prev=Experience(PROJ/'results/instructions/typed_snapshot.json')
    assert len(cold)==144 and len(old)==512
    rows=[]
    def put(tag,idx,arm,text,gold,b,g,net):
        assert gold in 'ABCDE'
        rows.append(dict(key=f"{tag}:{idx}:{arm}",part=tag,index=idx,mode=arm,board=b,group=g,net=net,text=wrap(text),gold=gold))
    def memory(tag,qs,lib,arm):
        for i,q in enumerate(qs):
            hit=lib.lookup(q['project'],arm)
            put(tag,i,arm,prompt(q,hit['note']),q['target'],q['board'],q['group'],q['net'])
    memory('challenge',cold,new,'ngram')
    memory('challenge',cold,new,'raw')
    geom=[json.loads(l) for l in (PROJ/'data/boards.jsonl').read_text(encoding='utf8').splitlines()]
    test=[b for b in geom if b['split']=='test']
    wide=[b for b in geom if b['split']=='wide']
    def windows(B):
        for b in B:
            for j,rows in enumerate(b['fields']):
                target,=[k for k,v in zip('ABCD',rows) if 'X' not in v]
                put('geo',j,b['id'],field(rows),target,b['id'],b['split'],f'SIG{1+j//2}')
    windows(test[:8]+wide[:8])
    memory('legacy',old,prev,'ngram')
    windows(test[8:]+wide[8:])
    memory('legacy',old,prev,'raw')
    # Counterfactual intervention. Exchange north/south, minimum length/avoidance.
    # Default targets change, explicit, missing and hold commands must remain invariant.
    pairs={'northmost':'B','southmost':'A','avoid_rear_pads':'D','minimum_length':'C'}
    notes={'A':'本项目默认选最上方的可行通道。','B':'本项目默认选最下方的可行通道。',
           'C':'本项目默认避开板背测试焊盘投影。','D':'本项目默认采用总线长最短的可行走法。'}
    for i,q in enumerate(cold):
        hit=new.lookup(q["project"],"ngram");card=next((r for r in new.rules if r["id"]==hit["matched"]),None)
        if card is None:continue
        inv=pairs[card['preference']]
        for arm,k in [('plain','BADC'['ABCD'.index(inv)]),('swapped',inv)]:
            new_gold=k if q["group"]=='default' else q["target"]
            put('flip',i,arm,prompt(q,notes[k]),new_gold,q['board'],q['group'],q['net'])
    assert len(set(r['key'] for r in rows))==len(rows)
    return rows
def build():
    from tokenizers import Tokenizer
    ts=Path(os.environ.get('QWEN_TOKENIZER','tok/tokenizer.json'))
    tokenizer=Tokenizer.from_file(str(ts))
    samples=gen()
    assert all(tokenizer.encode(x).ids==[ord(x)-33] for x in 'ABCDE')
    queries={};meta=[]
    for v in samples:
        s=v.pop('text');h=sha(s)
        queries[h]=tokenizer.encode(s,add_special_tokens=False).ids
        v['hash']=h;meta.append(v)
    q=serialize(queries);m=serialize(meta)
    out=dict(queries_sha256=sha(q),cases_sha256=sha(m),tokenizer_sha256=sha(ts.read_bytes()),n=len(meta),unique=len(queries),tokens=sum(map(len,queries.values())),max_len=max(map(len,queries.values())),counts=dict(Counter(a["part"]+"_"+("single" if a["part"]=="geo" else a["mode"]) for a in samples)),method="One unconstrained greedy output token per unique prompt. No retries on invalid outputs. Both checkpoints share Qwen3.8 tokenizer and native no-thinking suffix. Input order matched. Geometry is single-view.",order="challenge lookup/raw, first 8 standard and 8 wide geometry boards, 512 legacy lookup, remaining geometry, 512 legacy raw, paired intervention.")
    for n,t in [('queries.json',q),('cases.json',m),('protocol.json',json.dumps(out,indent=2))]:
        p=Path(n);assert not p.exists() or p.read_text(encoding='utf8')==t,n
        p.write_text(t,encoding='utf8')
    print(out)
if __name__=='__main__':build()
