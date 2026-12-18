#!/usr/bin/env python3
"""Generate README, web replay, manual audit and run1 evidence from verified results."""
import json, csv, shutil, random
from pathlib import Path
BASE = Path(__file__).resolve().parent
REPO = BASE / 'repo-warnback'
web = json.load(open(REPO / 'results' / 'web_data.json'))
S = web['summary']; B = S['bm25']; results = web['results']

shutil.copy(BASE / 'corpus_masked.txt', REPO / 'corpus_masked.txt')
(REPO / 'scripts').mkdir(exist_ok=True)
for name in ['run_fda_savant.py','check_answers_intake.py','verify_quotes_setid.py','bm25_baseline.py','build_repo.py','finalize_repo.py']:
    shutil.copy(BASE / name, REPO / 'scripts' / name)
(REPO / '.gitignore').write_text('private/\ncode_map.json\n.env\n*.env\n__pycache__/\n')

SEED = 20261218
verified_pool = [(r['question_id'], c) for r in results for c in r['claims'] if c['verified']]
extra_ids = [('Q01','c2'),('Q01','c3'),('Q09','c4'),('Q13','c1'),('Q12','c3')]
headline_ids = [('Q05','c1'),('Q10','c3'),('Q13','c3')]
by_claim = {(r['question_id'], c['id']): c for r in results for c in r['claims']}
# Q06 c1/c2 headline silence claims are already in the random sample below.
rng = random.Random(SEED)
sample = rng.sample(verified_pool, 20)
reserved = set(extra_ids) | set(headline_ids)
seen = {(q, c['id']) for q, c in sample}
if seen & reserved:
    shuffled = verified_pool[:]; rng.shuffle(shuffled)
    replacements = [(q, c) for q, c in shuffled if (q, c['id']) not in seen and (q, c['id']) not in reserved]
    sample = [(q, c) if (q, c['id']) not in reserved else replacements.pop(0) for q, c in sample]
