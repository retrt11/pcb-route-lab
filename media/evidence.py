"""Assemble the video geometry from the public machine-readable evidence. No image tracing."""
import sys, json, math, copy, os
from pathlib import Path
from dataclasses import asdict
HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get('PCB_LAB',HERE.parent))
sys.path.insert(0,str(ROOT/'src'))
from board import layout
def read(path):return json.loads((ROOT/path).read_text(encoding="utf-8-sig"))
def build():
    checks=read('results/test_drc.json')
    raw=next(b for b in map(json.loads,(ROOT/'data/boards.jsonl').read_text(encoding='utf8').splitlines()) if b['id']=='test_003')
    base,tuned=[c for c in checks if c['id']==raw['id']]
    assert base['version']=='base' and base['shorts']==2 and tuned['shorts']==0
    def board(r):return asdict(layout(raw,list(map('ABCD'.index,r['commands']))))
    data=dict(base=board(base),tuned=board(tuned),hits=base['collisions'],test={},fields=raw['fields'])
    for split in ('test','wide'):
        data[split]={arm:[m["kicad_pass"] for m in read('results/'+split+'_drc.json') if m['version']==arm] for arm in ('base','tuned')}
    data['repaired']=copy.deepcopy(data['base'])
    report=read('results/repair_bench/own_test_003/report.json')
    assert report['status']=='corrected'
    for c in report['chosen']:
        name=c['net'];p=c['points']
        path=data['repaired']['paths'][name]
        a=path.index(tuple(p[0]));b=path.index(tuple(p[-1]))
        assert b==a+1
        path[a:b+1]=p
    data['ops']={op['net']:op for op in report['edits']}
    data['changes']=report['chosen']
    bench=read('results/repair_bench/summary.json')
    data['batch']=bench['records']
    history=read('reference/run.json')
    data['curve']=[history['setup']['base']['nll']]+[q['val']['nll'] for q in history["history"]]
    assert min(range(len(data['curve'])),key=data['curve'].__getitem__)==13
    geo=read('data/instructions/geometry.json')[28]
    recs=[r for r in read('results/instructions/router_decisions.json') if r['index'] in (912,913)]
    data['req']=recs
    for r,tag in zip(recs,('north','south')):
        answer=r['answer']
        assert r['net']=='SIG5' and r['physical_ok'] and r['intent_ok'] and answer['width_mm']==.2
        plan=[next(i for i,v in enumerate(f) if 'X' not in v) for f in geo['fields']]
        plan[8:10]=answer['rows']
        data[tag]=asdict(layout(geo,plan,[.2]*8))
    intent=read('results/instructions/router_summary.json')
    data['intent']=[intent["fresh"]['typed_'+k]['intent']['ok'] for k in ['raw','exact','ngram']]
    assert data['intent']==[328,389,453] and intent['boards_fresh']['correct']==17
    Path("evidence.json").write_text(json.dumps(data,separators=(',',':'),ensure_ascii=False),encoding='utf8')
    print('Motion inputs from',raw['id'],data['ops']['SIG5']['order'],data['fields'][7],len(data["batch"]),data['intent'])
if __name__=='__main__':build()
