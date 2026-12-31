"""What the user sees of old rules. The app must be running; dev questions only, unless --split heldout is given.

  python benchmarks/dataset300/cancelled_rate.py             how often does a search return a clause of a cancelled document?
  python benchmarks/dataset300/cancelled_rate.py --compare   questions about two editions: are both editions on the page?

The first counts only cancellations that a person confirmed (data/cancelled_rules.json), so it is a lower bound. The questions
were drafted from clauses of our documents, so this measures the collection and the search, not what citizens usually ask.
"""
import argparse
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MINISTRIES = {"SW": "Social Welfare", "AG": "Agriculture", "DM": "Disaster Management"}


def questions(case_type="answerable", split="dev"):
    for code in MINISTRIES:
        for line in (ROOT / "data/dataset300" / f"questions_draft_{code}.jsonl").read_text(encoding="utf-8").splitlines():
            q = json.loads(line) if line.strip() else {}
            if q.get("split") == split and q.get("case_type") == case_type:
                yield code, q


def ask(url, question):
    body = json.dumps({"question": question, "top_k": 5}).encode()
    request = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=300))["evidence"]


def judge(evidence):
    """What the user sees: the first result cancelled, any cancelled, all cancelled, newer rule quoted."""
    old = [bool(e.get("cancelled")) for e in evidence]
    return {"first": bool(old and old[0]), "any": any(old), "all": bool(old) and all(old),
            "newer_rule": any((e.get("cancelled") or {}).get("now") for e in evidence)}


def editions_shown(evidence, documents, copies):
    """Which of these documents the user can read: among the five results, and with the rule history box (folded parts not counted)."""
    results, box = {e["document_id"] for e in evidence}, set()
    for e in evidence:
        h = e.get("history") or {}
        box |= {re.sub(r"_C\d+$", "", c["id"]) for c in [*sum(h.get("shown", []), []), *h.get("others", [])]}
    has = lambda seen: [bool(copies.get(d, {d}) & seen) for d in documents]
    return {"results": all(has(results)), "with_history": all(has(results | box))}


def compare(url, out, split):
    """Comparison questions whose two documents are editions of one policy (data/policy_editions.json)."""
    rows = []
    policies = json.loads((ROOT / "data/policy_editions.json").read_text(encoding="utf-8"))
    for _, q in questions("multi_evidence", split):
        for p in policies:
            copies = {d: set(e["docs"]) for e in p["editions"] for d in e["docs"]}
            if len({frozenset(copies.get(d, ())) for d in q["compare_docs"]} - {frozenset()}) == 2:
                rows.append({"query_id": q["query_id"], **editions_shown(ask(url, q["question"]), q["compare_docs"], copies)})
                print(rows[-1], flush=True)
                break
    print(f"{split}: both editions among the results {sum(r['results'] for r in rows)}/{len(rows)}, "
          f"with the rule history box {sum(r['with_history'] for r in rows)}/{len(rows)}")
    Path(out).write_text(json.dumps(rows, indent=1), encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000/v1/query")
    p.add_argument("--out", default="")
    p.add_argument("--compare", action="store_true", help="comparison questions instead of the cancelled rate")
    p.add_argument("--split", default="dev", choices=["dev", "heldout"], help="with --compare; heldout only once, at the very end")
    a = p.parse_args()
    if a.compare:
        return compare(a.url, a.out or f"compare_rate_{a.split}.json", a.split)
    rows, total, count = [], Counter(), Counter()
    for code, q in questions():
        evidence = ask(a.url, q["question"])
        found = judge(evidence)
        rows.append({"query_id": q["query_id"], **found, "clauses": [e["id"] for e in evidence]})
        for group in (code, "all"):
            total[group] += 1
            count.update((group, k) for k, v in found.items() if v)
        if len(rows) % 20 == 0:
            print(len(rows), "questions done", flush=True)
    for group in (*MINISTRIES, "all"):
        print(f"{MINISTRIES.get(group, 'All dev questions'):<20} first result cancelled {count[group, 'first']}/{total[group]} | "
              f"in top 5 {count[group, 'any']}/{total[group]} | all 5 {count[group, 'all']}/{total[group]} | "
              f"newer rule quoted {count[group, 'newer_rule']}/{total[group]}")
    Path(a.out or "cancelled_rate.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
