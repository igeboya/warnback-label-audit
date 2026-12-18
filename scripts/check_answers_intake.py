#!/usr/bin/env python3
"""Intake check for WarnBack Savant answers before verifier/BM25.

Reads answers/Q01.json .. Q15.json as saved by run_fda_savant.py
(each holds raw_response as a string). Flags, per question:
  missing, non-200, empty content, reasoning-capped (reasoning tokens
  equal completion tokens at max_tokens, so visible answer is likely
  empty/truncated), invalid JSON content, zero claims.
Prints a table plus the exact PowerShell delete + rerun commands for
flagged questions only. Resume in run_fda_savant.py skips existing
files, so a capped answer must be deleted before it can rerun;
healthy answers are never touched.
No API calls, no key needed.
"""
import argparse, json
from pathlib import Path

def check(path):
    qid = path.stem
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return qid, "unreadable", str(e), 0
    status = rec.get("status")
    if status != 200:
        return qid, "non200", f"status={status}", 0
    usage = rec.get("usage") or {}
    completion = usage.get("completion_tokens")
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    max_tokens = rec.get("max_tokens")
    try:
        body = json.loads(rec.get("raw_response") or "")
        choice = (body.get("choices") or [{}])[0]
        content = ((choice.get("message") or {}).get("content") or "").strip()
        finish = choice.get("finish_reason")
    except Exception as e:
        return qid, "unparsable", str(e), 0
    if not content:
        capped = reasoning is not None and reasoning == completion == max_tokens
        return qid, "empty_capped" if capped else "empty", \
            f"finish={finish} completion={completion} reasoning={reasoning} max={max_tokens}", 0
    try:
        parsed = json.loads(content)
        claims = parsed.get("claims") or []
    except Exception:
        return qid, "invalid_json", f"content_chars={len(content)} finish={finish}", 0
    if not claims and not parsed.get("not_found"):
        return qid, "zero_claims", f"content_chars={len(content)} finish={finish}", 0
    note = f"claims={len(claims)} finish={finish} completion={completion} reasoning={reasoning}"
    if finish == "length":
        return qid, "truncated", note, len(claims)
    return qid, "ok", note, len(claims)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--answers", default="answers")
    ap.add_argument("--questions", default=",".join(f"Q{i:02d}" for i in range(1, 16)))
    a = ap.parse_args()
    folder = Path(a.answers)
    rows, flagged = [], []
    for qid in a.questions.split(","):
        path = folder / f"{qid}.json"
        if not path.exists():
            rows.append((qid, "missing", "no file yet", 0)); continue
        row = check(path); rows.append(row)
        if row[1] not in ("ok", "missing"):
            flagged.append(qid)
    for qid, state, note, _ in rows:
        print(f"{qid} {state} {note}")
    done = sum(1 for r in rows if r[1] != "missing")
    ok = sum(1 for r in rows if r[1] == "ok")
    print(f"summary present={done}/15 ok={ok} flagged={','.join(flagged) or 'none'}")
    if flagged:
        print("rerun flagged only, in PowerShell from the run folder:")
        for qid in flagged:
            print(f"Remove-Item answers\\{qid}.json")
        print("python run_fda_savant.py --corpus corpus_masked.txt "
              f"--questions {','.join(flagged)} --execute")

if __name__ == "__main__":
    main()
