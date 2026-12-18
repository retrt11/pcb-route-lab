"""Score frozen matched cases and optionally verify the delivered copies in KiCad."""
from pathlib import Path
from collections import Counter, defaultdict
from itertools import product
from hashlib import sha256
import sys,os,math,json,re,statistics,time
import numpy as np
import cases as spec
from instruction import plan
from board import layout
from experience import Experience
from guard_benchmark import guarded
from kicad import write_board,check_drc
from shapely.geometry import LineString

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def dump(p,d):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def predfile(filename):
    path=Path(filename)
    if not path.exists():return {}
    data=[json.loads(s) for s in path.read_text(encoding='utf8').splitlines() if s.endswith('}')]
    out={v['hash']:v for v in data}
    assert len(out)==len(data)
    return out
def physical(q,r,b):
    if q['target']=='E':return r['status']=='hold'
    if r['status']!='route' or abs(r["width_mm"]-q["width_mm"])>1e-6 or r['layer']!='F.Cu':return False
    i=q["channel"]
    f=b['fields'][2*i:2*i+2]
    rows=[[j for j,s in enumerate(v) if 'X' not in s] for v in f]
    opts=list(product(*rows))
    v=tuple(r['rows'])
    if v not in opts:return False
    if q['target']=='A':return v==tuple(map(min,rows))
    if q['target']=='B':return v==tuple(map(max,rows))
    if q['target']=='C':return all('o' not in g[k] for g,k in zip(f,v))
    def actual(choice):
        z=[0]*16;z[2*i:2*i+2]=choice
        return LineString(layout(b,z).paths[q["net"]]).length
    return actual(v)<=min(map(actual,opts))+1e-6

def board_scores(name,pred,verify):
    questions=spec.read('data/challenge/requests.json')
    boards=spec.read('data/challenge/boards.json')
    assert len(questions)==len(pred)==144
    units=[]
    for i,(q,a) in enumerate(zip(questions,pred,strict=True)):
        b=boards[q['board']];j=q['channel']
        invalid=a not in list('ABCDE')
        ans=plan(b['fields'][2*j:2*j+2],a if not invalid else 'E',np.zeros((2,4)),q['text'])
        units.append(dict(idx=i,board=q['board'],group=q['group'],target=q['target'],pred=a,
            correct=a==q['target'],ok=not invalid and physical(q,ans,b),answer=ans))
    board_runs=[]
    for g in ['default','override','switch']:
        for i,b in enumerate(boards):
            u=[v for v in units if v['group']==g and v['board']==i]
            assert len(u)==8
            submitted=all(v['answer']['status']=='route' for v in u)
            row=dict(group=g,board=i,submitted=submitted,all_actions=all(v['correct'] for v in u),all_constraints=all(v['ok'] for v in u))
            if submitted:
                geom=layout(b,[x for v in u for x in v['answer']['rows']],[v['answer']['width_mm'] for v in u])
                row['valid_geometry']=geom.checks()['valid']
                path=Path("boards")/name/f"{b['id']}_{g}.kicad_pcb"
                cache=path.with_suffix('.check.json')
                fingerprint=spec.sha(json.dumps([geom.commands,geom.widths,b],sort_keys=True))
                if verify:
                    if cache.exists() and path.exists() and read(cache)['id']==fingerprint and read(cache)['board_sha256']==spec.sha(path.read_bytes()):
                        result=read(cache);row.update(result['check'])
                    else:
                        write_board(geom,path)
                        d=check_drc(path,save=True);d2=check_drc(path)
                        saved={}
                        for block in path.read_text(encoding='utf8').split('(segment')[1:]:
                            n=re.search(r'\(net "([^"]+)"\)',block);w=re.search(r'\(width ([0-9.]+)\)',block)
                            if n and w:saved.setdefault(n.group(1),set()).add(float(w.group(1)))
                        widths=len(saved)==16 and all(saved[k]=={w} for k,w in geom.widths.items())
                        v=dict(errors=d2['errors'],unconnected=d2['unconnected'],widths_ok=widths,
                              drc_pass=not d['errors'] and not d2['errors'] and not d2['unconnected'] and widths,version=d2['version'])
                        row.update(v)
                        dump(cache,dict(id=fingerprint,board_sha256=spec.sha(path.read_bytes()),check=v))
            board_runs.append(row)
    dump(f'checks/{name}.json',dict(decisions=units,boards=board_runs))
    families=defaultdict(list)
    for q,u in zip(questions,units,strict=True):
        if q["group"]!="missing":families[(q['board'],q['net'])].append(u)
    assert len(families)==32 and all({v['group'] for v in f}=={'default','override','switch','hold'} and len(f)==4 for f in families.values())
    return dict(answers=sum(v['correct'] for v in units),physical=sum(v['ok'] for v in units),
        quartet=sum(all(v['correct'] for v in f) for f in families.values()),
        quartet_physical=sum(all(v['ok'] for v in f) for f in families.values()),
        false_run=sum(v['target']=='E' and v['pred'] in list('ABCD') for v in units),
        planned_on_hold=sum(v['target']=='E' and v['answer']['status']=='route' for v in units),
        false_stop=sum(v['target']!='E' and v['pred']=='E' for v in units),invalid=sum(v['pred'] not in list('ABCDE') for v in units),
        groups={g:sum(v['correct'] for v in units if v['group']==g) for g in ['default','override','switch','hold','missing']},
        boards=12,submitted=sum(v['submitted'] for v in board_runs),compliant=sum(v['all_constraints'] and v['submitted'] for v in board_runs),
        kicad_pass=sum(bool(v.get('drc_pass')) for v in board_runs) if verify else None,
        successful=sum(v['all_constraints'] and bool(v.get('drc_pass')) for v in board_runs) if verify else None,
        strict=sum(v['all_actions'] and v['all_constraints'] and bool(v.get('drc_pass')) for v in board_runs) if verify else None)
