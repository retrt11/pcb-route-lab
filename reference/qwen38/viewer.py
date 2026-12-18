"""Build a local, stand-alone, offline inspector for ground-truth and generated routes."""
from pathlib import Path
import json,sys
from grade import spec,plan,layout,read,np,Experience
from board import LINE_Y
LAB=spec.PROJ
qs=spec.read('data/challenge/requests.json')
boards=spec.read('data/challenge/boards.json')
db=Experience(LAB/'data/challenge/library.json')
m=read('metrics_verified.json')
arms=['dense27_challenge_ngram','flash_next_challenge_ngram','trained35','dense27_guard','flash_next_guard','trained35_guarded','dense27_challenge_raw','flash_next_challenge_raw','rule']
data={name:read('checks/'+name+'.json')['decisions'] for name in arms}
metrics=[m['dense27']['challenge_ngram'],m['flash_next']['challenge_ngram'],m['trained35'],m['dense27']['frozen_rules_then_greedy'],m['flash_next']['frozen_rules_then_greedy'],m['trained35_guarded'],m['dense27']['challenge_raw'],m['flash_next']['challenge_raw'],m['rule']]
def path_for(b,j,label,ans):
    if ans['status']!='route':return None
    cmd=[0]*16
    cmd[j*2:j*2+2]=ans['rows']
    poly=layout(b,cmd).paths[label]
    return [[round(x,5),round(y-LINE_Y(j),5)] for x,y in poly]
rows=[]
for i,q in enumerate(qs):
    b=boards[q['board']];j=q['channel'];fields=b['fields'][j*2:j*2+2]
    h=db.lookup(q['project'],'ngram')
    base=layout(b,[0]*16)
    goal=plan(fields,q['target'],np.zeros((2,4)),q['text'])
    def extract(xys):return [(round(x,4),round(y-LINE_Y(j),4)) for x,y in xys if abs(y-LINE_Y(j))<2]
    def rec(o):
        assert o['idx']==i and o['target']==q['target']
        a=o['answer']
        return dict(pred=o['pred'],correct=o['correct'],ok=o['ok'],path=path_for(b,j,q['net'],a),
           width=a.get('width_mm'),reason=a.get('reason',''),r=a.get('rows'))
    rows.append(dict(idx=i,board=q['board']+1,net=q['net'],group=q['group'],project=q['project'],text=q['text'],gold=q['target'],
        value=h['note'],match=h['matched'],vias=extract(base.vias),pads=extract(base.bottom),
        ref=path_for(b,j,q['net'],goal),out=[rec(data[k][i]) for k in arms]))
for j,k in enumerate(arms):
    assert sum(r['out'][j]['correct'] for r in rows)==metrics[j]['answers']
    assert sum(r['out'][j]['ok'] for r in rows)==metrics[j]['physical']
obj=json.dumps(dict(rows=rows,metrics=metrics),ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
page=Path('viewer.template.html').read_text(encoding='utf8').replace('__SOURCE__',obj)
Path('逐题看走线.html').write_text(page,encoding='utf8')
print('Verified',len(rows),'cases x',len(arms),'systems,',len(page),'characters')
