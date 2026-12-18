#!/usr/bin/env python3
"""Entry 3 FDA masked labels on SubQ Savant. Pattern reused from Apollo
run_apollo_savant.py: dry-run by default, --execute for live calls,
one question per call, resume by skipping existing raw answers, never overwrite.
API key only from SUBQ_API_KEY environment variable. Never written to disk/log."""
import argparse,hashlib,json,os,sys,time
from datetime import datetime,timezone
from pathlib import Path
import requests
BASE_URL="https://api.subq.ai/v1/chat/completions"; MODEL="subq-savant-1.4"; LIMIT=4_194_304
QUESTIONS={
"Q01":"Which drug pairs warn about each other in their interaction or contraindication sections? For each pair, quote both directions.",
"Q02":"Which drug class has the most members that mention the same other class, and does that other class mention them back?",
"Q03":"Which drugs name the same serious risk in their boxed warnings, and does each label name that risk back in the same terms?",
"Q04":"Which pairs are asymmetric in severity, where one label says do not combine and the partner label only says use with caution?",
"Q05":"Which drugs contraindicate another class, while no label in that class mentions the drug or its class at all?",
"Q06":"Which drug interaction sections name a specific active ingredient code, while that ingredient label is silent about the interaction?",
"Q07":"Which pregnancy warnings name a specific fetal risk that same class drugs do not mention at all?",
"Q08":"Which same class drugs differ in boxed warning severity for the same risk, from contraindicated down to caution?",
"Q09":"Which adverse events appear in the FAERS pool for drugs whose label warns about that event, and in what words does the label name it? Descriptive pool only, no causal or quantitative claim.",
"Q10":"Which drug recalls were for a reason already warned about on the label itself, and which recall reasons appear nowhere on the label? Descriptive pool only.",
"Q11":"Which OTC or Rx labels without a boxed warning carry warnings as severe as boxed warning drugs, and which boxed warning labels use the softest wording?",
"Q12":"Which drugs differ sharply from their same class peers in warnings for children, older adults, or kidney and liver impairment?",
"Q13":"Which adverse events appear in FAERS reports but nowhere on the drug label in this corpus, and do same class labels mention them? Descriptive pool only.",
"Q14":"Which drug pairs disagree on combining or spacing doses, where one label allows it and the other says do not?",
"Q15":"Name the 5 most surprising drug relations that were not asked about. Each needs quotes in both directions, or a documented absence of a mention back."}
SYSTEM=("You answer using ONLY the masked FDA label corpus provided. Drug names are replaced with codes DRUG-xxxx; drug class names are left visible. "
"Use masked codes only; naming a real drug is invalid. Absence means absent from the corpus as provided. "
"Every claim needs verbatim quotes copied character for character, each with label code and section exactly as in the marker [DRUG-xxxx | section]. "
"FAERS and recall layers are a descriptive pool: no causal or quantitative claims. "
"Keep reasoning brief. Return at most 5 claims, short quotes under 25 words each. Return valid JSON only: {\"question_id\":\"Q01\",\"answer\":\"short prose\",\"not_found\":false,\"claims\":[{\"id\":\"c1\",\"statement\":\"one claim, codes only\",\"relation_type\":\"reciprocal|one_way|absence|wording_difference|event_match|discovery\",\"citations\":[{\"code\":\"DRUG-0001\",\"section\":\"boxed_warning\",\"quote\":\"verbatim\"}],\"absence_check\":\"labels searched, no mention back found, or empty\",\"confidence\":\"high|medium|low\"}]}")
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def call(key,messages,max_tokens,timeout=1800):
    last=None
    for attempt in range(1,7):
        try:
            r=requests.post(BASE_URL,headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},
                json={"model":MODEL,"messages":messages,"max_tokens":max_tokens,"temperature":1},timeout=timeout)
            return r.status_code,r.text
        except Exception as e:
            last=e; print("connection error attempt",attempt,type(e).__name__,flush=True); time.sleep(min(60,10*attempt))
    raise last
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--corpus',default='corpus_masked.txt')
    ap.add_argument('--out',default='answers'); ap.add_argument('--execute',action='store_true')
    ap.add_argument('--questions',default='all',help='all, calibration, or Q01,Q02')
    a=ap.parse_args(); corpus=Path(a.corpus); out=Path(a.out); out.mkdir(exist_ok=True)
    text=corpus.read_text(encoding='utf-8')
    qids=list(QUESTIONS) if a.questions=='all' else (['Q10'] if a.questions=='calibration' else a.questions.split(','))
    print(json.dumps({'mode':'execute' if a.execute else 'dry-run','corpus_bytes':corpus.stat().st_size,'corpus_sha256':sha(corpus),'questions':qids,'limit':LIMIT}))
    if not a.execute:
        print('dry-run: 0 API calls'); return
    key=os.environ.get('SUBQ_API_KEY','').strip()
    if not key: sys.exit('SUBQ_API_KEY not set in environment')
    for qid in qids:
        dest=out/f'{qid}.json'
        if dest.exists(): print(qid,'exists, resume skip'); continue
        max_tokens=256 if a.questions=='calibration' else 65536
        msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":text+f"\n\nQUESTION {qid}: {QUESTIONS[qid]}"}]
        t0=time.time(); status,body=call(key,msgs,max_tokens)
        rec={'question_id':qid,'status':status,'elapsed_s':round(time.time()-t0,1),'max_tokens':max_tokens,
             'corpus_sha256':sha(corpus),'saved_at':datetime.now(timezone.utc).isoformat(),'raw_response':body}
        try:
            usage=json.loads(body).get('usage',{}); rec['usage']=usage
            print(qid,'status',status,'usage',usage); print(body[:1000]) if status!=200 else None
        except Exception: print(qid,'status',status,'usage unparsable, raw saved')
        tmp=dest.with_suffix('.tmp'); tmp.write_text(json.dumps(rec,indent=1),encoding='utf-8'); tmp.rename(dest)
if __name__=='__main__': main()
