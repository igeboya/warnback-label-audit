# WarnBack: Silent Labels

Some drug labels warn about each other. Some never warn back.

WarnBack reads 425 boxed-warning labels, 543 OTC labels without a boxed warning, 6 Rx labels without a boxed warning, a 1,000-record FAERS pool and 951 recall records in one masked context. Model string confirmed from the raw API responses: `subq-savant-1.4`. Drug names, brands, generics, salts, plurals, set IDs and firms were masked as DRUG-xxxx codes during the run; class names stayed visible. Names are decoded only in the replay for usefulness. The private code map is not in this repo.

Calibration prompt_tokens: 3,644,927. Masked corpus: 3,721,261 o200k tokens, ratio 0.979.

## Run protocol

Fifteen questions, one call per question, same masked corpus, temperature 1 (the API rejects other values). This was not a single uniform run. Run 1 used max_tokens 16384; 11 answers came back empty with all completion tokens spent on reasoning, Q15 returned zero claims, and only Q02, Q04 and Q13 from that first prompt are in the final answers. The other 12 questions were rerun once with a changed prompt: brief reasoning, at most 5 claims, quotes under 25 words, max_tokens 65536, and automatic retry on connection errors. Raw empty run 1 files were deleted before preservation; the intake record is kept in `answers_run1/` and no answer text is fabricated. No question that produced at least one claim was rerun.

This score measures citation precision, not recall. The prompt capped answers at 5 claims per question, so 49 claims is the requested bound, not the number of relations in the corpus. Q01 found 3 pairs; that is plainly not every pair in the corpus.

## Verified results

- Claims verified: 40 / 49
- Citations verified: 65 / 74
- Absence code check:
  - 11 claims checked deterministically by kind (absence, asymmetry, reciprocal component; the raw model relation_type is not used as a display label).
  - 6 absence claims passed the code check, 0 failed, and 5 of 6 are fully verified.
  - Q07 c2 passed the code check but its citation failed verification, so it is not counted as a verified silence claim.
  - Deterministic check by masked code / exact term over every section of the searched labels. Mentions by drug class name are not checked. Exact-term checks do not check synonyms.
  - Q05 c1, narrowed to what was actually checked: none of the 5 listed anticoagulant labels mentions DRUG-0056 (exact code; neuraxial wording not checked).
  - Q10 c3 searched terms: sterility assurance, sterility-assurance. Searched all 974 labels for the exact phrase; 'sterility' alone not counted because labels use it for infertility.
  - Q13 c3 searched terms: MICROCEPHALY, PELVIC KIDNEY.
  - Exact-term checks miss synonyms.
- Unmasked mentions in claims: none detected against mapped names only. Sampled interaction sections contained unmapped names (primidone, ethosuximide, rufinamide, hydroxynefazodone), so masking is not claimed to be leak-proof for drugs outside the manifests.

Verifier correction, reported openly: the initial verifier indexed only DRUG- markers and scored 38/49 claims and 63/74 citations. Q13 c1 and c3 cite FAERS-24796202 adverse_event and both quotes are present verbatim in the corpus, so the parser was fixed to index DRUG, FAERS and RECALL markers and verification rerun without rerunning Savant, giving 40/49 claims and 65/74 citations. Q09 failures were checked the same way and remain failures.

| Citation diagnosis | Count |
|---|---:|
| verified | 65 |
| wrong_label | 6 |
| wrong_section | 1 |
| not_found | 2 |

Wrong-label citations are real quotes attached to the wrong label, the same long-context failure mode seen in Apollo, and they are shown, not hidden. Q15 c2 is a clean example: the statement says DRUG-0381 while a citation code says DRUG-1381. Q02 c4, the unverified largest-class claim, is not used as a finding anywhere in the web replay, caption or video; it remains visible only as a failed claim.

| Question | Claims verified | Citations verified |
|---|---:|---:|
| Q01 | 1/3 | 4/6 |
| Q02 | 2/4 | 3/5 |
| Q03 | 5/5 | 9/9 |
| Q04 | 3/3 | 6/6 |
| Q05 | 1/1 | 2/2 |
| Q06 | 2/2 | 2/2 |
| Q07 | 1/2 | 1/2 |
| Q08 | 3/3 | 5/5 |
| Q09 | 3/5 | 3/5 |
| Q10 | 3/3 | 3/3 |
| Q11 | 5/5 | 5/5 |
| Q12 | 2/3 | 5/6 |
| Q13 | 3/3 | 3/3 |
| Q14 | 2/2 | 5/5 |
| Q15 | 4/5 | 9/10 |

A claim counts as verified only when every citation quote appears verbatim, whitespace-normalised and case-insensitive, in the cited masked label and section, and any absence assertion passes the deterministic code check. Internal verification keys labels by set_id; set IDs and manufacturers are not published.

## Retrieval coverage test (BM25)

This is not a BM25 answer-score comparison. BM25 indexed the same masked corpus (4211 chunks, 974 coded labels, about 884 tokens per chunk) and the query was the question text only. For 19 verified Savant relation-pair instances (17 unique pairs; duplicates are DRUG-0013/DRUG-0350 and DRUG-0060/DRUG-1264 across Q14 and Q15), the sweep checks whether both labels survive together in the BM25 shortlist. Pairs were selected from Savant claims that passed verification, and this is one BM25 variant, not iterative retrieval.

At a retrieval budget around a 128k context window (about 100 to 150 chunks), only 1 of 19 pair instances had both labels intact. Only at about 440k tokens did 15 of 19 survive together.

| BM25 cutoff (chunks) | Approx tokens | Pairs intact | Percent | Without Q15 |
|---|---:|---:|---:|---:|
| 50 | ~44,200 | 1/19 | 5.3% | 1/15 |
| 100 | ~88,400 | 1/19 | 5.3% | 1/15 |
| 250 | ~221,000 | 5/19 | 26.3% | 3/15 |
| 500 | ~442,000 | 15/19 | 78.9% | 13/15 |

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

This is an audit of official label text, not medical advice. Do not use it for treatment decisions. This project is not affiliated with the FDA and does not imply FDA endorsement. Read the full official label and consult a healthcare professional. FAERS and recall layers are a descriptive pool: no causal or quantitative claim. Core selection was richest-first, keeping 425 of 520 boxed-warning labels and dropping the 95 shortest whole, so results describe the corpus as provided and selection bias is explicit. The Rx layer is thin at 6 labels versus 543 OTC labels, making the Rx side of Q11 weak. Manual audit wording is pharmacy graduate review, not licensed pharmacist; the audit sample, seed and rubric are in `results/manual_audit.csv` and `results/manual_audit_README.md`. Manual audit in progress: 0 of 28 reviewed.

Data: openFDA, CC0. Built with SubQ Savant for ContextMaxxing, Best Document Intelligence.
