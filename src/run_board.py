"""Route one user-specified eight-channel PCB from JSON. Distinct from repair.py's general KiCad file input."""
from pathlib import Path
import json,argparse,sys,re,uuid
from datetime import datetime
from bench import LETTERS
from board import layout
from kicad import write_board,check_drc
from strata_run import WORK
from local_predict import infer
from policy_router import EDITABLE
from experience import Experience,normalize
from instruction import plan
from dispatch import dispatch, MODES
import numpy as np
def check_spec(b):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,30}',b["id"]):raise ValueError("板号用 1–30 个字母、数字、减号或下划线")
    if set(b)-{"id","fields","project","instructions","default","mode"}:raise ValueError("发现不支持的顶层字段")
    if not isinstance(b["fields"],list) or len(b["fields"])!=16:raise ValueError("应有 8 路信号，各 2 个障碍区")
    for r in b["fields"]:
        if not (len(r)==4 and all(isinstance(x,str) for x in r) and len(set(map(len,r)))==1 and len(r[0]) in (6,8) and set(''.join(r))<=set("X.o")):
            raise ValueError("障碍区应为四行六或八列，只使用 X . o")
    if b.get("mode","route") not in ("route","instruction"):raise ValueError("mode 应为 route 或 instruction")
    if b.get("mode","route")=="route" and any(k in b for k in ("project","instructions","default")):raise ValueError("请使用 instruction 模式读取要求")
    if not isinstance(b.get('instructions',{}),dict) or set(b.get('instructions',{}))-{f"SIG{i+1}" for i in range(8)}:raise ValueError("网络应为 SIG1 到 SIG8")
def operation(b,lib,mode,base=False,views=4,reserve=None,force=False,dispatch_mode="auto"):
    check_spec(b)
    if b.get("mode","route")=="route":
        if dispatch_mode == "rules":
            if base:
                raise ValueError("纯规则模式与 --base 不能同时使用")
            legal = [[i for i,line in enumerate(g) if "X" not in line] for g in b["fields"]]
            if any(len(indices) != 1 for indices in legal):
                return dict(mode="route",version="rules",commands=None,
                            reason="逐行扫描只处理每个窗口恰有一行合法的模板"), None
            p = [indices[0] for indices in legal]
            return dict(mode="route",version="rules",commands=''.join(LETTERS[k] for k in p)),layout(b,p)
        rows,_=infer(b["fields"],base=base,views=views,reserve=reserve,force=force)
        p=rows.argmax(1).tolist()
        return dict(mode="route",views=views,version="base" if base else "tuned",commands=''.join(LETTERS[k] for k in p)),layout(b,p)
    if base:raise ValueError("基线对比请使用 route 模式或 test_router.py")
    rows=[]
    for i in range(8):
        net=f"SIG{i+1}"
        spec=b.get('instructions',{}).get(net,b.get("default"))
        if isinstance(spec,str):spec={"text":spec}
        if not isinstance(spec,dict) or set(spec)-{'text','project','ban_left','ban_right'}:raise ValueError(f"请给 {net} 写明本次要求")
        project=spec.get("project",b.get("project","未归档"))
        text=spec["text"]
        if not all(isinstance(q,str) and 0<len(q.strip())<=240 and '<|' not in q for q in (project,text)):raise ValueError("项目或指令格式有误")
        e=lib.lookup(project,mode)
        if e["note"] and ('<|' in e["note"] or len(e["note"])>300):raise ValueError("卡片过长或含保留符号")
        ban=[sorted({LETTERS.index(c) for c in spec.get(k,[])}) for k in ('ban_left','ban_right')]
        rows.append(dict(net=net,query=project,text=text,retrieval=e,ban=ban))
    demand=dispatch(rows,lib,dispatch_mode,reserve=reserve,force=force)
    commands=[];widths=[]
    for i,rec in enumerate(rows):
        verdict=rec["decision"]
        intent=verdict["action"]
        out=plan(b['fields'][2*i:2*i+2],intent,np.zeros((2,4)),rec['text'],row_ban=rec["ban"])
        if verdict.get('reason'):out=dict(status="hold",reason=verdict['reason'])
        rec["execution"]=out
        if out["status"]=="route":
            commands+=out['rows'];widths.append(out['width_mm'])
    res=dict(mode="instruction",demand=demand,lookup=mode,version=lib.rev,library_sha256=lib.digest,decisions=rows,commands="".join(LETTERS[j] for j in commands) if len(commands)==16 else None)
    return res,layout(b,commands,widths) if len(commands)==16 else None
def main():
    p=argparse.ArgumentParser(description="八通道模板布线，可选中文指令和项目经验。")
    p.add_argument('board',type=Path);p.add_argument('--memory',type=Path,default=EDITABLE)
    p.add_argument('--dispatch', choices=MODES, default='auto',
                   help='auto 仅对未识别的指令调用模型，eager 全量推理，rules 仅用规则')
    p.add_argument('--lookup',choices=['ngram','raw','exact'],default="ngram")
    p.add_argument('--views',type=int,choices=[1,4],default=4);p.add_argument('--base',action="store_true")
    p.add_argument('--reserve',type=int,default=None);p.add_argument('--fresh',action="store_true")
    p.add_argument('--out',type=Path,default=WORK/"results"/"custom")
    a=p.parse_args()
    b=json.loads(a.board.read_text(encoding='utf-8-sig'))
    res,g=operation(b,Experience(a.memory),a.lookup,a.base,a.views,a.reserve,a.fresh,a.dispatch)
    dest=a.out/(b["id"]+"_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"));dest.mkdir(parents=True)
    if g is None:res.update(status="hold")
    else:
        path=write_board(g,dest/"candidate.kicad_pcb");drc=check_drc(path,save=True)
        ck=g.checks()
        ok=ck["valid"] and not drc["errors"] and not drc["unconnected"]
        res.update(status="passed" if ok else "diagnostic",file=str(path),drc=drc,geometry=ck)
    (dest/"report.json").write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding="utf8")
    for v in res.get("decisions",[]):print(v["net"],v["preference"],v["retrieval"]["matched"],v["execution"])
    if "demand" in res:print(res["demand"])
    if "reason" in res:print(res["reason"])
    print(res['status'],res.get('drc',{}),str(dest))
if __name__=="__main__":main()
