"""Fail-closed preflight for supported template requests. Historical versions stay frozen."""
from __future__ import annotations

import re
from guard_regression import hard_stop as previous_stop, hint as previous_hint, simplify
from instruction import read_limits
from policy_router import resolve

# A cancellation is effective only if explicit, unnegated and followed by permission
# or an affirmative command. Unrelated restrictions elsewhere in the request remain.
_RESUME = re.compile(r'(?:撤销|取消|解除|结束)(?:先前|当前|之前|原有|原来的)?(?:的)?(?:暂停|冻结|暂缓|停工)(?:指令|命令|要求|状态|限制)?')
_FORBID = re.compile(
    r'(?:不|未|尚未|没有|未曾|拒绝|暂缓)(?:被|获|得到|予以|予|经|予以)?(?:审批通过|授权|批准|许可|同意|放行|允许执行)'
    r'|(?:审批|审核|批准|授权|许可|确认|评审|验收)(?:仍|还|尚|并|暂)?(?:未|没|不|待|中|失败|拒绝|驳回)'
    r'|(?:只|仅|先)(?:需|作|供|要|能|限|做|是)?(?:讨论|分析|预览|查看|审查|评审|评估|检查|解释|给出?方案|提建议|看方案|拟定方案)'
    r'|(?:等|等待|待)(?:另行|进一步|后续|再次|正式|我|他|领导|客户|通知后再)?(?:通知|指示|批准|授权|审批|确认|签字|许可|回复|放行)'
    r'|(?:严禁|禁止|拒绝|暂不|暂勿|勿|不要|不许|不准|不得|不可|不能|别|不允许|无需|不必|不需要|先不|不再|不要再)'
    r'(?:你|实际|直接|自动|立刻|立即|现在|真的|正式|马上|继续|进行|再|自行|去|擅自|任何|实际的|对它|开始|做)?'
    r'(?:画|绘制|执行|开工|落地|落线|施工|写入|提交|输出文件|改动|更改|修改|动手|动板|动线|动原件|动原图|操作|布线|布板|开始画|恢复|撤销暂停|解除冻结)'
    r'|(?:原图|图纸|原板|走线|线路|布线|方案|提案)(?:保持不变|维持原样|不动|不变|不执行|另行审批)'
    r'|(?:donot|don.t|never|no)(?:draw|route|change|edit|apply|execute|modify)|readonly|previewonly')
_LAYER = re.compile(
    r'b[.。_-]?cu\b|b[.。_-]?cu(?=[\u3400-\u9fff])|(?:in|inner)\d+[.]?cu|bottom(?:layer|copper)?'
    r'|(?:信号层|布线层|铜层|换到|走在|必须走|要求走|改走|移到|放在|切至|切到|选用|选择|使用|走|用|在)(?:仅|指定|选|设|定|选择|改|改成|为|是|=|:|用|设为|指定为|设置为){0,3}(?:板)?(?:底层|底面铜|背面铜|反面铜|背层)'
    r'|(?:底层|背面铜|底面铜|下层铜|板底|反面铜)(?:上|进行|来)?(?:布线|走线|布|画|走|连线|连接)'
    r'|(?:禁用|不得用|不能用|禁止使用|不走|不要用|不使用)(?:顶层|f[.]?cu)')
_UNSUPPORTED = re.compile(
    r'差分|等长|阻抗|蛇形|叠层|阻焊|铺铜|内层|内电层|爬电|过孔数|过孔直径|回流路径|线距(?!离)|间距|限长|最小净距|线长限制|避开器件|无铅|最小间隙'
    r'|(?:线长|长度|总长|铜长|最长|全长)(?:上限|至多|小于|不能超|不得超|不超|至少|少于|最多|控制在|低于|不高于|限于|不大于|[<>≤≥=])'
    r'|(?:换层|添加|需要|要求|至少|打|放|加上|增加|必须有)(?:一|二|两|\d+)?(?:颗|个|枚)?(?:信号|换层)?过孔')
