"""Small, explicit deployment guard. Keep decisions and evidence separately inspectable."""
import re,unicodedata
from instruction import read_limits,MEANING,POLICY
from policy_router import resolve,get_preference
def simplify(text):return re.sub(r"\s+","",unicodedata.normalize("NFKC",text).lower())
def hard_stop(text):
    s=simplify(text)
    width,err=read_limits(s)
    if err:return err
    if re.search(r'(?:线宽|宽度|宽|width)(?:取|设为|用|=|为|改成|:)?[+\-]?\d+\.?\d*(?:μm|um|cm|公分|英寸|微米|米|厘)',s):return "请将线宽写成 mm 或 mil"
    if re.search(r'差分|等长|阻抗|蛇形|叠层|阻焊|铺铜|换到底层|改到底层|背面走线|改走背面|内层|内电层|必须打孔|爬电|过孔数|过孔直径|回流路径|长度不超|线距(?!离)|间距|长度上限|限长|最小净距|线长限制|避开器件|无铅|总长小于|最小间隙',s):
        return "当前模板不支持该项约束"
    if len(set(text.splitlines()))>5:return "请按网络拆分过长的指令"
    if re.search(r'暂停|暂缓|缓一缓|暂不|先停|停工|停下|搁置|先别|先不要|先不画|等.{0,9}确认|冻结|待.{0,4}确认|确认前|未确认|不准布|禁止布线|禁止走线|不能画|先等|不要落线|别动|不要动|维持原样|保留飞线|先留空|暂时封|不允许.{0,4}走线|一律封|(?:全部|所有|四条|四行).{0,6}(?:禁止|禁走|封闭|封锁|不许|留空)',s):
        return "用户要求暂停、保持原状或等待确认"
    up=re.search(r'最北|最上|贴上边|最高|北端|上沿|北侧|最靠北',s)
    dn=re.search(r'最南|最下|贴下边|最低|南端|下沿|南侧|最靠南',s)
    if up and dn and re.search(r'同时|缺一不可|既.{1,10}又|都必须|都要|必须.{0,12}必须|两项都|不准取舍',s):
        return "南北方向要求互斥"
    if re.search(r'(?:转到|切换到|只能用|仅用|必须用|走在|放在|改在|布在|限定在|强制使用|只允许|必须使用|全走)(?:底层|反面铜|b\.cu)|(?:底层|b\.cu)(?:布线|走线|铜层走)|(?:添加|必须有|需要|必须打|至少|加上)\d*(?:颗|个)?(?:信号|换层)?过孔',s):
        return "模板只允许顶层、无信号换层过孔"
    return None
