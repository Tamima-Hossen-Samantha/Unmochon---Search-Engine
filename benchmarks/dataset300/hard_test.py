"""Hard questions through the whole app (router, Banglish, translation, search, web permission).

  python benchmarks/dataset300/hard_test.py              all questions; continues where it stopped
  python benchmarks/dataset300/hard_test.py --only trap  one type
  python benchmarks/dataset300/hard_test.py --fresh      start again after a code change
  python benchmarks/dataset300/hard_test.py --dev bangla --out results/dev_bangla.csv
                                                         the dev questions instead: bangla, english, spelling, missing

A development test: the questions were written from known clauses to find bugs, and fixes are made after it.
Its score is not a held-out result. FIRST / TOP5 = the source clause is first / in the first five; CHECK = another
clause is first, so a person decides whether it also answers; the last column is for that person (YES / NO).
UNSURE FIRST / UNSURE TOP5 = the right clause was shown, but below the "not certain" message. Held-out questions are
never read here.
"""
import argparse
import asyncio
import collections
import csv
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO)]
FIELDS = ["id", "type", "result", "score", "seconds", "question", "expected_answer", "status", "service",
          "first_document", "first_page", "first_text", "steps", "ANSWERS_THE_QUESTION"]


def judge(q, res):
    """The automatic verdict; q is a line of hard_questions.jsonl, res the app's response."""
    ids = [e.id for e in res.evidence[:5]]
    if "service" in q:
        return "OK" if res.action == "REQUEST_WEB_PERMISSION" and res.service == q["service"] else "WRONG"
    if "gold_docs" in q:
        found = {e.document_id for e in res.evidence[:5]}
        return "OK" if found >= set(q["gold_docs"]) else "ONE VERSION" if found & set(q["gold_docs"]) else "CHECK"
    if "gold_clauses" not in q:  # trap: nothing in the documents answers it
        return "WRONG" if res.status == "EVIDENCE_FOUND" else "OK"
    found = "FIRST" if ids and ids[0] in q["gold_clauses"] else "TOP5" if set(ids) & set(q["gold_clauses"]) else ""
    if res.status != "EVIDENCE_FOUND":
        return f"UNSURE {found}" if found else "NOT ANSWERED"
    return found or "CHECK"


def dev_questions(kind):
    """Dev questions of the 300 (never held-out) in the form of hard_questions.jsonl."""
    out = []
    for m in ("SW", "AG", "DM"):
        path = REPO / "data" / "dataset300" / f"questions_draft_{m}.jsonl"
        for q in map(json.loads, filter(str.strip, path.read_text(encoding="utf-8").splitlines())):
            wanted = {"spelling": ("misspelled",), "missing": ("verified_missing", "unrelated")}.get(kind, ("answerable",))
            if q["split"] != "dev" or q["case_type"] not in wanted:
                continue
            text = q["question_en"] if kind == "english" else q["question"]
            if text:
                out.append({"id": q["query_id"], "type": f"dev {kind}", "question": text, "expected_answer": "",
                            **({"gold_clauses": [q["source_clause_id"]]} if kind != "missing" else {})})
    return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="one question type")
    ap.add_argument("--fresh", action="store_true", help="forget the saved answers")
    ap.add_argument("--out", default="results/hard_test.csv")
    ap.add_argument("--dev", choices=["bangla", "english", "spelling", "missing"], help="dev questions of the 300")
    a = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(REPO / ".env")
    from unmochon_live.config import Settings
    from unmochon_live.orchestrator import Orchestrator
    from unmochon_live.original import OriginalBackend
    from unmochon_live.schemas import Query
    questions = dev_questions(a.dev) if a.dev else [json.loads(line) for line in (
        REPO / "data" / "dataset300" / "hard_questions.jsonl").read_text(encoding="utf-8").splitlines()]
    out = REPO / a.out
    done = {}
    if out.exists() and not a.fresh:
        with open(out, encoding="utf-8-sig", newline="") as f:
            done = {r["id"]: r for r in csv.DictReader(f)}
    settings = Settings.load()
    app = Orchestrator(settings, rag=OriginalBackend(settings))
    for q in questions:
        if q["id"] in done or (a.only and q["type"] != a.only):
            continue
        res = await app.ask(Query(question=q["question"], top_k=5))
        first = res.evidence[0] if res.evidence else None
        done[q["id"]] = {**{k: q[k] for k in ("id", "type", "question", "expected_answer")},
                         "result": judge(q, res),
                         "score": round(res.original_results[0]["score"], 4) if res.original_results else "", "seconds": round(res.elapsed_ms / 1000), "status": res.status,
                         "service": res.service or "", "first_document": first.document_id if first else "",
                         "first_page": first.page if first else "", "first_text": first.text[:600] if first else "",
                         "steps": " > ".join(res.trace), "ANSWERS_THE_QUESTION": ""}
        out.parent.mkdir(exist_ok=True)
        part = out.with_suffix(".tmp")
        with open(part, "w", encoding="utf-8-sig", newline="") as f:  # saved after every question
            w = csv.DictWriter(f, FIELDS)
            w.writeheader()
            w.writerows(done[k] for k in sorted(done))
        os.replace(part, out)
        print(f"{q['id']} {q['type']:<13} {done[q['id']]['result']:<13} {done[q['id']]['score']!s:<7} "
              f"{done[q['id']]['seconds']}s {next((t[19:] for t in res.trace if t.startswith('BANGLISH')), '')}", flush=True)
    by = collections.defaultdict(collections.Counter)
    for r in done.values():
        by[r["type"]][r["result"]] += 1
    print()
    for kind, c in by.items():
        print(f"{kind:<13} " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
    print(f"\n{len(done)} questions -> {out}")


if __name__ == "__main__":
    asyncio.run(main())
