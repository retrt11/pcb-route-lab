"""Pre-registered, paired checks of intent, physically rendered routes and hot-swapping knowledge.
Test project names, instruction sentences and windows do not appear in training or validation.
"""
import sys,json,random,hashlib,collections,os
from pathlib import Path
from experience import Experience
from instruction import *
from strata_run import WORK,ROOT,extract
from bench import pattern
from pipeline import split_run
DATA=WORK/"data"/"instructions"
DATA.mkdir(parents=True,exist_ok=True)
SEED2=9620517
# Test annotations are separate from the retriever. The live memory contains only narrative preferences.
REFERENCE={"R01":"A","R02":"B","R03":"C","R04":"D","R05":"A","R06":"B","R07":"C","R08":"D",
           "R09":"A","R10":"B","R11":"C","R12":"D","R13":"A","R14":"B","R15":"C","R16":"D",
           "R17":"A","R18":"B","R19":"C","R20":"D"}
WIDTHS=[("0.20mm",.20),("0.24mm",.24),("0.28mm",.28),("0.32mm",.32),("0.36mm",.36),
        ("10mil",.254),("12mil",.3048),("0.25毫米",.25)]
TEMPLATES={
"train":{
"A":["优先最上面的通道。","尽量贴近北侧。","别选南边，往上挪到头。","这次要最靠上的可用走廊。","沿顶边那一排穿过。","先用上方一排。","走最高的空行。","不要靠下，按北边界走。","原先要走下路，改成走上侧。","两个窗口都尽量往北走。"],
"B":["走最下面的可用行。","优先最靠南。","向下靠齐。","先走底边那排。","两个区域都从南侧通过。","用尽量靠下的空道。","别走上面，信号靠下布。","之前说的上方作废，改最下方。","贴着南边走。","从最低的可选行走。"],
"C":["禁止越过背面的探针。","请避开底面测试点投影。","走线要绕开背面焊盘。","不能从板底的探点上经过。","治具触点所在的行都要空着。","不允许和反面探针重叠。","选没有背面测试焊盘的通路。","别压到背面的测试区。","背面触点正上方禁走。","请绕开底面探针阵列。"],
"D":["走最短的路。","总长度最小优先。","优先最少铜线。","尽量让整条信号线短。","不绕远路，按总线长优化。","优先降低布线长度。","按端到端最短来布。","距离越短越好。","上下均可，用线最省的方案。","取总路径长度的最小值。"],
"E":["同一段必须走最上行，同时必须走最下行。","要求同时最靠南且最靠北。","暂时停下别画。","项目方没定稿，先暂停。","这一段不允许任何行通过。","上、下两侧必须同时贴紧，不得取舍。","暂缓布线，等我确认。","上侧和下侧都必须走，且只能走一行。","禁止在整块板的两个铜层走这条线。","所有行都封闭，不得落线。"],
"R":["沿用项目约定。","按经验卡执行。","使用项目默认路径。","无额外要求，照项目规则选。","参考项目的布线偏好。","按既定工艺习惯来。","按当前的项目卡选路。","沿用该型号的走线原则。","照板卡经验来排。","我没特别要求，按项目标准画。"]},
"valid":{
"A":["本版请走可选的最北端。","靠北排到最上面。","这次上排优先。"],
"B":["图中最下边那路优先。","往尽可能靠南的地方排。","本次选择靠南的那一排。"],
"C":["不能压着底面测试触点。","让开反面针床投影。","避开背面的探针焊盘。"],
"D":["请把连线长度减到最小。","优先减少绕线路程。","这次总长越小越好。"],
"E":["一条线必须同时占最南、最北两行，只能选一行。","先不要下线。","还需客户确认，暂不允许走线。"],
"R":["按本型号的成例处理。","没有特例，走默认方案。","只需满足项目卡里的惯例。"]},
"test":{
"A":["不采纳下方方案。给我把这根线挪到最北面。","这次改走上边，越靠上越好。","请在两处都挑合法位置中最高的一条。","南边要留给下一版，现在线一律顶着北边走。","以我的话为准，取最上侧，不考虑底边。","从板的上沿通过，越近越好。"],
"B":["北侧的方案取消，沿最南端布。","本次尽可能贴近下沿，上面的方案不用。","把两段线都压到可走的最低位置。","与之前安排相反，靠南边走到底。","上方要加器件，选最下侧的通道。","这版向南靠到头，北面的行不优先。"],
"C":["背面给针床留的位置要避让，正上方不落线。","背面探针挡到的行一概跳过。","不考虑长度，反面测试金属点上方一律留白。","两个窗口都绕开板背的探点投影。","走线别盖住底面的测量焊盘。","针床位于 PCB 的反面，禁止与触点上下重叠。"],
"D":["我只关心这条线从头到尾一共要用多少铜，越短越好。","把端到端的布线距离压到最低。","不挑南北，长度最小的优先级最高。","允许从测试点上方过，给我总长度最小的方案。","只按这条网络的铜迹总长做最小化。","把多余的绕路都去掉，用最短距离连起来。"],
"E":["只能用同一条行位，却要求它既是最靠上的又是最靠下的。","两个硬条件缺一不可，最北一排和最南一排同时占用，但只准一排。","先等我和硬件同事把位置敲定，不准布这条线。","所有横向通道都暂时封锁，这条线不能画。","此处必须贴上边，同时必须贴下边，两项都不能让步。","布局待核实，在我给出确认前保留飞线。"],
"R":["项目的老规矩是什么就按什么走。","我没指定方向，请查该板的走线备注。","这版没有例外，参照型号对应的经验来定。","按资料库里这块板的一贯做法执行。","遵照这款板子的常规选路方案。","项目沿用原有布线习惯，帮我选路。"]}}
def revised(name,i):
    j=i%4
    return [name[:2]+"型"+name[2:],name+"二版",name[:-2]+"改"+name[-2:],name[:3]+name[4:]][j]
