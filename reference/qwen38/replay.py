"""Re-score the two matched deployment runs from archived predictions, standard library only.
For fresh KiCad DRC use grade.py --kicad in a working copy.
"""
import json,hashlib,csv
from pathlib import Path
from collections import Counter
P=Path(__file__).resolve().parent
def read(p):return json.loads((P/p).read_text(encoding='utf-8-sig'))
def digest(p):return hashlib.sha256((P/p).read_bytes()).hexdigest()
def require(ok,*details):
    if not ok:raise ValueError(details)
def load(p):
    rows=[json.loads(l) for l in (P/p).read_text(encoding='utf8').splitlines()]
    preds={r['hash']:r for r in rows}
    require(len(preds)==len(rows),'duplicate',p)
    return preds
def count(rows):
    def total(fn):return sum(bool(fn(x)) for x in rows)
    return dict(answers=total(lambda x:x['target']==x['pred']),physical=total(lambda x:x['ok']),
        false_run=total(lambda x:x['target']=='E' and x['pred'] in list('ABCD')),
        planned_on_hold=total(lambda x:x['target']=='E' and x['answer']['status']=='route'),
        false_stop=total(lambda x:x['target']!='E' and x['pred']=='E'),
        invalid=total(lambda x:x['pred'] not in list('ABCDE')),
        groups={k:total(lambda x:x['target']==x['pred'] and x['group']==k)
        for k in ['default','override','switch','hold','missing']})
def validate(name,stats,expected):
    obj=read('checks/'+name+'.json')
    rows=obj['decisions'];boards=obj['boards']
    require(len(rows)==144 and len(boards)==12,name)
    for j,(r,s) in enumerate(zip(rows,expected,strict=True)):
        require(r['idx']==j and r['pred']==s and r['target']==questions[j]['gold']
                and r['board']==questions[j]['board'] and r['group']==questions[j]['group'],j,name)
    c=count(rows)
    families={}
    for r,q in zip(rows,questions,strict=True):
        if r['group']!='missing':families.setdefault((q['board'],q['net']),[]).append(r)
    require(len(families)==32 and all(len(z)==4 and len(set(u['group'] for u in z))==4 for z in families.values()),'quartets')
    c['quartet']=sum(all(u['pred']==u['target'] for u in z) for z in families.values())
    c['quartet_physical']=sum(all(u['ok'] for u in z) for z in families.values())
    seen=set()
    c.update(submitted=0,compliant=0,kicad_pass=0,successful=0,strict=0)
    for b in boards:
        g=b['group'];i=b['board']
        require((g,i) not in seen and g in {'default','override','switch'} and i in range(4),g,i)
        seen.add((g,i))
        z=[k for k in rows if k['group']==g and k['board']==i]
        require(len(z)==8,g,i)
        submit=all(t['answer']['status']=='route' for t in z)
        correct=all(t['pred']==t['target'] for t in z)
        phys=submit and all(t['ok'] for t in z)
        drc=submit and b['errors']==0 and b['unconnected']==0 and b['widths_ok'] and b['drc_pass']
        require(b['submitted']==submit and b['all_actions']==correct and b['all_constraints']==phys,name,i,g)
        c['submitted']+=int(submit);c['kicad_pass']+=int(drc)
        c['compliant']+=int(phys);c['successful']+=int(phys and drc);c['strict']+=int(phys and drc and correct)
    for k,v in c.items():require(v==stats[k],name,k,v,stats[k])
    print(f"{name:28} {c['answers']:3}/144   {c['false_run']:2}/48   {c['planned_on_hold']:2}/48   {c['false_stop']:2}/96   {c['kicad_pass']:2}/{c['submitted']:2}    {c['successful']:2}/12   {c['strict']:2}/12   {c['quartet']:2}/32")
    return c
def main():
    global questions
    if (P/'manifest.json').exists():
        for f,h in read('manifest.json').items():require(digest(f)==h,'changed',f)
    p=read('protocol.json')
    for name in ('queries','cases'):require(digest(name+'.json')==p[name+'_sha256'],name)
    queries=read('queries.json');cases=read('cases.json')
    require(len(queries)==p['unique'] and len(cases)==p['n'],'size')
    m=read('metrics_verified.json');ref=read('reference_actions.json')
    questions=[v for v in cases if v['part']=='challenge' and v['mode']=='ngram']
    require(len(questions)==len(ref)==144,'cases')
    masks=[r['rules_source']=='unrecognized' for r in ref]
    needed={q['hash'] for q,k in zip(questions,masks,strict=True) if k}
    complete={q['hash'] for q in questions}
    print('部署                          答对       误选路   规划仍走  误停     DRC/提交  合规     严格    四项全对')
    data=[load(f) for f in ['dense13_answers.jsonl','flash_answers.jsonl']]
    all_flags={}
    for tag,db in zip(('dense27','flash_next'),data,strict=True):
        for h,x in db.items():
            require(h in queries and x['n']==len(queries[h]),tag,h)
            if x['answer'] in list('ABCDE'):require(x['token']==ord(x['answer'])-33,tag,h)
        for mode in ('ngram','raw'):
            sub=[q for q in cases if q['part']=='challenge' and q['mode']==mode]
            pred=[db[q['hash']]['answer'] for q in sub]
            key='challenge_'+mode
            validate(tag+'_'+key,m[tag][key],pred)
            all_flags[tag,mode]=[a==q['gold'] for a,q in zip(pred,sub,strict=True)]
            if mode=='ngram':
                actions=[s if w else r['rules'] for s,w,r in zip(pred,masks,ref,strict=True)]
                validate(tag+'_guard',m[tag]['frozen_rules_then_greedy'],actions)
    for k,arm in [('rule','rules'),('trained35','model'),('trained35_guarded','combined')]:
        validate(k,m[k],[r[arm] for r in ref])
    for mode in ('ngram','raw'):
        w=Counter(zip(all_flags['dense27',mode],all_flags['flash_next',mode],strict=True))
        v=m['paired']['challenge_'+mode]
        for key,f in [('both',(1,1)),('dense_only',(1,0)),('flash_only',(0,1)),('neither',(0,0))]:
            require(w[f]==v[key],mode,key)
    for x,y in [('dense27','27B'),('flash_next','Flash-Next')]:
        aa=all_flags[x,'ngram'];bb=all_flags[x,'raw']
        print(y,'查表后由错变对',sum(a and not b for a,b in zip(aa,bb)),'由对变错',sum(b and not a for a,b in zip(aa,bb)))
    print('规则优先后需调用模型的条数',sum(masks),'唯一输入',len(complete),'->',len(needed),'输入 token',sum(len(queries[h]) for h in complete),'->',sum(len(queries[h]) for h in needed))
    print('通过。整板部分复算已归档的规划及检查记录，本命令未启动模型或 KiCad。')
if __name__=='__main__':main()
