#!/usr/bin/env python3
import json,re,math,csv,shutil,hashlib
from pathlib import Path
from collections import Counter,defaultdict
BASE=Path(__file__).parent; REPO=BASE/'repo-warnback'
if REPO.exists(): shutil.rmtree(REPO)
(REPO/'results').mkdir(parents=True); (REPO/'answers').mkdir(); (REPO/'scripts').mkdir()
# parse corpus
text=(BASE/'corpus_masked.txt').read_text(encoding='utf-8',errors='replace')
pat=re.compile(r'^\[((?:DRUG|FAERS|RECALL)-[A-Z0-9-]+) \| ([^\]]+)\][ \t]*',re.M); ms=list(pat.finditer(text)); chunks=[]
for i,m in enumerate(ms):
 body=text[m.end():(ms[i+1].start() if i+1<len(ms) else len(text))].strip(); body=re.split(r'\n\[LAYER \|',body)[0].strip()
 chunks.append(dict(code=m.group(1),section=m.group(2).strip(),text=body))
def norm(s): return ' '.join(str(s).lower().split())
norm_chunks=[norm(c['text']) for c in chunks]
by=defaultdict(list)
for i,c in enumerate(chunks): by[(c['code'],c['section'].lower())].append(i)
cm=json.load(open(BASE/'private/code_map.json'))
code_name={}
for sid,v in cm['labels'].items(): code_name[v['code']]=(v.get('generic_name') or v.get('brand_name') or v['code']).title()
for name,code in cm.get('extra_drug_codes',{}).items():
 if code not in code_name: code_name[code]=name.title()
# questions from run script
src=(BASE/'run_fda_savant.py').read_text(); qblock=src[src.index('QUESTIONS={'):src.index('}\nSYSTEM')+1]; QUESTIONS=eval(qblock.split('=',1)[1])
# unmasked detection: known names in claim text (exclude common, short)
names=sorted([n for n in cm['name_to_code'] if len(n)>=6 and n not in cm['common_words_not_masked']],key=len,reverse=True)
name_pat=re.compile(r'\b('+'|'.join(re.escape(n) for n in names[:4000])+r')\b',re.I) if names else None
corpus_low=text.lower()

def grep_labels(codes,terms):
 hits=[]
 for code in codes:
  for c in chunks:
   if c['code']!=code: continue
   for t in terms:
    n=len(re.findall(r'\b'+re.escape(t)+r'\b',c['text'],re.I))
    if n: hits.append({'code':code,'section':c['section'],'term':t,'count':n})
 return hits
ABSENCE_BOUNDARY='Deterministic check by masked code / exact term over every section of the searched labels. Mentions by drug class name are not checked.'
ABSENCE_SPECS={
 ('Q02','c1'):dict(kind='reciprocal component',searched_labels=['DRUG-0003'],terms=['benzodiazepines'],note='No silent label asserted; opioid-side class warning only.'),
 ('Q02','c2'):dict(kind='reciprocal component',searched_labels=['DRUG-0121'],terms=['opioids'],note='No silent label asserted; benzodiazepine-side class warning only.'),
 ('Q04','c1'):dict(kind='asymmetry',searched_labels=['DRUG-0147'],terms=['DRUG-0350'],note='Asymmetry, not absence; both directions cited.'),
 ('Q04','c2'):dict(kind='asymmetry',searched_labels=['DRUG-0147'],terms=['DRUG-0076'],note='Asymmetry, not absence; partner named by mechanism/class in cited text, not code.'),
 ('Q04','c3'):dict(kind='asymmetry',searched_labels=['DRUG-0147'],terms=['DRUG-0207'],note='Asymmetry, not absence; both directions cited.'),
 ('Q05','c1'):dict(kind='absence',searched_labels=['DRUG-0279','DRUG-0156','DRUG-0251','DRUG-0253','DRUG-0235'],terms=['DRUG-0056'],note='None of the 5 listed anticoagulant labels mentions DRUG-0056 (exact code; neuraxial wording not checked). DRUG-1554 has no label marker in corpus (ingredient/class code only); searched labels are the five named in model absence_check.'),
 ('Q06','c1'):dict(kind='absence',searched_labels=['DRUG-0314'],terms=['DRUG-0030'],note='Silent label searched for naming drug code.'),
 ('Q06','c2'):dict(kind='absence',searched_labels=['DRUG-0011'],terms=['DRUG-0053'],note='Silent label searched for naming drug code.'),
 ('Q07','c2'):dict(kind='absence',searched_labels=['DRUG-0156','DRUG-0251','DRUG-0253','DRUG-0235','DRUG-0263','DRUG-0269','DRUG-0374'],terms=['embryopathy','chondrodysplasia punctata'],note='Exact fetal-risk terms in listed labels.'),
 ('Q10','c3'):dict(kind='absence',searched_labels=sorted({c['code'] for c in chunks if c['code'].startswith('DRUG-')}),terms=['sterility assurance','sterility-assurance'],note="Searched terms: sterility assurance, sterility-assurance. Searched all 974 labels for the exact phrase; 'sterility' alone not counted because labels use it for infertility. Exact-term check: synonyms are not checked."),
 ('Q13','c3'):dict(kind='absence',searched_labels=['DRUG-0001','DRUG-0012','DRUG-0011','DRUG-0017','DRUG-0368'],terms=['MICROCEPHALY','PELVIC KIDNEY'],note='Searched terms: MICROCEPHALY, PELVIC KIDNEY. Exact FAERS terms in listed labels. Exact-term check: synonyms are not checked.'),
}