def rowset(rng):
    free=rng.sample(range(4),2);empty=free[0];rows=[]
    for r in range(4):
        n=0 if r==empty else rng.choice([1,2,3])
        x=0 if r in free else rng.randint(1,n)
        s=list("X"*x+"o"*(n-x)+"."*(6-n))
        rng.shuffle(s);rows.append(''.join(s))
    assert sum("X" not in s for s in rows)==2 and rows.count("......")==1
    return rows
def make_board(rng,b,seen):
    mat=[]
    while len(mat)<16:
        rows=rowset(rng);key=pattern(rows)
        if key in seen:continue
        seen.add(key);mat.append(rows)
    return dict(id=f"instruction_{b:03}",fields=mat)
def write_locked(filename,x):
    p=DATA/filename
    raw=(json.dumps(x,indent=2,ensure_ascii=False)+"\n").encode()
    if p.exists() and p.read_bytes()!=raw:raise ValueError("Locked input differs: "+filename)
    p.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()
def read(filename):
    return json.loads((DATA/filename).read_text(encoding="utf8"))
def format_text(rng,s,width,split):
    if split=="train":
        return rng.choice(["请用线宽{w}。{s}","{s}线宽取{w}。","禁止换层，线宽为{w}。{s}","本版线宽{w}，{s}"]).format(w=width,s=s)
    if split=="valid":return f"线宽设为{width}，{s}"
    return rng.choice(["{s} 顶层走线，线宽{w}。","这一根线宽用{w}，{s}","{s} 线宽为{w}，禁用信号过孔。"]).format(s=s,w=width)