audit_total = len(sample) + len(extra_ids) + len(headline_ids)
with open(REPO / 'results' / 'manual_audit.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['question_id','claim_id','cohort','seed','claim','label','section','correct_partial_wrong','notes','date','reviewer'])
    for cohort, items in [('verified_random_sample', sample),
                          ('specified_originally_failed', [(q, by_claim[(q, cid)]) for q, cid in extra_ids]),
                          ('headline_silence', [(q, by_claim[(q, cid)]) for q, cid in headline_ids])]:
        for qid, c in items:
            cit = c['citations'][0] if c['citations'] else {}
            w.writerow([qid, c['id'], cohort, SEED if cohort == 'verified_random_sample' else 'specified',
                        c.get('statement',''), cit.get('code',''), cit.get('section',''), '', '', '', 'pharmacy graduate review'])
(REPO / 'results' / 'manual_audit_README.md').write_text(f"""# Manual audit rubric

Reviewer: pharmacy graduate review (not licensed pharmacist). Assessment columns are left blank for the author; no one else fills them.

Sample: {audit_total} unique claims. 20 verified claims redrawn before any review with seed {SEED} (the Q13 c1 duplicate with the specified-failed cohort was replaced deterministically from the same seeded shuffle, before any review), plus 5 specified claims that failed in the initial verification (Q01 c2, Q01 c3, Q09 c4, Q13 c1, Q12 c3), plus headline_silence Q05 c1, Q10 c3 and Q13 c3. The other two verified silence claims, Q06 c1 and Q06 c2, are already in the random sample, so all 5 headline silence claims are audited. Q13 c1 passes after the FAERS verifier correction; it is retained to audit whether the original failure was model or tool.

Rubric: correct if the quotes support the stated relation (reciprocal, one-way, or asymmetric); partial if the relation exists but the statement is too strong, for example Q01 c1 is a cross-hypersensitivity contraindication, not a drug interaction; wrong if not supported. Fill label, section, result, notes and date for each row. If review is incomplete at push time, publish only the number actually reviewed, never an empty claim of review.
""")

run1 = {'note': 'Raw empty answer files from run 1 were deleted by the operator before preservation and are not available. This intake record is reconstructed from the run log and intake checker output; no answer text is fabricated.',
 'prompt': 'first prompt, max_tokens 16384, temperature 1',
 'empty_capped': ['Q01','Q03','Q05','Q06','Q07','Q08','Q09','Q10','Q11','Q12','Q14'],
 'ok': {'Q02': {'claims': 4, 'completion_tokens': 5007, 'reasoning_tokens': 4485},
        'Q04': {'claims': 3, 'completion_tokens': 15627, 'reasoning_tokens': 14801},
        'Q13': {'claims': 3, 'completion_tokens': 11274, 'reasoning_tokens': 10513}},
 'zero_claims': ['Q15'],
 'rerun': '12 questions rerun with brief-reasoning prompt, at most 5 claims, quotes under 25 words, max_tokens 65536, automatic retry on connection errors.'}
(REPO / 'answers_run1').mkdir(exist_ok=True)
json.dump(run1, open(REPO / 'answers_run1' / 'run1_intake_record.json', 'w'), indent=1)
(REPO / 'answers_run1' / 'README.md').write_text('# Run 1 evidence\n\n' + run1['note'] + '\n\nSee run1_intake_record.json.\n')

diag_rows = '\n'.join(f"| {k} | {S['diagnosis'].get(k,0)} |" for k in ['verified','wrong_label','wrong_section','not_found'])
q_rows = '\n'.join(f"| {q} | {v['claims_verified']}/{v['claims']} | {v['citations_verified']}/{v['citations']} |" for q, v in S['per_question'].items())
sweep_rows = '\n'.join(f"| {s['cutoff_chunks']} | ~{s['approx_tokens']:,} | {s['pairs_intact']}/{s['pairs']} | {s['pct']}% | {s['without_q15_intact']}/{s['without_q15_pairs']} |" for s in B['sweep'])
readme = f"""# WarnBack: Silent Labels

Some drug labels warn about each other. Some never warn back.

WarnBack reads 425 boxed-warning labels, 543 OTC labels without a boxed warning, 6 Rx labels without a boxed warning, a 1,000-record FAERS pool and 951 recall records in one masked context. Model string confirmed from the raw API responses: `{', '.join(S['model_from_raw_response'])}`. Drug names, brands, generics, salts, plurals, set IDs and firms were masked as DRUG-xxxx codes during the run; class names stayed visible. Names are decoded only in the replay for usefulness. The private code map is not in this repo.

Calibration prompt_tokens: 3,644,927. Masked corpus: 3,721,261 o200k tokens, ratio 0.979.

## Run protocol

Fifteen questions, one call per question, same masked corpus, temperature 1 (the API rejects other values). This was not a single uniform run. Run 1 used max_tokens 16384; 11 answers came back empty with all completion tokens spent on reasoning, Q15 returned zero claims, and only Q02, Q04 and Q13 from that first prompt are in the final answers. The other 12 questions were rerun once with a changed prompt: brief reasoning, at most 5 claims, quotes under 25 words, max_tokens 65536, and automatic retry on connection errors. Raw empty run 1 files were deleted before preservation; the intake record is kept in `answers_run1/` and no answer text is fabricated. No question that produced at least one claim was rerun.

This score measures citation precision, not recall. The prompt capped answers at 5 claims per question, so {S['claims']} claims is the requested bound, not the number of relations in the corpus. Q01 found 3 pairs; that is plainly not every pair in the corpus.

## Verified results

- Claims verified: {S['claims_verified']} / {S['claims']}
- Citations verified: {S['citations_verified']} / {S['citations']}
- Absence code check:
  - {S['absence_code_check']['claims_checked']} claims checked deterministically by kind (absence, asymmetry, reciprocal component; the raw model relation_type is not used as a display label).
  - {S['absence_code_check']['absence_pass']} absence claims passed the code check, {S['absence_code_check']['absence_fail']} failed, and {S['absence_code_check']['silence_fully_verified']} of {S['absence_code_check']['absence_pass']} are fully verified.
  - Q07 c2 passed the code check but its citation failed verification, so it is not counted as a verified silence claim.
  - {S['absence_code_check']['boundary']}
  - Q05 c1, narrowed to what was actually checked: none of the 5 listed anticoagulant labels mentions DRUG-0056 (exact code; neuraxial wording not checked).
  - Q10 c3 searched terms: sterility assurance, sterility-assurance. Searched all 974 labels for the exact phrase; 'sterility' alone not counted because labels use it for infertility.
  - Q13 c3 searched terms: MICROCEPHALY, PELVIC KIDNEY.
  - Exact-term checks miss synonyms.
- Unmasked mentions in claims: none detected against mapped names only. Sampled interaction sections contained unmapped names (primidone, ethosuximide, rufinamide, hydroxynefazodone), so masking is not claimed to be leak-proof for drugs outside the manifests.

Verifier correction, reported openly: the initial verifier indexed only DRUG- markers and scored 38/49 claims and 63/74 citations. Q13 c1 and c3 cite FAERS-24796202 adverse_event and both quotes are present verbatim in the corpus, so the parser was fixed to index DRUG, FAERS and RECALL markers and verification rerun without rerunning Savant, giving {S['claims_verified']}/{S['claims']} claims and {S['citations_verified']}/{S['citations']} citations. Q09 failures were checked the same way and remain failures.

| Citation diagnosis | Count |
|---|---:|
{diag_rows}

Wrong-label citations are real quotes attached to the wrong label, the same long-context failure mode seen in Apollo, and they are shown, not hidden. Q15 c2 is a clean example: the statement says DRUG-0381 while a citation code says DRUG-1381. Q02 c4, the unverified largest-class claim, is not used as a finding anywhere in the web replay, caption or video; it remains visible only as a failed claim.

| Question | Claims verified | Citations verified |
|---|---:|---:|
{q_rows}

A claim counts as verified only when every citation quote appears verbatim, whitespace-normalised and case-insensitive, in the cited masked label and section, and any absence assertion passes the deterministic code check. Internal verification keys labels by set_id; set IDs and manufacturers are not published.

## Retrieval coverage test (BM25)

This is not a BM25 answer-score comparison. BM25 indexed the same masked corpus ({B['chunks']} chunks, {B['labels']} coded labels, about {B['tokens_per_chunk_approx']} tokens per chunk) and the query was the question text only. For {B['pair_instances']} verified Savant relation-pair instances ({B['unique_pairs']} unique pairs; duplicates are DRUG-0013/DRUG-0350 and DRUG-0060/DRUG-1264 across Q14 and Q15), the sweep checks whether both labels survive together in the BM25 shortlist. Pairs were selected from Savant claims that passed verification, and this is one BM25 variant, not iterative retrieval.

At a retrieval budget around a 128k context window (about 100 to 150 chunks), only 1 of 19 pair instances had both labels intact. Only at about 440k tokens did 15 of 19 survive together.

| BM25 cutoff (chunks) | Approx tokens | Pairs intact | Percent | Without Q15 |
|---|---:|---:|---:|---:|
{sweep_rows}

Sensitivity without Q15, the open discovery question whose query text is least informative, is 1/15, 1/15, 3/15 and 13/15 at the same cutoffs.

## Reproduce

Verify every citation quote in the raw answers against the masked corpus, with no private code map and no API key:

```bash
python scripts/verify_quotes_setid.py --corpus corpus_masked.txt --answers answers
```

This prints claims and citations verified per question (expected: 40 claims with all citations verified, 65/74 citations). It is citation-quote verification only; the absence code check is reported in `results/verified_results.json` and `results/claims.csv`.

```bash
python scripts/run_fda_savant.py --corpus corpus_masked.txt --questions calibration
python scripts/check_answers_intake.py
```

Live Savant calls require SUBQ_API_KEY in the environment and the --execute flag. Rebuilding the decoded-name results and web replay from raw answers requires the private code map for name decoding, which is excluded; the published results, web replay and the verifier command above are complete without it.

## Limits

This is an audit of official label text, not medical advice. Do not use it for treatment decisions. This project is not affiliated with the FDA and does not imply FDA endorsement. Read the full official label and consult a healthcare professional. FAERS and recall layers are a descriptive pool: no causal or quantitative claim. Core selection was richest-first, keeping 425 of 520 boxed-warning labels and dropping the 95 shortest whole, so results describe the corpus as provided and selection bias is explicit. The Rx layer is thin at 6 labels versus 543 OTC labels, making the Rx side of Q11 weak. Manual audit wording is pharmacy graduate review, not licensed pharmacist; the audit sample, seed and rubric are in `results/manual_audit.csv` and `results/manual_audit_README.md`. Manual audit in progress: 0 of {audit_total} reviewed.

Data: openFDA, CC0. Built with SubQ Savant for ContextMaxxing, Best Document Intelligence.
"""
(REPO / 'README.md').write_text(readme)

html = Path(BASE / 'web_template.html').read_text()
(REPO / 'index.html').write_text(html.replace('__DATA__', json.dumps(web)))
print('finalized', S['claims_verified'], '/', S['claims'], S['citations_verified'], '/', S['citations'])