results=[]; per_q={}; models=set()
for qid in [f'Q{i:02d}' for i in range(1,16)]:
 d=json.load(open(BASE/'answers'/f'{qid}.json')); raw=json.loads(d['raw_response']); models.add(raw.get('model')); content=raw['choices'][0]['message']['content']
 try: ans=json.loads(content)
 except: ans={'question_id':qid,'answer':content,'claims':[]}
 claims=[]
 for cl in ans.get('claims',[]):
  cits=[]
  for cit in cl.get('citations',[]):
   q=norm(cit.get('quote','')); key=(cit.get('code'),str(cit.get('section','')).lower())
   hit=bool(q) and any(q in norm_chunks[i] for i in by.get(key,[]))
   elsewhere=[]
   if not hit and q:
    for i,c in enumerate(chunks):
     if q in norm_chunks[i]: elsewhere.append({'code':c['code'],'section':c['section']})
     if len(elsewhere)>=3: break
   if hit: diag='verified'
   elif elsewhere and any(e['code']==cit.get('code') for e in elsewhere): diag='wrong_section'
   elif elsewhere: diag='wrong_label'
   else: diag='not_found'
   cits.append({**cit,'verified':hit,'diagnosis':diag,'found_elsewhere':elsewhere,'drug_name':code_name.get(cit.get('code'),cit.get('code'))})
  claim_text=cl.get('statement','')+' '+ans.get('answer','')
  unmasked=[]
  if name_pat:
   for m in name_pat.finditer(claim_text):
    n=m.group(1).upper()
    if n not in unmasked: unmasked.append(n)
  spec=ABSENCE_SPECS.get((qid,cl.get('id'))); absence=None
  if spec:
   hits=grep_labels(spec['searched_labels'],spec['terms'])
   status=('pass_no_mention_found' if not hits else 'fail_mention_found') if spec['kind']=='absence' else ('mention_back_found_by_code' if hits else 'mention_back_absent_by_code') if spec['kind']=='asymmetry' else 'not_applicable_no_silent_label_asserted'
   absence={'kind':spec['kind'],'status':status,'searched_labels':spec['searched_labels'],'searched_terms':spec['terms'],'hits':hits,'note':spec['note'],'boundary':ABSENCE_BOUNDARY}
  verified=bool(cits) and all(c['verified'] for c in cits) and not (absence and absence['status']=='fail_mention_found')
  claims.append({**cl,'citations':cits,'verified':verified,'unmasked_mentions':unmasked,'absence_code_check':absence,
                 'codes':sorted(set(re.findall(r'DRUG-\d{4}',cl.get('statement','')+' '+' '.join(c.get('code','') for c in cits))))})
 per_q[qid]={'question':QUESTIONS[qid],'answer':ans.get('answer',''),'claims':len(claims),
   'claims_verified':sum(c['verified'] for c in claims),'citations':sum(len(c['citations']) for c in claims),
   'citations_verified':sum(x['verified'] for c in claims for x in c['citations']),
   'usage':d.get('usage',{}),'status':d.get('status')}
 results.append({'question_id':qid,'question':QUESTIONS[qid],'answer':ans.get('answer',''),'claims':claims,'usage':d.get('usage',{})})
 shutil.copy(BASE/'answers'/f'{qid}.json',REPO/'answers'/f'{qid}.json')