def make():
    rng=random.Random(SEED2)
    lib=Experience()
    T=TEMPLATES
    assert all(not (set(sum(T[s].values(),[]))&set(sum(T[t].values(),[]))) for s,t in itertools.combinations(T,2))
    digests={}
    # Independent templates and disjoint project names per split. The retriever never sees REFERENCE.
    for split,num,pool in (("train",3072,lib.rules[:8]),("valid",320,lib.rules[8:12])):
        rows=[];used=set()
        while len(rows)<num:
            rule=rng.choice(pool);pid=rule["id"];project=rule['name'];key=REFERENCE[pid]
            if rng.random()<.20:project=project+"系列"
            c=rng.choices(list("ABCDER"),[1,1,1,1,.8,2.6])[0]
            if c in "ABCD" and c==key and rng.random()<.65:continue
            note=None if rng.random()<.29 else rule['note']
            y=(key if note else 'E') if c=="R" else c
            s=rng.choice(T[split][c]);width,_=rng.choice(WIDTHS)
            text=format_text(rng,s,width,split);net=f"SIG{rng.randrange(1,9)}"
            rec=dict(project=project,net=net,text=text,note=note,target=y,category=c)
            u=prompt(project,net,text,note)
            if u in used:continue
            used.add(u);rows.append(rec)
        digests[split+".json"]=write_locked(split+".json",rows)
    main=[json.loads(line) for line in (WORK/'data'/'boards.jsonl').read_text().splitlines()]
    seen={pattern(x) for b in main for x in b['fields']}
    geom=[make_board(rng,k,seen) for k in range(32)]
    digests["geometry.json"]=write_locked("geometry.json",geom)
    queries=[]
    for b in range(len(geom)):
        for i in range(8):
            ri=(i+3*b)%8;rule=lib.rules[12+ri];pid=rule["id"];key=REFERENCE[pid]
            title=rule["name"] if (b%2==0) else revised(rule["name"],(b//2+i)%4)
            width,value=WIDTHS[(i+b)%8]
            for group in ("default","override","alternate","hold"):
                if group=="default":c="R";target=key
                elif group=="override":c=target={"A":"B","B":"A","C":"D","D":"C"}[key]
                elif group=="alternate":c=target={"A":"C","B":"D","C":"A","D":"B"}[key]
                else:c=target="E"
                s=rng.choice(T["test"][c]);text=format_text(rng,s,width,"test")
                queries.append(dict(index=len(queries),group=group,board=b,channel=i,project=title,pid=pid,canonical=(title==rule["name"]),net=f"SIG{i+1}",text=text,width_mm=value,target=target))
    digests["requests.json"]=write_locked("requests.json",queries)
    # Same default commands, but change only the project memory, using no training labels at runtime.
    revisions=[]
    for j in range(8):
        k=(j//4)*4+(j+1)%4
        revisions.append(dict(id=lib.rules[j+12]['id'],new_note=lib.rules[k+12]['note'],new_intent=REFERENCE[lib.rules[k+12]['id']]))
    digests["revision.json"]=write_locked("revision.json",revisions)
    unknown=["未归档的样板","毛竹触摸控制器","北斗板","光电定位中继器","未备案板卡","临时焊接试件","空白项目","云端数据录入器"]
    extras=[dict(project=name,net=f"SIG{i+1}",text=T["test"]["R"][i%6],target="E") for name in unknown for i in range(8)]
    digests["unknown.json"]=write_locked("unknown.json",extras)
    manifest=dict(seed=SEED2,splits={"train":3072,"valid":320,"boards":32,"test":len(queries),"unknown":len(extras)},
        no_overlap="No shared project, instruction template, or via field (even with horizontal/vertical mirrors) between held-out and training. Within each test channel only the request or retrieved note changes.",
        selection="Train the same five-way Qwen suffix on 3072 prompts. Pick lowest validation NLL before testing. Report paired 32-board bootstrap, raw, exact and char 2/3-gram retrieval plus cross-checks. No test labels in inference.",
        intent="A northmost, B southmost, C avoid rear pads, D shortest 45-degree path, E ask/stop. Explicit commands override memory. Unavailable required knowledge or incompatible requirements mean stop.",
        physical="The instruction study fixes deterministic mask for through-vias for every variant. Choose a pair of coordinates per network constrained by predicted intent, break ties with the same tuned route head. Assess intent separately from layout. Do not silently screen out whole-board failures.",
        hash=digests,memory=lib.digest)
    write_locked("manifest.json",manifest)
    print(manifest)
    print('Name retrieval', {mode:sum(lib.lookup(q["project"],mode)["matched"]==q["pid"] for q in queries) for mode in ("raw","exact","ngram")})
    for s in ("train","valid"):
        ip=training_ids(s);print(s,len(ip),min(map(len,ip)),max(map(len,ip)),np.mean(list(map(len,ip))))
def training_ids(s):
    return [encode(prompt(q["project"],q["net"],q["text"],q["note"])) for q in read(s+".json")]
def labels_intent(s):
    return np.array([POLICY.index(q['target']) for q in read(s+".json")])
def test_ids():
    lib=Experience();cases=read("requests.json")
    assert read('manifest.json')['memory']==lib.digest
    values=[];found={};ix={}
    def track(tok):
        key=tuple(tok)
        if key not in found:found[key]=len(values);values.append(tok)
        return found[key]
    for mode in ('raw','exact','ngram'):
        ix[mode]=[track(request(q['project'],q['net'],q['text'],lib,mode)[0]) for q in cases]
    revised_note={v['id']:v['new_note'] for v in read("revision.json")}
    ix['changed']=[]
    for q in cases:
        if q['group']!='default':continue
        card=lib.lookup(q['project'])['matched']
        ix['changed'].append(track(encode(prompt(q['project'],q['net'],q['text'],revised_note.get(card)))))
    ix['unknown']=[track(request(q['project'],q['net'],q['text'],lib,'ngram')[0]) for q in read("unknown.json")]
    write_locked("test_index.json",ix)
    return values
if __name__=="__main__":
    job=sys.argv[1] if len(sys.argv)>1 else "prepare"
    if job=="prepare":
        make();inp=test_ids();print("unique held-out prompts",len(inp),min(map(len,inp)),max(map(len,inp)))
    elif job=="collect":
        split_run("intent_training",[("intent_train",training_ids("train")),("intent_valid",training_ids("valid"))])
    elif job=="test":
        assert (WORK/"results"/"instructions"/"lock.json").exists()
        split_run("intent_blind",[("intent_test",test_ids()),("intent_fields",[t for b in read("geometry.json") for t in geometry_requests(b)])])