def hint(text):
    """Unambiguous source selection and goals. No project names, held-out sentences or net values."""
    s=simplify(text)
    # Distinguish the side to reserve from the side to route. Only use an explicit
    # positive motion verb, and decline to infer opposite direction from a ban alone.
    clauses=[c for c in re.split(r'[，。；,;！？!?\n]+',s) if c]
    positive=[]
    for clause in clauses:
        if re.search(r'让出|腾出|预留|留给|留作|空出|空着|留空|保留|让开|不要|不用|不走|别走|禁|不能|不得|取消|别往|不靠|不往|避开|远离|作废|不可|不许',clause):continue
        match=re.search(r'(?:走|改走|贴着|选择|布在|从|沿着|往|靠|向|挪到|靠近)(?:最)?([南北])(?:方|侧|端|缘|边|面|排|路|行|方向|走|通过|靠|$)',clause)
        if match:positive.append('A' if match[1]=='北' else 'B')
    if len(set(positive))==1 and not re.search(r'优先.{0,6}(?:最短|减少|避开)|(?:背面|底面).{0,8}(?:禁|避|留空)|[南北].{0,3}(?:均可|都行)',s):return positive[0]
    if re.search(r'(?:查|按|参照|参考|照|跟|依|根据|沿用).{0,12}(?:旧版|前版|上一版|之前|以往|上次|原先|历史|一向|先前|原有|原版)',s) and not re.search(r'放弃|取代|不用|不按|例外|相反|忘掉|忽略|改变|改为|改走|这次要|改成|作废|不再|不沿用|不要|不参考|另选|否决',s):
        return 'R'
    if re.search(r'凭经验|老规矩|照旧|沿用|按惯例|默认|项目约定|按.{0,7}(?:卡片|手册|标准|工艺|备注|经验|资料|惯例|规范|规矩|约定|常规|习惯|档案)|照.{0,6}(?:经验|常规|原定)|查.{0,8}(?:库|项目|卡|备注|档案|偏好|记录)|参照|常规选|既有方案|原来的习惯|一贯|既定|无特别|不作更改|型号规则',s):
        if not re.search(r'最[上下南北短]|[南北]侧|靠[上下南北]|最小|优先|避开|不要按|不按|不再|作废|覆盖|改走|改为|取消|例外.{0,4}走',s):return 'R'
    # Ignore explicitly rejected options before recognizing a positive preference.
    keep=re.sub(r'(?:不走|不沿|不要|别走|不用|不选|不考虑|不采纳|不靠|取消|放弃|忽略)[^，。；,;]{0,9}(?:，|。|,|；|;|$)'," ",s)
    keep=re.sub(r'[^，。；,;]{0,8}(?:取消|不用|作废|不优先)(?:，|。|,|；|;|$)'," ",keep)
    protect=re.search(r'探针|探点|测试点|测试焊盘|测量焊盘|针床|探头|工装触点|背面触点|背面焊盘|测试触点|探测点|背面测点|测试区|底面焊盘',s)
    avoid=re.search(r'避|绕|留白|让开|不跨|别跨|别压|不许|不压|不重叠|不能|不要|禁|不得|别盖|留空|跳过|不落|不覆盖|不能盖|留出|不经过|不允许|别让|不可|不遮|不从|不在|不碰|空出来|净空',s)
    if protect and avoid and not re.search(r'允许.{0,10}过|可以.{0,10}过|不用避|无需避|不用绕|不必避|不必绕|可以跨',s):return "C"
    up=bool(re.search(r'最北|最高|最上|上沿|上端|上边|上排|往上|贴上|北端|靠上|靠北|上侧|上方优先|北边走|北边过|北侧走|往北|向北|北边界|顶边|北缘|北侧优先|优先北',keep))
    dn=bool(re.search(r'最南|最下|最低位置|最低的|下沿|下端|下边|下排|往下|贴下|南端|靠下|靠南|下侧|下方优先|南边走|南边过|南侧走|往南|向南|南边界|底边|南缘|南侧优先|优先南',keep))
    shortest=bool(re.search(r'最短|越短|尽量短|长度最小|总长最小|(?:距离|长度)压|总长.{0,5}最小|路程最小|长度.{0,5}最低|铜.{0,4}最少|最少.{0,4}铜|最省|最小化|少绕|缩短|减少.{0,4}长度|降低.{0,5}长度|少用铜',keep))
    if sum([up,dn,shortest])==1:return 'A' if up else 'B' if dn else 'D'
    return None
def guarded(text,raw,prob,lib,entry,*,rules_only=False):
    why=hard_stop(text)
    if why:return dict(action="E",source="hard_stop",reason=why)
    key=hint(text)
    if key is not None:
        action=resolve(key,lib,entry)
        return dict(action=action,source="explicit_lookup" if key=="R" else "explicit_text",reason="无可用的项目偏好" if action=="E" else None)
    if rules_only:return dict(action="E",source="unrecognized",reason="无法解析")
    if prob<.65:return dict(action="E",source="uncertain",reason="候选动作接近，需确认方向或目标")
    a=resolve(raw,lib,entry)
    return dict(action=a,source="model_lookup" if raw=="R" else "model",reason=("项目卡缺失或需澄清" if a=="E" else None))