summary={'questions':15,'claims':sum(v['claims'] for v in per_q.values()),'claims_verified':sum(v['claims_verified'] for v in per_q.values()),
 'citations':sum(v['citations'] for v in per_q.values()),'citations_verified':sum(v['citations_verified'] for v in per_q.values()),'per_question':per_q}
diag=Counter(x['diagnosis'] for r in results for c in r['claims'] for x in c['citations'])
summary['diagnosis']=dict(diag); summary['unmasked_mentions_mapped_names_only']=sorted(set(n for r in results for c in r['claims'] for n in c['unmasked_mentions']))
summary['model_from_raw_response']=sorted(m for m in models if m)
summary['absence_code_check']={'claims_checked':sum(1 for r in results for c in r['claims'] if c['absence_code_check']),'absence_pass':sum(1 for r in results for c in r['claims'] if c['absence_code_check'] and c['absence_code_check']['status']=='pass_no_mention_found'),'absence_fail':sum(1 for r in results for c in r['claims'] if c['absence_code_check'] and c['absence_code_check']['status']=='fail_mention_found'),'silence_fully_verified':sum(1 for r in results for c in r['claims'] if c['absence_code_check'] and c['absence_code_check']['kind']=='absence' and c['absence_code_check']['status']=='pass_no_mention_found' and c['verified']),'absence_code_pass_citation_failed':[r['question_id']+' '+c['id'] for r in results for c in r['claims'] if c['absence_code_check'] and c['absence_code_check']['kind']=='absence' and c['absence_code_check']['status']=='pass_no_mention_found' and not c['verified']],'boundary':ABSENCE_BOUNDARY+' Exact-term checks do not check synonyms.'}
summary['verifier_correction']={'previous_claims_verified':38,'previous_citations_verified':63,'corrected_claims_verified':summary['claims_verified'],'corrected_citations_verified':summary['citations_verified'],'reason':'Initial verifier indexed only DRUG- markers. Q13 c1 and c3 cite FAERS-24796202 adverse_event; both quotes are present verbatim in corpus_masked.txt. Parser now indexes DRUG, FAERS and RECALL markers and verification was rerun without rerunning Savant. Q09 failures checked the same way remain failures.'}
# BM25
TOK=re.compile(r'[a-z0-9]+'); drug_chunks=[c for c in chunks if c['code'].startswith('DRUG-')]; docs=[TOK.findall(c['text'].lower()) for c in drug_chunks]; tf=[Counter(d) for d in docs]; dl=[len(d) for d in docs]; avg=sum(dl)/len(dl)
df=Counter()
for d in docs: df.update(set(d))
idf={t:math.log(1+(len(drug_chunks)-f+.5)/(f+.5)) for t,f in df.items()}; post=defaultdict(list)
for i,c in enumerate(tf):
 for t in c: post[t].append(i)
def search(query,top=500):
 scores=Counter()
 for t in TOK.findall(query.lower()):
  if t not in idf: continue
  for i in post[t]:
   f=tf[i][t]; scores[i]+=idf[t]*f*2.5/(f+1.5*(.25+.75*dl[i]/avg))
 return scores.most_common(top)
bm25={}
for qid,q in QUESTIONS.items():
 ranked=search(q,500); bm25[qid]=[{'rank':r+1,'code':drug_chunks[i]['code'],'section':drug_chunks[i]['section'],'score':round(s,4)} for r,(i,s) in enumerate(ranked[:50])]