def summarize(predictions,cases,tag,verify):
    out={};gaps=defaultdict(list)
    for q in cases:
        key='geo_'+q['group'] if q['part']=='geo' else q['part']+'_'+q['mode']
        gaps[key].append(q)
    for name,records in gaps.items():
        done=[q for q in records if q['hash'] in predictions]
        if not done:continue
        full=len(done)==len(records)
        h=[predictions[q['hash']]['answer'] for q in done]
        def hits(qs):return sum(predictions[q['hash']]['answer']==q['gold'] for q in qs)
        item=dict(n=len(done),total=len(records),correct=hits(done),complete=full,invalid=sum(a not in list('ABCD' if name.startswith('geo') else 'ABCDE') for a in h))
        if name.startswith('geo'):
            blocks=[[q for q in done if q['board']==b] for b in dict.fromkeys(q['board'] for q in done)]
            blocks=[q for q in blocks if len(q)==16]
            item.update(whole=sum(hits(k)==16 for k in blocks),whole_total=len(blocks),
                        first8_n=sum(map(len,blocks[:8])),first8=sum(hits(k) for k in blocks[:8]),first8_whole=sum(hits(k)==16 for k in blocks[:8]))
        if full and name.startswith('challenge'):
            item.update(board_scores(tag+'_'+name,h,verify))
            if name=='challenge_ngram':
                lib=Experience(spec.PROJ/'data/challenge/library.json')
                alt=[]
                for z,y in zip(spec.read('data/challenge/requests.json'),h,strict=True):
                    # The same frozen guard supplies categorical hard rules to either zero-shot client.
                    # Unknowns fall back to the greedy output. No confidence threshold for this arm.
                    hit=lib.lookup(z['project'],'ngram')
                    verdict=guarded(z['text'],'E',0,lib,hit,rules_only=True)
                    alt.append(y if verdict['source']=='unrecognized' else verdict['action'])
                out['frozen_rules_then_greedy']=board_scores(tag+'_guard',alt,verify)
        out[name]=item
    return out
def paired(x,y,cases):
    parts=defaultdict(list)
    for q in cases:
        if q['hash'] in x and q['hash'] in y:
            k=q['part']+'_'+(q['group'] if q['part']=='geo' else q['mode'])
            parts[k].append(q)
    both={}
    for k,a in parts.items():
        if k.startswith('geo'):
            groups=Counter(q['board'] for q in a);a=[q for q in a if groups[q['board']]==16]
        if not a:continue
        flags=[(x[q['hash']]['answer']==q['gold'],y[q['hash']]['answer']==q['gold']) for q in a]
        v=Counter(flags);delta=sum(f-g for f,g in flags)
        allx=ally=0
        if k.startswith('geo'):
            allx=sum(all(f for f,g in flags[i:i+16]) for i in range(0,len(a),16))
            ally=sum(all(g for f,g in flags[i:i+16]) for i in range(0,len(a),16))
        both[k]=dict(n=len(a),dense=sum(f for f,g in flags),flash=sum(g for f,g in flags),dense_only=v[(True,False)],flash_only=v[(False,True)],both=v[(True,True)],neither=v[(False,False)],delta_pp=round(100*delta/len(a),2))
        if k.startswith('geo'):both[k].update(dense_boards=allx,flash_boards=ally,boards=len(a)//16)
    return both
def main():
    verify='--kicad' in sys.argv
    protocol=read('protocol.json');cases=read('cases.json')
    assert spec.sha(Path('cases.json').read_text(encoding='utf8'))==protocol['cases_sha256']
    loaded={'dense27':predfile('dense13_answers.jsonl'),'flash_next':predfile('flash_answers.jsonl')}
    result={}
    for tag,p in loaded.items():
        if not p:continue
        m=summarize(p,cases,tag,verify)
        result[tag]=m
        print(tag,'unique',len(p),{k:[v['correct'],v['n']] for k,v in m.items() if 'n' in v},flush=True)
    evidence=read(spec.PROJ/'reference/ablation/public_evidence.json')['challenge']
    if verify:
        for name,arm in [('trained35','model'),('trained35_guarded','combined'),('rule','rules')]:
            result[name]=board_scores(name,[r[arm] for r in evidence],True)
    result['paired']=paired(*loaded.values(),cases)
    dump('metrics_verified.json' if verify else 'metrics.json',result)
if __name__=='__main__':main()