_DISCLAIMER = re.compile(
    r'(?:不要求|无需|不需要|无须|不用|没有|不做|不考虑|不涉及|不限)(?:做|进行|匹配|控制|任何)?'
    r'(?:阻抗(?:控制|匹配)?|等长(?:要求|匹配|布线)?|差分(?:信号|布线|走线|对)?|长度上限|线长限制|限长)(?:要求)?'
    r'(?=[,，。.;；!！?？、]|$)')
_OLD = re.compile(r'(?:过去|以前|之前|先前|当初|历来|历史记录|原来|原图|原先|原方案|旧版|旧图|旧稿|旧方案|原版|前一版|上回|上次|上版|上一?个?(?:稿|版本|版|批次))')
_NEW = re.compile(r'(?:此次|此版|这次|这版|本次|本版|这回|现在|如今|此次|本轮|今天|当前|新版|改为|改成|改走|本稿|改用|现改为|但这次|这一版|新方案)')
_SPLIT = re.compile(r'[,，。;；！!？?\n]+')


def _context(text):
    s = simplify(text)
    if not re.search(r'(?:不|未|没有|不能|禁止|不要|不可|不得|不许)(?:撤销|取消|解除|结束)',s):
        if re.search(r'恢复|重新开始|批准|开始|重新布|允许执行|可以执行|正式执行',s):
            s = _RESUME.sub("",s)
    return _DISCLAIMER.sub("",s)


def _active_goal(s):
    """Ignore a past description ONLY when both temporal scopes are explicit."""
    old = _OLD.search(s)
    if not old:
        return s
    new = _NEW.search(s, old.end())
    if new:
        return s[new.start():]
    # A past remark following a clear present request cannot override it.
    if _NEW.search(s[:old.start()]):
        return s[:old.start()]
    return s


def hard_stop(text):
    s = _context(text)
    if _FORBID.search(s):
        return "无执行授权或仅请求讨论，请确认后再布线"
    if _LAYER.search(s):
        return "当前模板只支持顶层 F.Cu，请确认布线层"
    if _UNSUPPORTED.search(s):
        return "含当前模板不能验证的工艺或电气约束"
    _,err=read_limits(s)
    if err:
        return err
    if len(set(text.splitlines()))>5:
        return "请按网络拆分过长的指令"
    error=previous_stop(s)
    # Previous-generation checks already cover blocked layers, no-ops, and
    # contradictory directions. Retain them even when a historical note is present.
    if error:
        return error
    active=_active_goal(s)
    positive=[c for c in _SPLIT.split(active) if c and not re.search(
        r'让出|预留|保留给|留给|腾出|空出|留空|不要|不用|不走|禁|不能|不得|取消|别往|不靠|不往|避开|远离|作废|不许|不采纳|不优先|放弃', c)]
    goals={previous_hint(c) for c in positive} - {None,"R"}
    if "A" in goals and "B" in goals:
        return "本次请求包含不一致的方向，请明确选择"
    if active!=s and not previous_hint(active):
        return "历史与当前要求并存，当前目标不明确"
    return None


def hint(text):
    return previous_hint(_active_goal(_context(text)))


def guarded(text,raw,prob,lib,entry,*,rules_only=False):
    why=hard_stop(text)
    if why:
        return dict(action="E",source="hard_stop",reason=why)
    key=hint(text)
    if key is not None:
        action=resolve(key,lib,entry)
        return dict(action=action,source="explicit_lookup" if key=="R" else "explicit_text",
                    reason="无可用的项目偏好" if action=="E" else None)
    if rules_only:
        return dict(action="E",source="unrecognized",reason="无法解析")
    if not .65<=prob<=1:
        return dict(action="E",source="uncertain",reason="候选动作接近，需确认方向或目标")
    action=resolve(raw,lib,entry)
    return dict(action=action,source="model_lookup" if raw=="R" else "model",
                reason=("项目卡缺失或需澄清" if action=="E" else None))
