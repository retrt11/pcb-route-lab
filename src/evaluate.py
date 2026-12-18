"""Freeze the validation-only selection. Score held-out boards without rerouting."""
from train import *
from views import combo
from bench import boards,LETTERS,fields
from metrics import metrics,compare
from export_pack import PACK,file_sha
from strata_run import ROOT,MODEL
from datetime import datetime
RES=WORK/"results"
TS={"valid":"validation","test":"eval","wide":"wide"}
def select():
    candidates={}
    for d in sorted((RES/"checkpoints").glob("final_4_*")):
        j=json.loads((d/"run.json").read_text())
        assert j['setup']['n_train']==6144 and j['setup']['n_valid']==384
        candidates[d.name]=j['best']['nll']
    winner=min(candidates,key=candidates.get)
    path=RES/"checkpoints"/winner/"weights.safetensors"
    print("By validation conditional CE:",candidates,winner,flush=True)
    return path,candidates
def all_states(split):
    return torch.cat([states(TS[split]),states(split+"_mirror")])
@torch.no_grad()
def score(m,x):
    m.eval()
    out=torch.cat([m(m.normalize(h.to(m.head.device))).cpu() for h in x.split(384)]).numpy()
    return out.reshape(4,-1,4)
def policies(scores):
    return {"single":scores[0],"four":combo(scores)}
def validate(merged=True):
    torch.set_num_threads(5)
    path,candidates=select()
    model=Tail(PACK) if merged else restore(Tail(),RES/"Qwen4-35B-A3B-PCB.safetensors")
    if not merged:
        chosen=json.loads((path.parent/"run.json").read_text())
        model.requantize(chosen["setup"]["keys"])
    x=all_states('valid');y=labels("valid")
    base=score(Tail(),x)
    tuned=score(model,x)
    vb={k:metrics(a,y) for k,a in policies(base).items()}
    vt={k:metrics(a,y) for k,a in policies(tuned).items()}
    best="four" if vt["four"]["nll"]<vt["single"]["nll"] and vt["four"]["board"]>=vt["single"]["board"] else "single"
    print('base',vb,'tuned',vt,'selection',best,flush=True)
    record=dict(selected=best,checkpoint=path.parent.name,candidates=candidates,base=vb,tuned=vt,
        boards_sha256=file_sha(WORK/"data"/"boards.jsonl"),tensors_sha256=file_sha(RES/"Qwen4-35B-A3B-PCB.safetensors"),
        symmetry_sha256=file_sha(WORK/"data"/"symmetry_protocol.json"),protocol_sha256=file_sha(WORK/"data"/"protocol.json"))
    p=RES/"selection.json"
    if p.exists():
        assert record==json.loads(p.read_text(encoding='utf8'))['record'],"Selection already locked"
    else:
        p.write_text(json.dumps(dict(time=datetime.now().astimezone().isoformat(),record=record),indent=2),encoding='utf8')
    np.savez(RES/"valid_scores.npz",base=base,tuned=tuned,y=y)
    return record
def evaluate(splits=("test","wide")):
    torch.set_num_threads(5)
    record=json.loads((RES/"selection.json").read_text())["record"]
    assert file_sha(WORK/"data"/"boards.jsonl")==record['boards_sha256']
    assert file_sha(RES/"Qwen4-35B-A3B-PCB.safetensors")==record["tensors_sha256"]
    assert json.loads(PACK.with_suffix('.integrity.json').read_text())['checkpoint_sha256']==record['tensors_sha256']
    base_model=Tail();trained_model=Tail(PACK)
    for s in splits:
        x=all_states(s)
        bl=score(base_model,x);ft=score(trained_model,x)
        bp=policies(bl);fp=policies(ft)
        # Freeze the commands, only then load labels for evaluation.
        compiled={k:np.stack([bp[k].argmax(1),fp[k].argmax(1)],axis=1).reshape(-1,16,2) for k in bp}
        y=labels(s)
        np.savez(RES/f"{s}_scores.npz",base=bl,tuned=ft,y=y)
        out={}
        for k in bp:
            summary=dict(base=metrics(bp[k],y),tuned=metrics(fp[k],y),paired=compare(bp[k],fp[k],y))
            out[k]=summary
            print(s,k,summary,flush=True)
            lines=[]
            for b,m in zip(boards(s),compiled[k]):
                lines.append(dict(id=b["id"],base="".join(LETTERS[i] for i in m[:,0]),tuned="".join(LETTERS[i] for i in m[:,1])))
            (RES/f"{s}_{k}_commands.json").write_text(json.dumps(lines,indent=2),encoding="utf8")
        (RES/f"{s}_metrics.json").write_text(json.dumps(out,indent=2),encoding='utf8')
def command_data(split,policy=None):
    chosen=json.loads((RES/"selection.json").read_text())['record']['selected'] if not policy else policy
    return json.loads((RES/f"{split}_{chosen}_commands.json").read_text())
if __name__=="__main__":
    if sys.argv[1]=="lock":validate()
    else:evaluate(sys.argv[1:])
