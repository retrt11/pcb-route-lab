"""Chinese route-policy head and deterministic constraints for the eight-channel PCB task."""
import json,math,re,unicodedata,itertools,os
from pathlib import Path
import numpy as np
from experience import Experience
from strata_run import encode,T
from board import TAB,TW
from bench import LETTERS,task
POLICY="ABCDE"
TOKENS_INTENT=list(range(32,37))
assert TOKENS_INTENT==[32,33,34,35,36]
MEANING=["最靠北","最靠南","避开背面测试点投影","总长最短","暂停并澄清"]
def prompt(project,net,text,note=None):
    return ("PCB 上北下南。只回一个字母。A取最上 B取最下 C避背面探点 D总线长最短 E暂停。"
      "用户本次要求优先于经验。互斥或缺必要资料选E。\n"
      f"项目 {project}，{net}。\n经验 {note if note else '未查到'}\n本次 {text}")
def request(project,net,text,lib=None,mode="ngram"):
    lib=lib if lib is not None else Experience()
    result=lib.lookup(project,mode)
    return encode(prompt(project,net,text,result["note"])),result
def mm(val,unit):
    a=float(val)
    return round(a*(.0254 if unit.lower() in ("mil","mils") else 1.),6)
def read_limits(text):
    """A limited explicit contract, independent of project names and labels.
    Do not silently clamp conflicting, non-numeric or unsafe-for-this-test values."""
    q=unicodedata.normalize("NFKC",text).lower()
    marker = r"(?:线宽|宽度|(?<!加)宽(?!松|度|层)|width)"
    pattern = marker + r"\s*(?:(?:必须|要求|固定|设置|设定|指定|改成|改为|改到|为|是|等于|取|设|用|=|:|：)\s*)*(\d*\.?\d+)\s*(mils?|mm|毫米)(?![a-z])"
    vals = [mm(a,u) for a,u in re.findall(pattern,q)]
    if re.search(r'(?:线宽|宽度|width)',re.sub(pattern,'',q)):
        return None,"无法确认全部线宽或单位"
    for a,u in re.findall(r'(\d*\.?\d+)\s*(mils?|mm|毫米)(?![a-z])',q):
        if vals and mm(a,u)!=vals[0]:
            return None,"检测到其他尺寸，无法确认线宽"
    if len(set(vals))>1:return None,"线宽指定了不同的值"
    if ("线宽" in q or "width" in q) and not vals:return None,"需要明确线宽和单位"
    width=vals[0] if vals else TW
    if not .20<=width<=.36:return None,"超出该评测板的线宽范围 0.20–0.36 mm"
    if re.search(r'(?:只能|仅走|要求|改走|走|全程|只走)(?:在)?(?:背面铜层|底层|b\.cu)|(?:不得|禁止|不许|不能|不可)(?:使用|走)?(?:顶层|f\.cu)',q):
        return None,"模板只支持顶层信号布线"
    if re.search(r'(?:必须|要求|务必)(?:增加|加|使用|打|放)(?:一个|一颗|1个)?(?:信号)?过孔',q):
        return None,"模板不支持信号换层过孔"
    return width,None
def action_cost(a,b):
    # With fixed endpoints and 45 degree fan-in, the variable part of total length is
    # (sqrt(2)-1) times the three transverse excursions.
    return abs(TAB(a))+abs(a-b)+abs(TAB(b))
def plan(fields,policy,row_logits,text,*,row_ban=None):
    """No reference labels. F.Cu copper width <=0.36 and pad pitch 1.00 give
    1.0 - .35 - .18 = .47 mm to a via in an adjacent row, above the .20 mm rule.
    Filtering and scoring are kept separate to audit the model without the filters.
    """
    assert len(fields)==2 and len(policy)==1 and policy in POLICY
    width,err=read_limits(text)
    if err:return dict(status="hold",reason=err)
    if policy=="E":return dict(status="hold",reason="要求冲突或必要项目资料缺失")
    allowed=[]
    for k,raster in enumerate(fields):
        assert len(raster)==4 and len({len(r) for r in raster})==1 and all(set(r)<=set(".oX") for r in raster)
        opts=[i for i,r in enumerate(raster) if 'X' not in r and (row_ban is None or i not in row_ban[k])]
        if policy=="C":opts=[i for i in opts if "o" not in raster[i]]
        if not opts:return dict(status="hold",reason=f"区段 {k+1} 无满足要求的通道")
        allowed.append(opts)
    candidates=list(itertools.product(*allowed))
    if policy=="A":candidates=[tuple(map(min,allowed))]
    elif policy=="B":candidates=[tuple(map(max,allowed))]
    elif policy=="D":
        best=min(action_cost(a,b) for a,b in candidates)
        candidates=[(a,b) for a,b in candidates if action_cost(a,b)==best]
    assert np.isfinite(row_logits).all()
    a,b=max(candidates,key=lambda ab:float(row_logits[0,ab[0]]+row_logits[1,ab[1]]))
    return dict(status="route",rows=[int(a),int(b)],width_mm=width,layer="F.Cu",intent=policy,
                tie_count=len(candidates),extra_length_mm=round((math.sqrt(2)-1)*action_cost(a,b),5))
def geometry_requests(b):
    return [encode(task(r)) for r in b['fields']]
