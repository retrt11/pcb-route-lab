"""Independent Strata client. One greedy token, no vocabulary mask. Only token IDs enter the engine."""
from pathlib import Path
import sys,json,os,subprocess as sp,time,hashlib
from tokenizers import Tokenizer
rt=Path(os.getenv("FLASH_STRATA","flash_runtime")).resolve()
g1=next(Path("flash/IQ2_XS").glob("*00001-of-00002.gguf")).resolve()
g2=next(Path("flash/IQ2_XS").glob("*00002-of-00002.gguf")).resolve()
pack=Path("flash_pack").resolve()
tok=Tokenizer.from_file(os.getenv("QWEN_TOKENIZER","tok/tokenizer.json"))
args=[str(rt/"strata.exe"),"--pack",str(pack),"--native",str(g1),"--ple-gguf",str(g2),"--ple-io","direct","--kv","fp16","--max-context","512","--spec","2","--prefill","256","--prompt-cache","0","--pool-workers","10","--expert-cache","auto","--expert-cache-per-layer","--expert-profile",str(Path(os.getenv("STRATA_PROFILE","../runtime/data/expert-profile.bin")).resolve()),"--adapt-every","0","--vram-reserve-mib",os.getenv("FLASH_RESERVE","2800"),"--resident-experts","--serve"]
if os.getenv("FLASH_SIMPLE"):args=[x if x!='--resident-experts' else '--mmap-experts' for x in args]

def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def ask(p,h,ids):
    t=time.monotonic()
    p.stdin.write("GEN 1 "+','.join(map(str,ids))+"\n")
    p.stdin.flush();out=[];summary=''
    while True:
        msg=p.stdout.readline()
        if not msg:raise RuntimeError("Strata stopped")
        msg=msg.strip()
        if msg.startswith("T "):out.append(int(msg.split()[1]))
        elif msg.startswith("DONE "):summary=msg;break
        elif msg.startswith('ERR'):raise RuntimeError(msg[:180])
    if len(out)!=1 or 'nonfinite' in summary:raise RuntimeError((h,summary,out))
    s=summary.split()
    return dict(hash=h,answer=tok.decode(out,skip_special_tokens=False),token=out[0],n=len(ids),elapsed=time.monotonic()-t,prompt_ms=float(s[3]),reused=int(s[8]) if len(s)>8 else 0)
def main():
    protocol=json.loads(Path('protocol.json').read_text())
    raw=Path('queries.json').read_text(encoding='utf8')
    assert hashlib.sha256(raw.encode()).hexdigest()==protocol["queries_sha256"]
    data=json.loads(raw)
    if os.getenv('PAIRED_144')=='1':
        data=dict(list(data.items())[:264])
    out=Path(os.environ.get('FLASH_OUT','flash_answers.jsonl'))
    done={json.loads(s)["hash"] for s in out.read_text(encoding='utf8').splitlines()} if out.exists() else set()
    total=0;ntoks=0;invalid=0
    with open('flash_server.log','ab',buffering=0) as err:
        start=time.monotonic()
        p=sp.Popen(args,stdout=sp.PIPE,stdin=sp.PIPE,stderr=err,encoding='utf8',errors='replace',bufsize=1,creationflags=sp.CREATE_NO_WINDOW)
        Path('flash.pid').write_text(str(p.pid));log("loading",p.pid)
        try:
            while True:
                l=p.stdout.readline()
                if not l:raise RuntimeError(('Engine stopped',p.poll()))
                if l.startswith('READY'):break
                if l.startswith('ERR'):raise RuntimeError(l)
            log('READY',round(time.monotonic()-start,2))
            warm=tok.encode("<|im_start|>user\n请只回答字母C。<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n",add_special_tokens=False).ids
            log('warm',ask(p,'warm',warm))
            start=time.monotonic()
            with out.open('a',encoding='utf8',buffering=1) as f:
                for h,ids in data.items():
                    if h in done:continue
                    if Path('flash.stop').exists():break
                    q=ask(p,h,ids)
                    f.write(json.dumps(q,ensure_ascii=False)+'\n');ntoks+=len(ids);total+=1
                    invalid+=int(q["answer"] not in list('ABCDE'))
                    if total<=3 or total%24==0 or total+len(done)==len(data):
                        elapsed=time.monotonic()-start
                        log(total+len(done),"/",len(data),round(elapsed,2),"s",round(ntoks/elapsed,2),"input t/s","invalid",invalid,'last',repr(q["answer"])[:24])
                    if total>=int(os.environ.get("FLASH_N",'5000')):break
            Path(out.stem+"_run.json").write_text(json.dumps(dict(n=total,elapsed=time.monotonic()-start,input_tokens=ntoks,invalid=invalid,concurrency=1),indent=2))
        finally:
            if p.poll() is None:
                try:p.stdin.write("QUIT\n");p.stdin.flush();p.wait(15)
                except Exception:p.terminate();p.wait(15)
if __name__=='__main__':main()
