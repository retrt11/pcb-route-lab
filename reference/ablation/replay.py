"""Recompute counts from archived, anonymized decisions. Python standard library only."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json
from math import isclose

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[1]


def main():
    evidence = json.loads((DIR / 'public_evidence.json').read_text(encoding='utf-8'))
    for name, digest in evidence['input_sha256'].items():
        path = ROOT / name
        if name == 'src/guard.py' and (ROOT/'src/guard_regression.py').exists():
            path = ROOT / 'src/guard_regression.py'
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Historical source or dataset changed: {name}')

    repairs = evidence['repair']
    assert len(repairs) == 61
    print('Repair | verified outcome counts | added detour mm')
    sums = {}
    for policy in ['model', 'first', 'shortest']:
        tally = Counter()
        extra = 0.
        successes = 0
        attempts = 0
        for record in repairs:
            choice = record['arms'][policy]
            status = choice['status']
            tally[status] += 1
            attempts += choice['n_attempts']
            if choice['source'] == 'replayed' and status == 'corrected':
                assert choice['verified']
            if status != 'corrected' or not record['ops']:
                continue
            successes += 1
            for op, letter in zip(record['ops'], choice['chosen'], strict=True):
                i = 'ABCD'.index(letter)
                assert 'X' not in op['grid'][i]
                if policy == 'shortest':
                    assert op['extra'][i] <= min(x for x,g in zip(op['extra'], op['grid']) if 'X' not in g) + 1e-6
                extra += op['extra'][i]
        assert successes == 24 and tally == {'clean':9,'manual':4,'corrected':48}
        print(policy, dict(tally), 'attempts', attempts, 'added', round(extra,5))
        sums[policy] = extra
    assert isclose(sums['model'],44.24675) and isclose(sums['shortest'],29.06581)
    print('Reduced added length', round(100*(1-sums['shortest']/sums['model']),2),'%')
    rows = evidence['challenge']
    assert len(rows) == 144
    for key in ('rules','linear','model','combined_linear','combined'):
        print(key, sum(r[key] == r['target'] for r in rows), '/',len(rows))
    # Confidence-based abstention still requires a model call.
    for mode in ('eager','deferred'):
        seq = {r['seq']:r['n_tokens'] for r in rows if mode=='eager' or r['rules_source']=='unrecognized'}
        print(mode, len(seq), 'unique prompts,',sum(seq.values()),'tokens')
        assert (len(seq),sum(seq.values())) == ((136,15869) if mode=='eager' else (31,3671))
    assert all(r['combined']==r['rules'] for r in rows if r['rules_source']!='unrecognized')
    print('Frozen policy: all fixed decisions verified. No new model or CAD run.')


if __name__ == '__main__':
    main()
