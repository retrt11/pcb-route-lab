"""Small, editable, local PCB memory. No answer labels or per-board keys are stored."""
import re,json,unicodedata,math,collections,hashlib
from pathlib import Path
MEMORY=Path(__file__).resolve().parents[1]/"data"/"pcb_memory.json"
def normalize(q):
    s=unicodedata.normalize("NFKC",q).lower()
    return ''.join(x for x in s if x.isalnum())
def grams(q):
    s=normalize(q)
    return {s[i:i+k] for k in (2,3) for i in range(len(s)-k+1)}
class Experience:
    def __init__(self,path=MEMORY):
        self.path=Path(path);raw=self.path.read_bytes();doc=json.loads(raw)
        self.digest=hashlib.sha256(raw).hexdigest()
        self.rules=doc['rules'];self.rev=doc['revision']
        self.minimum=doc["minimum_score"];self.lead=doc['minimum_lead']
        assert len({r['id'] for r in self.rules})==len(self.rules)
        assert len({normalize(r['name']) for r in self.rules})==len(self.rules)
        self.postings=collections.defaultdict(set)
        self.ng=[grams(r['name']) for r in self.rules]
        for i,g in enumerate(self.ng):
            for key in g:self.postings[key].add(i)
        self.idf={key:1+math.log((1+len(self.rules))/(1+len(s))) for key,s in self.postings.items()}
    def lookup(self,query,mode='ngram'):
        assert mode in ('raw','exact','ngram')
        evidence=dict(mode=mode,matched=None,version=self.rev,score=0.,gap=0.,reason='off',note=None)
        if mode=="raw":return evidence
        q=normalize(query);g=grams(q)
        if not g:return dict(evidence,reason='no_key')
        candidates=set(i for k in g for i in self.postings.get(k,()))
        if not candidates:return dict(evidence,reason='no_overlap')
        def mass(tokens):return sum(self.idf.get(k,2.) for k in sorted(tokens))
        def calc(i):
            name=normalize(self.rules[i]['name'])
            if q==name:return 1.
            if mode=='exact':return 0.
            n=self.ng[i]
            return 2*mass(g&n)/(mass(g)+mass(n))
        ranked=sorted([(calc(i),i) for i in candidates],reverse=True)
        high,i=ranked[0];runner=ranked[1][0] if len(ranked)>1 else 0.
        evidence.update(score=round(high,4),gap=round(high-runner,4))
        if high<self.minimum:return dict(evidence,reason="weak")
        if high-runner<self.lead:return dict(evidence,reason="ambiguous")
        r=self.rules[i]
        return dict(evidence,matched=r["id"],reason="accepted",note=r["note"],project=r["name"])
    def list_hits(self,q):
        return {m:self.lookup(q,m) for m in ("raw","exact","ngram")}
if __name__=="__main__":
    import sys
    lib=Experience()
    for query in sys.argv[1:]:print(json.dumps(lib.list_hits(query),ensure_ascii=False,indent=2))
