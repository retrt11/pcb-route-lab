"""Second task-specific Qwen suffix for interpreting the user's PCB instructions."""
from train import *
from instruction_data import read,labels_intent,DATA
from instruction import TOKENS_INTENT
from export_pack import file_sha
from datetime import datetime
from experience import MEMORY
OUT=WORK/"results"/"instructions"
def train_intent(device="cuda"):
    torch.set_num_threads(4)
    if (OUT/"lock.json").is_file():raise RuntimeError("Selection has already been frozen")
    OUT.mkdir(exist_ok=True,parents=True)
    data=(states("intent_train"),torch.tensor(labels_intent("train")),states("intent_valid"),torch.tensor(labels_intent("valid")))
    summaries={}
    for name,lr,hlr,dp in [('head',0,.00058,.00),('norm',.00023,.00063,.02),
                ('mixer',.000064,.0005,.0),('down',.000085,.00045,.0),('regularized',.000048,.0005,.085)]:
        mode="mixer" if name=="regularized" else name
        tag="intent_"+name
        val=fit(tag,data,device,mode,lr=lr,head_lr=hlr,batch=96,epochs=110,patience=12,seed=351218,dropout=dp,tokens=TOKENS_INTENT)
        summaries[tag]=dict(epoch=val['best_epoch'],base=val["setup"]["base"],best=val["best"],s8=val["quantized"],stop=val["stop"],keys=val["setup"]["keys"])
    best=min(summaries,key=lambda k:summaries[k]["best"]["nll"])
    p=WORK/"results"/"checkpoints"/best/"weights.safetensors"
    target=OUT/"PCB-instruction.safetensors"
    import shutil
    shutil.copyfile(p,target)
    src=read("manifest.json")
    assert src['memory']==file_sha(MEMORY)
    assert all(file_sha(DATA/k)==h for k,h in src['hash'].items())
    record=dict(time=datetime.now().astimezone().isoformat(),selection=best,candidates=summaries,
        checksum=file_sha(target),dataset=file_sha(DATA/"manifest.json"),
        inference="Apply selected floating-point output/mixer tensors in memory on the same Strata R39 states. Only the five valid policy tokens compete. Never use labels or DRC to repair intent.")
    (OUT/"lock.json").write_text(json.dumps(record,indent=2),encoding='utf8')
    print("selected",best,summaries[best],flush=True)
if __name__=="__main__":
    train_intent(sys.argv[1] if len(sys.argv)>1 else "cuda")
