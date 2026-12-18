"""Qwen4-35B-A3B-Strata v2: trainable final hyper-connection mixer plus selected LM head rows.
The R39 tensors are the output of Strata's complete 40-layer trunk, with no labels in its inputs.
Ref: Niko1221/Strata engine/src/q4lite/{q4_hc.cu,q4_engine.cu} and tools/qwen4_strata_reader.py.
"""
import sys,os,hashlib,json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from strata_run import ROOT,MODEL,T,WORK
sys.path.insert(0,str(ROOT/"runtime"/"tools"))
from qwen4_strata_reader import Strata,fwht128_cols,decode_sk
MIX="model.language_model.hyper_connection_mixer."
MAP={'norm':MIX+'hc_norm.weight','down':MIX+'input_mix_weight_down.weight','up':MIX+'input_mix_weight_up.weight','head':'lm_head.weight'}
MASK=[32,33,34,35]
def hadamard_matrix():
    h=np.ones((1,1),dtype=np.float32)
    for _ in range(7):h=np.block([[h,h],[h,-h]])
    return torch.from_numpy(h*(1./np.sqrt(np.float32(128))))
def rot(x,h):
    return (x.reshape(-1,128)@h).reshape(x.shape)
def s8_pack(matrix):
    x=np.ascontiguousarray(matrix,dtype=np.float32).reshape(-1,4,64)
    local=np.max(np.abs(x),axis=-1)/127.
    D=np.maximum(local.max(axis=1),1.e-7).astype('<f2')
    u=np.clip(np.rint(255*local/D.astype('f')[:,None]),1,255).astype('u1')
    eff=(D.astype('f')[:,None]*(u.astype('f')/255.))[:,:,None]
    q=np.rint(x/eff).clip(-127,127).astype('i1')
    return np.hstack([D.view('u1').reshape(-1,2),u,q.view('u1').reshape(-1,256)]).tobytes()
def s8_roundtrip(matrix):
    return decode_sk(s8_pack(matrix),"S8_K").reshape(matrix.shape)
class Tail(nn.Module):
    def __init__(self,model=MODEL,tokens=MASK):
        super().__init__()
        s=Strata(str(model))
        self.eps=s.manifest["config"]["text_config"]["rms_norm_eps"]
        self.tokens=list(map(int,tokens))
        for name,key in MAP.items():
            assert s.tensors[key]["format"]==("F32" if name=="norm" else "S8_K")
            W=s.get(key) if name!="head" else s.get_rows(key,tokens)
            self.register_parameter(name,nn.Parameter(torch.from_numpy(W.copy())))
        self.register_buffer("H",hadamard_matrix(),persistent=False)
        s.e8p=None
        s.mm.close();s.f.close()
    def normalize(self,h):
        h=h.view(-1,4,2048)
        return (h * torch.rsqrt(h.square().mean(-1,keepdim=True)+self.eps)).view(-1,8192)
    def mix(self,hn):
        x=hn*(1+self.norm)
        low=F.silu(F.linear(rot(x,self.H),self.down)*.25)
        gate=F.linear(rot(low,self.H),self.up).sigmoid()
        return rot((gate*x).view(-1,4,2048).mean(1),self.H)
    def forward(self,hn):
        return F.linear(self.mix(hn),self.head)
    @torch.no_grad()
    def requantize(self,keys=("down","up","head")):
        for name in keys:
            if name=="norm":continue
            w=getattr(self,name)
            w.copy_(torch.from_numpy(s8_roundtrip(w.detach().cpu().numpy())))
def reload_check():
    torch.set_num_threads(4)
    scores=np.load(WORK/"data"/"smoke.npz")
    hidden=np.load(WORK/"data"/"smoke_hidden.npz")["states"]
    vocab=sorted(set(scores["ids"].flatten().tolist()+MASK))
    tail=Tail(tokens=vocab).eval()
    with torch.no_grad():
        hn=tail.normalize(torch.from_numpy(hidden))
        logits=tail(hn).cpu().numpy()
        top=np.array(vocab)[logits.argmax(1)]
        for j in [0,1,2]:
            print(j,'native',[(T.decode([int(x)]),float(round(float(y),3))) for x,y in zip(scores['ids'][j,:5],scores['logits'][j,:5])])
            print(j,'replay',[(T.decode([int(vocab[x])]),float(round(float(logits[j,x]),3))) for x in np.argsort(-logits[j])[:5]])
            print(j,'masked',logits[j,[vocab.index(t) for t in MASK]])
        pos=np.array([[vocab.index(i) for i in rr] for rr in scores["ids"]])
        gap=np.take_along_axis(logits,pos,axis=-1)-scores["logits"]
        print("top1 match",np.mean(top==scores["ids"][:,0]),"mean abs gap",np.abs(gap).mean(),"max abs gap",np.abs(gap).max())
        print("two-step hidden error",np.max(np.abs(scores['states'][:3]-hidden[3:6])))
        print("R39 range:",hidden.min(),hidden.max(),"std",hidden.std())
        print("self check Hadamard",np.abs(rot(hn,tail.H).numpy()-fwht128_cols(hn.numpy())).max())
        assert np.abs(gap).mean()<.6 and np.mean(top==scores["ids"][:,0])>=.8
if __name__=="__main__":reload_check()
