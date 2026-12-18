"""Local Strata inference. No server ports. Prompts contain no correct labels."""
from pathlib import Path
from functools import cached_property
import sys,os,json,time,subprocess
import numpy as np
from paths import WORK, ROOT
MODEL=ROOT/"model"/"Qwen4-35B-A3B-Balanced.strata"
PLE=MODEL.with_name("Qwen4-35B-A3B-PLE-Q4.gguf")
ENGINE=Path(os.getenv("STRATA_ENGINE",ROOT/"runtime31"/"strata-q4-lite.exe"))
class LazyTokenizer:
    @cached_property
    def backend(self):
        from tokenizers import Tokenizer
        tok = MODEL.parent/"tokenizer"/"tokenizer.json"
        if not tok.is_file():
            raise FileNotFoundError(f"Missing {tok}. See docs/SETUP.md or use --backend rules.")
        value = Tokenizer.from_file(str(tok))
        if any(value.encode(k).ids != [ord(k)-33] for k in "ABCDER"):
            raise ValueError("Unexpected Qwen tokenizer")
        return value
    def __getattr__(self, key):
        return getattr(self.backend, key)
T=LazyTokenizer()

def encode(task):
    text=("<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n"
          "<|im_start|>user\n"+task+"<|im_end|>\n<|im_start|>assistant\n<think></think>")
    return T.encode(text).ids
def cmd(model=MODEL,chunk=128,reserve=1450):
    return [str(ENGINE),"--model",str(model),"--ple-gguf",str(PLE),"--max-tokens",str(chunk),
            "--max-ctx","1024","--vram-reserve",str(reserve),"--ple-io","ram","--kv","fp16","--embed-host","on","--top","32"]
def arr(file):
    with open(file,"rb") as f:
        r,k=np.fromfile(f,dtype="<i4",count=2)
        idx=np.fromfile(f,dtype="<i4",count=r*k).reshape(r,k)
        logits=np.fromfile(f,dtype="<f4",count=r*k).reshape(r,k)
        lse=np.fromfile(f,dtype="<f4",count=r)
        return idx,logits,lse
def extract(name,seqs,*,mode="hidden",model=MODEL,chunk=128,reserve=1450,wait=False):
    (WORK/"logs").mkdir(exist_ok=True)
    d=ROOT/"captures"/name
    d.mkdir(parents=True,exist_ok=True)
    infile=d/"requests.jsonl"
    assert len(seqs)>0
    with open(infile,"w",encoding="ascii") as f:
        for j,ids in enumerate(seqs):
            # --jobs always exports the R39 residual of the last input id, and optionally logits
            # of the preceding id. No label appended to prompts, use 0 as a discarded sentinel for scores.
            rows=int(mode=="score")
            assert 1<len(ids)<1000
            f.write(json.dumps(dict(id=f"r{j:06}",full_ids=ids+[0]*rows,cont_offset=len(ids)-1,rows=rows))+"\n")
    while wait and not (model.is_file() and PLE.is_file()): time.sleep(1)
    command=cmd(model,chunk,reserve)+["--jobs",str(infile),"--out",str(d)]
    print(time.strftime("%Y-%m-%d %H:%M:%S"),name,mode,len(seqs),sum(map(len,seqs)),command,flush=True)
    start=time.monotonic()
    with open(WORK/"logs"/(name+".log"),"wb") as log:
        p=subprocess.run(command,cwd=ENGINE.parent,stdout=log,stderr=subprocess.STDOUT)
    elapsed=time.monotonic()-start
    if p.returncode!=0:raise RuntimeError((name,p.returncode))
    rc=np.array([np.fromfile(d/f"r{j:06}.R39.f32",dtype="<f4") for j in range(len(seqs))])
    assert rc.shape==(len(seqs),8192) and np.isfinite(rc).all()
    data=dict(states=rc)
    if mode=="score":
        al=[arr(d/f"r{j:06}.tf.bin") for j in range(len(seqs))]
        data.update(ids=np.vstack([m[0] for m in al]),logits=np.vstack([m[1] for m in al]),lse=np.concatenate([m[2] for m in al]))
        print("first predictions",[(T.decode([int(k)]),round(float(v),3)) for k,v in zip(data['ids'][0,:8],data['logits'][0,:8])],flush=True)
    np.savez(WORK/"data"/(name+".npz"),**data)
    meta=dict(model=str(model),mode=mode,seconds=elapsed,n=len(seqs),tokens=sum(map(len,seqs)),command=command)
    (WORK/"logs"/(name+".json")).write_text(json.dumps(meta,indent=2),encoding="utf8")
    print(time.strftime("%Y-%m-%d %H:%M:%S"),name,"OK",elapsed,"sec",flush=True)
    return data
def smoke():
    a=encode("What is the name of the capital of France? Give only the city name.")
    b=encode("PCB F.Cu. X=ground via (blocked), o=back pad (allowed), .=empty. Pick a row that clears all vias. Output only its letter.\nA:..Xo.\nB:o....\nC:.X...\nD:o..X.")
    c=encode("Return the letter D only.")
    seq=[a,b,c,a+[0],b+[0],c+[0]]+[b]*12
    extract("smoke",seq,mode="score",wait=True)
    extract("smoke_hidden",seq,mode="hidden")
if __name__=="__main__": smoke()
