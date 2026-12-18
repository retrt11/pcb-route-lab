"""Recreate three highlighted SIG1 alternatives from the published challenge board geometry."""
from pathlib import Path
from dataclasses import asdict
import json,sys
root=next(p for p in (Path('../..'),Path('../../pcb-route-lab')) if (p/'src/board.py').exists())
sys.path.insert(0,str(root/'src'))
from board import layout
board=json.loads((root/'data/challenge/boards.json').read_text(encoding='utf8'))[0]
cmd=[next(k for k,row in enumerate(f) if 'X' not in row) for f in board['fields']]
choices={}
for c,rows in [('A',[0,1]),('B',[1,2]),('C',[1,1])]:
    cmd[:2]=rows
    choices[c]=asdict(layout(board,cmd,[.2]*8))
Path('choices.json').write_text(json.dumps(choices,ensure_ascii=False),encoding='utf8')
for n,g in choices.items(): print(n,g['paths']['SIG1'][:9])
