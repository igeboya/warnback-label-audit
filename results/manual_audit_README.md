# Manual audit rubric

Manual spot check by the author: does the quoted label text support the stated claim. Not a clinical or regulatory review. Assessment columns are left blank for the author; no one else fills them.

Sample: 28 unique claims. 20 verified claims redrawn before any review with seed 20261218 (the Q13 c1 duplicate with the specified-failed cohort was replaced deterministically from the same seeded shuffle, before any review), plus 5 specified claims that failed in the initial verification (Q01 c2, Q01 c3, Q09 c4, Q13 c1, Q12 c3), plus headline_silence Q05 c1, Q10 c3 and Q13 c3. The other two verified silence claims, Q06 c1 and Q06 c2, are already in the random sample, so all 5 headline silence claims are audited. Q13 c1 passes after the FAERS verifier correction; it is retained to audit whether the original failure was model or tool.

Rubric: correct if the quotes support the stated relation (reciprocal, one-way, or asymmetric); partial if the relation exists but the statement is too strong, for example Q01 c1 is a cross-hypersensitivity contraindication, not a drug interaction; wrong if not supported. Fill label, section, result, notes and date for each row. If review is incomplete at push time, publish only the number actually reviewed, never an empty claim of review.
