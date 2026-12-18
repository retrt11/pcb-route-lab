"""Client for the local llama.cpp endpoint. Sends only IDs, never target labels."""
import requests,json,time,sys,threading,concurrent.futures as cf,hashlib,os
from pathlib import Path
from tokenizers import Tokenizer
port=int(os.getenv("PCB_PORT","19838")); host=f'http://127.0.0.1:{port}'
tok=Tokenizer.from_file(os.getenv("QWEN_TOKENIZER","tok/tokenizer.json"))
local=threading.local()
def session():
    if not hasattr(local,"s"):
        local.s=requests.Session();local.s.trust_env=False
    return local.s
def invoke(item):
    k,ids=item
    start=time.perf_counter()
    q=session().post(host+"/completion",json=dict(prompt=ids,n_predict=1,temperature=0,cache_prompt=False,return_tokens=True,seed=19),timeout=290)
    if not q.ok:raise RuntimeError(q.status_code,q.text[:280])
    y=q.json()
    assert y['tokens_predicted']==1 and y['truncated']==False
    v=y['content']
    tids=y.get('tokens') or []
    if len(tids)==1:
        label=tok.decode(tids,skip_special_tokens=False)
        if label!=v and v!='':raise ValueError((label,v))
        v=label
    return dict(hash=k,answer=v,token=tids[0] if tids else None,n=len(ids),elapsed=time.perf_counter()-start,timings=y.get("timings",{}))
def main():
    start=time.monotonic()
    while time.monotonic()-start<260:
        try:
            if session().get(host+'/health',timeout=3).ok:break
        except requests.RequestException:pass
        time.sleep(1)
    else:raise RuntimeError("Startup timeout")
    warm=tok.encode("<|im_start|>user\n请只回答字母C。<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n",add_special_tokens=False).ids
    print("warm",invoke(('warm',warm)),flush=True)
    protocol=json.loads(Path('protocol.json').read_text())
    query=Path('queries.json').read_text(encoding='utf8')
    assert hashlib.sha256(query.encode()).hexdigest()==protocol["queries_sha256"]
    data=json.loads(query)
    if os.getenv('PAIRED_144')=='1':
        data=dict(list(data.items())[:264])
    output=Path(os.getenv('PCB_OUT','dense13_answers.jsonl'))
    done=set(json.loads(s)['hash'] for s in output.read_text(encoding='utf8').splitlines()) if output.exists() else set()
    todo=[p for p in data.items() if p[0] not in done]
    print("pending",len(todo),"cached",len(done),flush=True)
    t=time.monotonic();count=0;tokens=0;invalid=0
    with output.open('a',encoding='utf8',buffering=1) as out,cf.ThreadPoolExecutor(int(os.getenv('JOBS','6'))) as pool:
        for batch0 in range(0,len(todo),64):
            if Path("dense13.pause").exists():break
            for res in pool.map(invoke,todo[batch0:batch0+64]):
                tokens+=res['n'];count+=1
                invalid+=int(res['answer'] not in list("ABCDE"))
                out.write(json.dumps(res,ensure_ascii=False)+'\n')
                if count%64==0 or count<=3 or count==len(todo):
                    elapsed=time.monotonic()-t
                    print(time.strftime('%H:%M:%S'),count+len(done),'/',len(data),round(elapsed,2),'s',round(tokens/elapsed,1),'input t/s','invalid',invalid,'last',repr(res['answer'])[:25],flush=True)
    if count==len(todo):
        Path(output.stem+'_run.json').write_text(json.dumps(dict(n=count,elapsed=time.monotonic()-t,input_tokens=tokens,invalid=invalid,concurrency=int(os.getenv('JOBS','6'))),indent=2))
        if os.getenv('AUTOSTOP')=='1':Path('dense.stop').touch()
if __name__=='__main__':main()
