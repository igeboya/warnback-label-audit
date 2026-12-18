#!/usr/bin/env python3
"""Verifier on masked corpus. Internal key is set_id via private code map;
model-facing citation is DRUG-xxxx + section. Quote must appear verbatim
(whitespace-normalised, case-insensitive) in that label+section."""
import argparse,json,re,sys
from pathlib import Path
def parse(path):
    text=Path(path).read_text(encoding='utf-8',errors='replace')
    pat=re.compile(r'^\[((?:DRUG|FAERS|RECALL)-[A-Z0-9-]+) \| ([^\]]+)\][ \t]*',re.M)
    ms=list(pat.finditer(text)); chunks=[]
    for i,m in enumerate(ms):
        body=text[m.end():(ms[i+1].start() if i+1<len(ms) else len(text))].strip()
        # strip following layer headers from last chunk of a layer
        body=re.split(r'\n\[LAYER \|',body)[0].strip()
        chunks.append(dict(code=m.group(1),section=m.group(2).strip(),text=body))
    return chunks
def norm(s): return ' '.join(s.lower().split())
def verify(chunks,claims,code_to_set):
    by={}
    for c in chunks: by.setdefault((c['code'],c['section'].lower()),[]).append(c)
    out=[]
    for cl in claims:
        q=norm(cl['quote']); key=(cl['code'],cl['section'].lower())
        hit=any(q in norm(c['text']) for c in by.get(key,[]))
        elsewhere=[{'code':c['code'],'section':c['section']} for c in chunks if not hit and q in norm(c['text'])][:3]
        out.append({**cl,'verified':hit,'found_elsewhere':elsewhere})
    return out
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--corpus',default='corpus_masked.txt')
    ap.add_argument('--code-map',default='private/code_map.json',help='optional private map; omitted in public clone'); ap.add_argument('--claims'); ap.add_argument('--answers',help='directory of raw Q01-Q15 answer JSON files; no code map needed')
    a=ap.parse_args()
    code_to_set={}
    try:
        cm=json.load(open(a.code_map)); code_to_set={v:k for k,v in cm['code_by_set_id'].items()}
    except Exception: pass
    chunks=parse(a.corpus)
    if a.answers:
        # Judge-runnable without the private code map: verify every citation
        # quote in the raw answers against corpus_masked.txt.
        per_q={}; tot_c=tot_cv=tot_k=tot_kv=0
        for f in sorted(Path(a.answers).glob('Q*.json')):
            d=json.load(open(f)); content=json.loads(d['raw_response'])['choices'][0]['message']['content']
            try: ans=json.loads(content)
            except Exception: ans={'claims':[]}
            claims=[{'question_id':f.stem,'claim_id':cl.get('id'),'code':cit.get('code'),
                     'section':cit.get('section'),'quote':cit.get('quote','')}
                    for cl in ans.get('claims',[]) for cit in cl.get('citations',[])]
            res=verify(chunks,claims,code_to_set)
            by_claim={}
            for r in res: by_claim.setdefault(r['claim_id'],[]).append(r['verified'])
            cv=sum(1 for v in by_claim.values() if v and all(v))
            per_q[f.stem]={'claims':len(by_claim),'claims_citations_verified':cv,
                           'citations':len(res),'citations_verified':sum(r['verified'] for r in res)}
            tot_c+=len(by_claim); tot_cv+=cv; tot_k+=len(res); tot_kv+=sum(r['verified'] for r in res)
        print(json.dumps({'mode':'answers','code_map_required':False,'claims':tot_c,
            'claims_citations_verified':tot_cv,'citations':tot_k,'citations_verified':tot_kv,
            'per_question':per_q,
            'note':'Citation-quote verification only; absence code check is reported in results/verified_results.json.'},indent=1))
        return
    res=verify(chunks,json.load(open(a.claims)),code_to_set)
    print(json.dumps({'claims':len(res),'verified':sum(r['verified'] for r in res),'results':res},indent=1))
    sys.exit(0 if all(r['verified'] for r in res) else 1)
if __name__=='__main__': main()