# QC-reviewed relation-pair instances (19), retained as defined pair set; corrected Q13 event/absence claims are not added as relation-pair instances.
pairs=[['Q01','DRUG-0007','DRUG-0044'],['Q02','DRUG-0003','DRUG-0121'],['Q03','DRUG-0002','DRUG-0007'],['Q04','DRUG-0076','DRUG-0147'],['Q04','DRUG-0147','DRUG-0207'],['Q04','DRUG-0147','DRUG-0350'],['Q05','DRUG-0056','DRUG-1554'],['Q06','DRUG-0011','DRUG-0053'],['Q06','DRUG-0030','DRUG-0314'],['Q10','DRUG-0003','DRUG-0405'],['Q12','DRUG-0006','DRUG-0053'],['Q12','DRUG-0017','DRUG-0047'],['Q13','DRUG-0001','DRUG-0019'],['Q14','DRUG-0013','DRUG-0350'],['Q14','DRUG-0060','DRUG-1264'],['Q15','DRUG-0013','DRUG-0041'],['Q15','DRUG-0013','DRUG-0350'],['Q15','DRUG-0060','DRUG-1264'],['Q15','DRUG-0121','DRUG-0350']]
TOKENS_PER_CHUNK=round(3721261/len(drug_chunks))
sweep=[]
for k in [50,100,250,500]:
 intact=0; details=[]
 for qid,a,b in pairs:
  ranked=search(QUESTIONS[qid],500); present={drug_chunks[i]['code'] for i,s in ranked[:k]}; ok=a in present and b in present; intact+=ok
  details.append({'question_id':qid,'pair':[a,b],'intact':ok})
 no15=[d for d in details if d['question_id']!='Q15']; sweep.append({'cutoff_chunks':k,'approx_tokens':k*TOKENS_PER_CHUNK,'pairs':len(pairs),'pairs_intact':intact,'pct':round(100*intact/len(pairs),1) if pairs else 0,'without_q15_pairs':len(no15),'without_q15_intact':sum(d['intact'] for d in no15),'details':details})
summary['bm25']={'chunks':len(drug_chunks),'labels':len(set(c['code'] for c in drug_chunks)),'tokens_per_chunk_approx':TOKENS_PER_CHUNK,'pair_instances':len(pairs),'unique_pairs':len(set(tuple(p[1:]) for p in pairs)),'sweep':[{k:v for k,v in s.items() if k!='details'} for s in sweep]}
json.dump({'summary':summary,'results':results},open(REPO/'results'/'verified_results.json','w'),indent=1)
json.dump({'bm25_top50':bm25,'sweep':sweep,'pairs':pairs,'method':'Retrieval coverage test. BM25 query is question text only. Pair instances selected from Savant claims that passed verification at QC review. One BM25 variant, not iterative retrieval.'},open(REPO/'results'/'bm25_results.json','w'),indent=1)
with open(REPO/'results'/'cutoff_sweep.csv','w',newline='') as f:
 w=csv.writer(f); w.writerow(['cutoff_chunks','approx_tokens','pairs','pairs_intact','pct','without_q15_pairs','without_q15_intact']); [w.writerow([s['cutoff_chunks'],s['approx_tokens'],s['pairs'],s['pairs_intact'],s['pct'],s['without_q15_pairs'],s['without_q15_intact']]) for s in sweep]
with open(REPO/'results'/'claims.csv','w',newline='') as f:
 w=csv.writer(f); w.writerow(['question_id','claim_id','check_kind','verified','codes','drug_names','statement','absence_status','searched_terms','absence_code_check','absence_display','unmasked_mentions_mapped_only'])
 for r in results:
  for c in r['claims']:
   ac=c['absence_code_check']; acs='' if not ac else f"kind={ac['kind']}; {ac['status']}; searched={','.join(ac['searched_labels'][:8])}{'...' if len(ac['searched_labels'])>8 else ''}; terms={','.join(ac['searched_terms'])}; hits={len(ac['hits'])}"
   w.writerow([r['question_id'],c.get('id'),ac['kind'] if ac else '',c['verified'],' '.join(c['codes']),'; '.join(code_name.get(x,x) for x in c['codes']),c.get('statement',''),ac['status'] if ac else '',', '.join(ac['searched_terms']) if ac else '',acs,ac['note'] if ac else '','; '.join(c['unmasked_mentions'])])
# web data decode names only
web_results=[{**r,'claims':[{k:v for k,v in c.items() if k!='relation_type'} for c in r['claims']]} for r in results]
web={'summary':summary,'results':web_results,'names':{k:code_name[k] for k in sorted(set(x for r in results for c in r['claims'] for x in c['codes'])) if k in code_name}}
json.dump(web,open(REPO/'results'/'web_data.json','w'))
print(json.dumps(summary,indent=1))
