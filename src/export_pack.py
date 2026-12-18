"""Export only the trained tensors into a separate executable Strata pack, and verify all sections."""
import os,sys,struct,json,hashlib,time
from pathlib import Path
import numpy as np
from qwen_tail import MODEL,ROOT,WORK,Tail,MAP,Strata,s8_pack,s8_roundtrip,torch
from safetensors import safe_open
from safetensors.torch import load_file
PACK=ROOT/"model"/"Qwen4-35B-A3B-PCB.strata"
BASE_SHA="8f2ee55fe78b42653909e2d21caa8a120e7e9cf055b4af30506b2beca1340be7"
def file_sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def patched(checkpoint,target=PACK):
    assert MODEL.resolve()!=target.resolve()
    if target.exists():raise FileExistsError("An exported model exists, choose a new filename.")
    with safe_open(str(checkpoint),framework="pt",device="cpu") as f:
        tokens=json.loads(f.metadata()["tokens"])
    assert tokens==sorted(tokens) and len(set(tokens))==len(tokens)
    tensors=load_file(str(checkpoint))
    s=Strata(str(MODEL))
    sec=s.sec.copy()
    header=s.mm[:16384]
    changes=[]
    for k,key in MAP.items():
        if key not in tensors:continue
        v=tensors[key].detach().numpy()
        assert np.isfinite(v).all()
        t=s.tensors[key]
        start=t["offset"]+sec[1][0]
        assert t["format"]==("F32" if k=="norm" else "S8_K")
        if k=="head":
            assert v.shape==(len(tokens),t["shape"][1])
            rowbytes=t["bytes"]//t["shape"][0]
            for val,tok in zip(v,tokens):
                assert 0<=tok<t['shape'][0]
                blob=s8_pack(val)
                assert len(blob)==rowbytes
                changes.append((start+rowbytes*tok,blob,key+f"[{tok}]"))
        else:
            assert list(v.shape)==t["shape"]
            b=v.astype("<f4").tobytes() if k=="norm" else s8_pack(v)
            assert len(b)==t["bytes"]
            changes.append((start,b,key))
    changes.sort()
    assert all(a+len(v)<=b for (a,v,_),(b,_,_) in zip(changes,changes[1:]))
    assert changes[0][0]>=sec[1][0] and changes[-1][0]+len(changes[-1][1])<=sum(sec[1])
    s.e8p=None;s.mm.close();s.f.close()
    # Stream the original exactly once. Recompute the trunk's SHA256, preserve every other section.
    tmp=target.with_suffix(".writing")
    start=time.monotonic()
    orig=hashlib.sha256()
    trunk=hashlib.sha256()
    with open(MODEL,"rb") as src, open(tmp,"wb") as dest:
        offset=0
        while piece:=src.read(16*1024**2):
            orig.update(piece)
            end=offset+len(piece)
            if end>sec[1][0] and offset<sum(sec[1]):
                buf=bytearray(piece)
                for location,data,label in changes:
                    first=max(offset,location);last=min(end,location+len(data))
                    if last>first:
                        buf[first-offset:last-offset]=data[first-location:last-location]
                trunk.update(memoryview(buf)[max(0,sec[1][0]-offset):min(len(buf),sum(sec[1])-offset)])
                dest.write(buf)
            else:dest.write(piece)
            offset=end
        assert orig.hexdigest()==BASE_SHA,orig.hexdigest()
        assert tmp.stat().st_size in (0,MODEL.stat().st_size) or dest.tell()==MODEL.stat().st_size
        dest.seek(0x20+64+16)
        dest.write(trunk.digest())
    assert tmp.stat().st_size==MODEL.stat().st_size
    print(time.strftime("%T"),"new trunk",trunk.hexdigest(),"stored",flush=True)
    # Section contents are aligned but the order is not physical order in the file.
    full=hashlib.sha256()
    integrity=[]
    with open(tmp,"rb") as f:
        h=f.read(16384);full.update(h)
        for i,(off,count) in sorted(enumerate(sec),key=lambda t:t[1][0]):
            assert f.tell()<=off
            if off>f.tell():full.update(f.read(off-f.tell()))
            digest=hashlib.sha256()
            n=count
            while n:
                piece=f.read(min(n,16*1024**2));assert piece
                n-=len(piece);digest.update(piece);full.update(piece)
            expected=h[0x20+i*64+16:0x20+i*64+48]
            assert digest.digest()==expected,(i,digest.hexdigest(),expected.hex())
            integrity.append(dict(section=i,sha256=digest.hexdigest(),bytes=count))
        assert f.tell()==tmp.stat().st_size
    ref=Tail(tmp,tokens)
    for k,key in MAP.items():
        if key in tensors:
            vals=tensors[key].numpy()
            exp=s8_roundtrip(vals) if k!='norm' else vals
            assert np.array_equal(exp,getattr(ref,k).detach().numpy()),key
    tmp.rename(target)
    result=dict(base_hash=orig.hexdigest(),pack_hash=full.hexdigest(),pack_file=target.name,
      checkpoint=checkpoint.name,checkpoint_sha256=file_sha(checkpoint),tokens=tokens,sections=integrity,
      changed=[dict(offset=off,nbytes=len(buf),tensor=key) for off,buf,key in changes],
      elapsed=time.monotonic()-start)
    target.with_suffix(".integrity.json").write_text(json.dumps(result,indent=2),encoding='utf8')
    print(time.strftime("%T"),"verified",target,full.hexdigest(),flush=True)
    return result
if __name__=="__main__":patched(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else PACK)
