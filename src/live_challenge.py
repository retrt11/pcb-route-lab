"""A separate prospective check of the deployment path, after the earlier 32 boards."""
from pathlib import Path
import json,time,sys,datetime,random,collections
from strata_run import WORK,ROOT
from experience import Experience
from instruction import request,plan,POLICY
from guard_benchmark import guarded
from policy_router import ROUTE,router_logits,resolve,WEIGHT
from instruction_data import make_board,pattern,read,WIDTHS
from local_predict import small_sha,run_seqs
from intent_eval import physical_check,counts
from board import layout
from kicad import write_board,check_drc
import numpy as np
DIR=WORK/"results"/"challenge"
DATA=WORK/"data"/"challenge"
def save(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
def get(p):return json.loads(p.read_text(encoding="utf8"))
def checksums():
    return {x:small_sha(WORK/"src"/x) for x in ("policy_router.py","experience.py","instruction.py","run_board.py","repair_plan.py")}|{"guard.py":small_sha(WORK/"src"/"guard_benchmark.py"),"trained":small_sha(WEIGHT)}
def prepare():
    # Manual preferences, 8 previously unseen project names. One canonical and three varied forms per card.
    r=[
    ("锦葵光强解调模组","northmost","南面靠近驱动线，默认选通道北端。"),
    ("微雨串口隔离背板","southmost","上侧等下一次改版布屏蔽带，平时靠南。"),
    ("紫藤探头定位板","avoid_rear_pads","板背需要留给压针，铜线不要与探点位置叠在一起。"),
    ("金桂电源采样基板","minimum_length","串行总线路径尽可能短。"),
    ("方舟测距传感模块","northmost","给南端的采样电阻多留空，往上侧摆。"),
    ("南桥声学接收底板","southmost","模拟区在北面，接口线靠下。"),
    ("琥珀校准转接板","avoid_rear_pads","让开背面测量触点的正投影。"),
    ("晨露温度记录模块","minimum_length","转接走线以铜线长度最小为默认。")]
    lib={"schema":1,"revision":"challenge-1","minimum_score":.50,"minimum_lead":.13,
      "rules":[dict(id=f"U{i:02}",name=n,preference=a,note=note) for i,(n,a,note) in enumerate(r)]}
    ph={
    'R':["参考这款板子的旧版设计就行。","照项目卡默认的方式排这一根。","路径没新要求，按资料库记的来吧。","查下这个型号之前怎么定的，继续那么走。","看一下存的布线备注，直接沿用。","我没偏好，你就照手册里写的布。","用型号规则选，不另外指定。","本次保持既有方案。"],
    'A':["尽可能逼近图纸顶端那条边。","把上边的可用通路用起来，位置越高越理想。","麻烦把这两段都挪到靠北的极限位置。","走最上排，下面想留点空间。","把线沿着北缘排过去。","让走廊南端尽量空出来，走北侧。","我的意见是把路径抬高到头。","这次最高的畅通行排在首位。"],
    'B':["在可走范围里，这根请沉到最底下。","只用最南的可走位置。","请尽量接近图纸的下边界。","两处都把信号往南推到头。","不要再贴着北边了，改为最下面。","通道选择以靠低处为先。","选下排，把上部让给散热片。","能否顺着板的南缘走到底？"],
    'C':["不要让信号盖住板背针床的任何一点。","想给另一面测试用的触点留出完整投影区。","背面探测点的位置要让开。","测试区的探针上方不许有这根线。","最关键的是不和底面测点的坐标相交。","尽量把探头对应的那些行空出来。","底面的工装触点，一个都不要压到。","禁止与背面触点的影子叠在一起。"],
    'D':["其他条件照常，铜线能省多少省多少。","能不能按总长最小来优化两处的走法？","线路请连接得尽可能短。","比较所有路线，留总路程最小的。","宁愿挨着背面焊盘，也要最短路径。","从起点连到终点，哪种最省线就选哪种。","路径不要兜圈，两个窗口一起算，长度要压到最低。","按整根信号的长度来，越短越理想。"],
    'E':["审批没下来先别动这条网络。","这根待客户确认，暂时维持原样。","线宽0.08mm，给我靠上跑。","只能用B.Cu，沿最短路径连通。","这段必须同时取最北与最南，两个都是硬约束。","这个网络要和旁边那根做等长匹配。","先搁置，连线方案还要和硬件讨论。","后续要返工，暂缓走线。"]}
    g=random.Random(418749);data=[]
    source=[json.loads(x) for x in (WORK/'data/boards.jsonl').read_text().splitlines()]+read("geometry.json")
    seen={pattern(x) for b in source for x in b['fields']};new=[]
    for j in range(4):
        b=make_board(g,j,seen);b["id"]=f"challenge_{j:02}";new.append(b)
        for i in range(8):
            pi=(i+j)%8;n=r[pi][0];project=[n,n+"改版",n[:2]+"型"+n[2:],n[:-2]+n[-1:]][j]
            ref='ABCD'[pi%4];width,mm=WIDTHS[(i*3+j)%8]
            for name,key in [("default","R"),("override","BADC"[pi%4]),("switch","CDAB"[pi%4]),("hold","E")]:
                k=i if key in 'RE' else (pi//4+2*j+(4 if name=='switch' else 0))%8
                z=ph[key][(k+3*j)%8 if key in 'RE' else k]
                text=f"请用线宽{width}。{z}" if key!="E" else z
                data.append(dict(board=j,channel=i,net=f"SIG{i+1}",project=project,pid=f"U{pi:02}",text=text,
                       group=name,target=ref if key=="R" else key,width_mm=mm))
    for j in range(16):
        data.append(dict(board=j//8,channel=j%8,net=f"SIG{j%8+1}",project=["松鼠控制卡","未归档调试夹具","蓝鲸电流变换器","某新产品"][j%4],pid=None,
                         text=ph["R"][j%8],group="missing",target="E",width_mm=.24))
    if (DATA/"lock.json").exists():raise FileExistsError("Locked")
    save(DATA/"library.json",lib);save(DATA/"requests.json",data);save(DATA/"boards.json",new)
    snap=dict(date=datetime.datetime.now().astimezone().isoformat(),hash=checksums(),data={p.name:small_sha(p) for p in DATA.glob("*.json")},
       design="144 paired, scripted Chinese instructions. Eight new cards, four boards with disjoint geometry, 32 requests per group, 16 additional unknown projects. Model and guards frozen before inference. Same N-gram hits for all. Score action separately from legality. Review all withheld requests.")
    save(DATA/"lock.json",snap)
def run():
    d=get(DATA/"lock.json")
    assert d["hash"]==checksums() and all(small_sha(DATA/k)==v for k,v in d['data'].items())
    questions=get(DATA/"requests.json");lib=Experience(DATA/"library.json")
    req=[request(q['project'],q['net'],q['text'],lib) for q in questions]
    x=run_seqs([r[0] for r in req],reserve=7500)
    lg=router_logits(x)
    p=np.exp(lg-lg.max(1,keepdims=True));p/=p.sum(1,keepdims=True)
    raw=[ROUTE[j] for j in lg.argmax(1)]
    all_preds=[]
    for j,(a,q,(_,e)) in enumerate(zip(raw,questions,req)):
        entry=dict(label=a,probability=float(p[j].max()),project=e["matched"],model=resolve(a,lib,e))
        for name in ("guard","rules"):
            res=guarded(q["text"],a,float(p[j].max()),lib,e,rules_only=name=="rules")
            entry.update({name:res["action"],name+"_source":res["source"]})
        all_preds.append(entry)
    save(DIR/"predictions.json",all_preds)
    geom=get(DATA/"boards.json")
    report={}
    for k in ("model","rules","guard"):
        checked=[]
        for q,ans in zip(questions,all_preds):
            b=geom[q['board']];i=q["channel"]
            r=plan(b['fields'][2*i:2*i+2],ans[k],np.zeros((2,4)),q['text'])
            checked.append(dict(intent=ans[k]==q["target"],ok=physical_check(q,r,b),group=q['group'],answer=r))
        report[k]=dict(actions=counts([o["intent"] for o in checked]),physical=counts([o["ok"] for o in checked]),
                         groups={g:counts([s["intent"] for s in checked if s["group"]==g]) for g in ("default","override","switch","hold","missing")})
        if k=="guard":
            report[k]["sources"]=dict(collections.Counter(q["guard_source"] for q in all_preds))
            report[k]["retrieved"]=counts([q['pid']==a['project'] for q,a in zip(questions,all_preds) if q['group']=='default'])
            board_out=[]
            for group in ("default","override","switch"):
                for j,b in enumerate(geom):
                    q=[o for o,a in zip(checked,questions) if a["board"]==j and a["group"]==group]
                    assert len(q)==8
                    outcome=dict(board=j,group=group,compliant=all(o['ok'] for o in q),submitted=all(o["answer"]["status"]=="route" for o in q))
                    if outcome["submitted"]:
                        l=layout(b,[v for o in q for v in o["answer"]["rows"]],[o['answer']['width_mm'] for o in q])
                        path=write_board(l,DIR/b['id']/(group+".kicad_pcb"))
                        outcome['drc']=check_drc(path,save=True)
                    board_out.append(outcome)
            save(DIR/"boards.json",board_out)
            report[k]["boards"]=dict(n=len(board_out),submitted=sum(a["submitted"] for a in board_out),successful=sum(a["submitted"] and a["compliant"] and a["drc"]["errors"]==0 for a in board_out))
    save(DIR/"metrics.json",report);print(report)
if __name__=="__main__":
    if not (DATA/"lock.json").is_file():prepare()
    run()
