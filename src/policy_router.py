"""Separate the choice to consult the project from the actual default action stored in each card."""
from pathlib import Path
import json,sys,hashlib,shutil,datetime
from experience import Experience,MEMORY
from instruction import POLICY,MEANING,TOKENS_INTENT,T
from strata_run import WORK
from local_predict import small_sha
NAMES=["northmost","southmost","avoid_rear_pads","minimum_length"]
ROUTE=POLICY+"R"
TOKENS=TOKENS_INTENT+[49]
OUT=WORK/"results"/"instructions"
EDITABLE=WORK/"examples"/"experience.json"
WEIGHT=OUT/"PCB-router.safetensors"
def create_template():
    # These are project preferences extracted once by a human-readable editorial rule.
    # No board, signal name, question, layout or answer key appears in this table.
    cards=json.loads(MEMORY.read_text(encoding="utf8"))
    typed={
      "northmost":["云帆采样底板","远山串口板","清川母板","银杉光电采集模块","澄江传感器接口板"],
      "southmost":["溪谷接口卡","白鹭采集卡","织星插件","天鹅微电流检测板","苍穹照明控制模块"],
      "avoid_rear_pads":["暮光转接板","春潮测试板","青芒板卡","风铃工装转接模块","鹿鸣探针校准模块"],
      "minimum_length":["秋实扩展卡","红杉驱动卡","石英背板","星海串行扩展模块","绿洲通信隔离底板"]}
    for r in cards["rules"]:
        field,=[k for k,v in typed.items() if r["name"] in v]
        r["preference"]=field
    cards.update(revision="2026.12-typed.1",supported=dict(zip(NAMES,MEANING[:4])))
    EDITABLE.parent.mkdir(exist_ok=True)
    if not EDITABLE.exists():EDITABLE.write_text(json.dumps(cards,indent=2,ensure_ascii=False),encoding='utf8')
    frozen=OUT/"typed_snapshot.json"
    if not frozen.is_file():shutil.copyfile(EDITABLE,frozen)
def get_preference(lib,hit):
    rule=next((r for r in lib.rules if r['id']==hit.get('matched')),None)
    pref=rule.get("preference") if rule else None
    return POLICY[NAMES.index(pref)] if pref in NAMES else "E"
def resolve(label,lib,hit):
    if label=="R":return get_preference(lib,hit)
    if label in POLICY and len(label)==1:return label
    return "E"
def train_router():
    from train import fit,states,torch
    from instruction_data import read
    create_template()
    if (OUT/"router_lock.json").exists():raise FileExistsError("Router selection already frozen")
    torch.set_num_threads(6)
    def cls(s):return torch.tensor([ROUTE.index(q["category"]) for q in read(s+".json")])
    data=(states("intent_train"),cls("train"),states("intent_valid"),cls("valid"))
    summary={}
    for name,mode,lr,hlr,dp in [("route_head","head",0,.00072,0.),("route_mixer","mixer",.000062,.00062,.06)]:
        v=fit(name,data,"cpu",mode,lr=lr,head_lr=hlr,dropout=dp,epochs=50,patience=8,seed=351219,batch=128,tokens=TOKENS)
        summary[name]=dict(best=v["best"],epoch=v["best_epoch"],stop=v["stop"])
    best=min(summary,key=lambda s:summary[s]["best"]["nll"])
    shutil.copyfile(WORK/"results"/"checkpoints"/best/"weights.safetensors",WEIGHT)
    lock=dict(time=datetime.datetime.now().astimezone().isoformat(),selected=best,summary=summary,sha256=small_sha(WEIGHT),table=small_sha(OUT/"typed_snapshot.json"),
              contract="First 16 test boards inspected to diagnose default-action errors. Last 16 boards are the independent check for this revision. Reuse the original train/validation prompts. Six output codes, R means consult the project field. No feedback from DRC.")
    (OUT/"router_lock.json").write_text(json.dumps(lock,indent=2),encoding="utf8")
    print(lock)
def router_logits(x):
    from train import Tail,torch,restore
    import numpy as np
    torch.set_num_threads(4)
    lock=json.loads((OUT/"router_lock.json").read_text())
    if lock['sha256']!=small_sha(WEIGHT):raise ValueError("Router checkpoint mismatch")
    model=restore(Tail(tokens=TOKENS),WEIGHT)
    with torch.no_grad():
        return np.vstack([model(model.normalize(y)).numpy() for y in torch.from_numpy(x).split(256)])
if __name__=="__main__":train_router()
