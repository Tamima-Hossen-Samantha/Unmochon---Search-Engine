"""Print the three poster tables (percentages, for terminal screenshots).

  python benchmarks/dataset300/show_results.py results/poster_eval_v5 --others results/other_models --engines results/engine_compare.csv
  python benchmarks/dataset300/show_results.py results/poster_eval_v5 --make-sheets results/human
  (writes gold_check.csv, citation_audit.csv, engine_compare.csv; fill them, then add --gold / --audit / --engines <file>)
  python benchmarks/dataset300/show_results.py --agree results/human/gold_check.csv results/human/gold_check_2.csv
  (the same sheet filled by two people who did not talk about it: agreement and Cohen's kappa)

Table 1  Unmochon vs methods used in published work, all run on OUR held-out questions and corpus.
         --others: one or more eval_known_item.py runs with --extra-models (other published embedding models).
Table 2  (literature comparison: not printed here, see the poster).
Extra    Robustness: spelling mistakes / Banglish, and out-of-scope questions (for the poster text).
Table 3  Unmochon vs web search engines on 30 held-out questions; every tool, ours included, is judged by hand.
Table 4  Table 1 again after the human check of the gold clauses.
Table 5  Citation audit: does the PDF open on the right page with the answer highlighted?
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import sys
from pathlib import Path
from urllib.parse import quote_plus

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
from common import read_jsonl  # noqa: E402
from judge_score import kappa  # noqa: E402

OURS = ("Unmochon v2", "UNMOCHON (ours)", "unmochon_v2", "")
# (report key, label, predictions file, reference) - extra models appear only if --others has them
METHODS = [("BM25", "BM25 (keyword)", "bm25", "[1]"),
           ("Dense (LaBSE)", "LaBSE", "dense_labse", "[2]"),
           ("Dense (bangla-embed-e5-small)", "Bangla-e5 (BD)", "dense_bangla_embed_e5_small", "[3]"),
           ("Dense (multilingual-e5-large)", "mE5-large", "dense_multilingual_e5_large", "[4]"),
           ("Dense (bge-m3)", "BGE-M3", "dense", "[5]"),
           ("Hybrid RRF", "Hybrid BM25+BGE-M3", "hybrid", "[6]"),
           ("Hybrid + reranker", "Hybrid + reranker", "hybrid_reranker", "[7]")]
REFS = """REFERENCES (method as used in published work; check each before citing)
  [1] Robertson & Zaragoza 2009, BM25; Bengali IR models study, arXiv:1706.03266
  [2] Feng et al. 2022, LaBSE (ACL)
  [3] kazalbrur/bangla-embed-e5-small, Bangla embedding model (Hugging Face)
  [4] Wang et al. 2024, multilingual-E5 (mE5); best of 18 encoders in a BRAC Univ.
      Bengali FAQ retrieval study; Bangladesh legal RAG, arXiv:2609.24177
  [5] Chen et al. 2024, BGE-M3 (multilingual embedding)
  [6] LegalRAG: hybrid retrieval for Bangla government regulations, arXiv:2504.16121
  [7] standard retrieve-then-rerank pipeline, reranker BAAI/bge-reranker-v2-m3"""
ENGINES = ["GOOGLE", "BING", "YAHOO", "SAI_BD", "UNMOCHON"]


def pct(x):
    return f"{100 * x:.1f}%"


def frac(a, b):
    return f"{pct(a / b) if b else '-'} ({a}/{b})"


def table(title, head, rows):
    w = [max(len(str(r[i])) for r in [head] + rows) for i in range(len(head))]
    line = "+" + "+".join("-" * (x + 2) for x in w) + "+"
    fmt = lambda r: "| " + " | ".join(str(c).rjust(w[i]) if i and str(c)[:1] in "0123456789<-" else str(c).ljust(w[i])
                                      for i, c in enumerate(r)) + " |"
    print(f"\n{title}\n{line}\n{fmt(head)}\n{line.replace('-', '=')}")
    for r in rows:
        print(fmt(r))
    print(line)


def mcnemar(b, c):
    n, k = b + c, min(b, c)
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def questions():
    return {q["query_id"]: q for m in ("SW", "AG", "DM")
            for q in read_jsonl(REPO / "data" / "dataset300" / f"questions_draft_{m}.jsonl")}


def heldout_ids(qs, rep):
    excluded = set(rep["counts"].get("excluded_ids", []))
    return sorted(i for i, q in qs.items() if q["case_type"] == "answerable" and q["split"] == "heldout" and i not in excluded)


def preds(folder, name):
    f = folder / f"predictions_{name}.jsonl"
    return {d["query_id"]: d["ranked_ids"] for d in read_jsonl(f)} if f.exists() else None


def engine_sample(qs, rep, n=30):
    ids = heldout_ids(qs, rep)
    return sorted(random.Random(7).sample(ids, min(n, len(ids))))


def write_sheet(path, rows):
    if path.exists():
        return print(f"kept {path}: it already exists (delete it yourself to make a new one)")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path} ({len(rows)} rows)")


def read_sheet(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def make_sheets(qs, rep, ours, folder):
    """Blank sheets for the human judges (the citation audit covers questions whose first clause is correct)."""
    from unmochon_live.rerank import doc_title
    held = heldout_ids(qs, rep)
    source = {r["query_id"]: r for m in ("SW", "AG", "DM")
              for r in read_sheet(REPO / "data" / "dataset300" / f"review_{m}.csv")
              if r["clause_id"] == qs[r["query_id"]].get("source_clause_id")}
    where = lambda i: {"document": source[i]["doc_id"], "page": source[i]["page"], "clause_id": source[i]["clause_id"]}
    write_sheet(folder / "gold_check.csv", [
        {"id": i, "question": qs[i]["question"], **where(i), "clause_text": source[i]["clause_text"],
         "GOLD_OK (Y/N)": "", "CORRECT_CLAUSE_ID (only if N)": "", "REVIEWER": "", "NOTE": ""} for i in held])
    write_sheet(folder / "citation_audit.csv", [
        {"id": i, "question": qs[i]["question"], **where(i), "RIGHT_PAGE (Y/N)": "", "HIGHLIGHT (Y/P/N)": "",
         "REVIEWER": "", "NOTE": ""} for i in held if ours[i][:1] == [qs[i]["source_clause_id"]]])
    write_sheet(folder / "engine_compare.csv", [
        {"id": i, "question": qs[i]["question"], "correct_document": doc_title(qs[i]["source_doc_id"]),
         "correct_answer_says": qs[i].get("review_hint", ""),
         **{f"{e.lower()}_link": u + quote_plus(qs[i]["question"]) for e, u in
            (("GOOGLE", "https://www.google.com/search?q="), ("BING", "https://www.bing.com/search?q="),
             ("YAHOO", "https://search.yahoo.com/search?p="))},
         **{f"{e}_{c}": "" for e in ENGINES for c in ("RIGHT_DOC", "ANSWER")}, "REVIEWER": "", "NOTE": ""}
        for i in engine_sample(qs, rep)])


def agreement(first, second):
    a, b = read_sheet(first), read_sheet(second)
    rows = []
    for col in (c for c in a[0] if re.search("Y/N|Y or N|Y/P/N", c)):
        x, y = ({i: r[col][:1].upper() for i, r in enumerate(sheet) if r.get(col)} for sheet in (a, b))
        both = x.keys() & y.keys()
        rows.append([col, frac(sum(x[i] == y[i] for i in both), len(both)), kappa(x, y) if both else "-"])
    table("AGREEMENT of two people (rows that both filled)", ["Question", "Same answer", "Cohen's kappa"], rows)


def yes_of_filled(sheet, col):
    """'k/n' over the rows a person really filled; blank rows are never counted as No."""
    v = [r[col].upper()[:1] for r in sheet if r.get(col)]  # "Y" or "yes"
    return frac(v.count("Y"), len(v))


def checked_gold(sheet, held, gold, known=None):
    """Gold after the human check: Y keeps it, N + a clause id replaces it, N alone drops the question."""
    out = {}
    for r in sheet:
        ok, new = r["GOLD_OK (Y/N)"].upper()[:1], r["CORRECT_CLAUSE_ID (only if N)"]
        if ok not in ("Y", "N"):
            raise SystemExit(f"gold sheet not finished: {r['id']} needs Y or N")
        if ok == "N" and new and known is not None and new not in known:
            raise SystemExit(f"{r['id']}: clause id {new} not found, check the spelling")
        if ok == "Y" or new:
            out[r["id"]] = gold(r["id"]) if ok == "Y" else new
    if {r["id"] for r in sheet} != set(held):
        raise SystemExit("gold sheet rows do not match the held-out questions")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="results/poster_eval_v5")
    ap.add_argument("--others", nargs="*", default=[], help="eval_known_item.py run(s) with --extra-models")
    ap.add_argument("--engines", default="", help="filled engine_compare.csv")
    ap.add_argument("--gold", default="", help="filled gold_check.csv")
    ap.add_argument("--audit", default="", help="filled citation_audit.csv")
    ap.add_argument("--make-sheets", default="", help="write the blank human-judging sheets into this folder")
    ap.add_argument("--agree", nargs=2, metavar=("SHEET", "SHEET_2"), help="one sheet filled by two people")
    a = ap.parse_args()
    if a.agree:
        return agreement(*a.agree)
    out = Path(a.out)
    rep = json.loads((out / "known_item_report.json").read_text(encoding="utf-8"))
    qs = questions()
    if a.make_sheets:
        return make_sheets(qs, rep, preds(out, OURS[2]), Path(a.make_sheets))

    runs = [(rep, out)] + [(json.loads((Path(o) / "known_item_report.json").read_text(encoding="utf-8")), Path(o))
                           for o in a.others]
    def find(key, section):  # first run that scored this method (the main run wins)
        return next(((r, f) for r, f in runs if key in section(r)), (None, None))
    held = heldout_ids(qs, rep)
    ours = preds(out, OURS[2])
    gold = lambda i: qs[i]["source_clause_id"]
    hit = lambda p, i, k: gold(i) in p.get(i, [])[:k]

    # TABLE 1 - every method on the same held-out questions, same clauses
    rows = []
    for key, label, fname, ref in METHODS + [OURS]:
        src, folder = find(key, lambda r: r["answerable_by_split"]["heldout"])
        if not src:
            continue
        b, p = src["answerable_by_split"]["heldout"][key], preds(folder, fname)
        if key == OURS[0]:
            sig = "-"
        else:
            w = sum(hit(ours, i, 1) and not hit(p, i, 1) for i in held)
            l_ = sum(hit(p, i, 1) and not hit(ours, i, 1) for i in held)
            pv = mcnemar(w, l_)
            sig = (f"{pv:.4f}" if pv >= 0.0001 else "<0.0001") + (" *" if pv < 0.05 else "")
        rows.append([f"{label} {ref}".strip(), pct(b["strict_hit@1"]["rate"]), pct(b["strict_hit@5"]["rate"]),
                     f'{b["MRR@5"]:.3f}', f'{b["nDCG@10"]:.3f}', pct(b["doc_hit@1"]["rate"]),
                     f'{src["latency_per_query"][key]["median_ms"] / 1000:.2f} s', sig])
    table(f"TABLE 1. Retrieval accuracy vs published methods ({len(held)} held-out questions, same PDFs)",
          ["Method", "Hit@1", "Hit@5", "MRR@5", "nDCG@10", "PDF@1", "Time", "p-value"], rows)
    print(REFS)

    # EXTRA - robustness (for the poster text)
    typo_rows = []
    for key, label, _, ref in METHODS + [OURS]:
        src, _ = find(key, lambda r: r.get("misspelled_paired", {}))
        if src:
            t = src["misspelled_paired"][key]
            o, m = t["original_strict_hit@5"]["rate"], t["misspelled_strict_hit@5"]["rate"]
            typo_rows.append([f"{label} {ref}".strip(), pct(o), pct(m), f"{100 * (m - o):+.1f} pts"])
    pairs = rep["misspelled_paired"][OURS[0]]["pairs"]
    table(f"EXTRA A. Spelling mistakes / Banglish ({pairs} question pairs, Hit@5)",
          ["Method", "Correct spelling", "With typos", "Drop"], typo_rows)
    v2 = rep["unmochon_v2"]["flagged_not_confident"]["heldout"]
    f2 = lambda t: frac(*map(int, t.split("/")))
    af = list(map(int, v2["answerable (should be low)"].split("/")))
    table("EXTRA B. Out of scope - Unmochon, held-out",
          ["Question type", "Correct behaviour", "Result"],
          [["Unrelated (cricket, weather)", "flag 'not verified'", f2(v2["unrelated (should be high)"])],
           ["On-topic, not in our PDFs", "flag 'not verified'", f2(v2["not in our PDFs (should be high)"])],
           ["Answer is in our PDFs", "answer confidently", frac(af[1] - af[0], af[1])],
           ["Confident answers", "first clause correct", f2(rep["unmochon_v2"]["confident_and_rank1_correct"]["heldout"])]])

    # TABLE 3 - general search engines (hand-filled sheet)
    if not a.engines or not Path(a.engines).exists():
        print("\nTABLE 3. skipped (fill the engine sheet, then add --engines)")
    else:
        sheet = read_sheet(a.engines)
        rows = [[OURS[1] if e == "UNMOCHON" else e.title().replace("Sai_Bd", "sai.bd"),
                 yes_of_filled(sheet, f"{e}_RIGHT_DOC"), yes_of_filled(sheet, f"{e}_ANSWER")]
                for e in ENGINES if any(r.get(f"{e}_RIGHT_DOC") for r in sheet)]
        table("TABLE 3. Unmochon vs general search engines (held-out questions, top 5 results, judged by hand)",
              ["Search tool", "Right policy PDF in top 5", "Answer in top 5"], rows)

    if a.gold:
        known = {r["clause_id"] for m in ("SW", "AG", "DM")
                 for r in read_sheet(REPO / "data" / "dataset300" / f"review_{m}.csv")}
        known |= {c for f in out.glob("predictions_*.jsonl") for d in read_jsonl(f) for c in d["ranked_ids"]}
        new = checked_gold(read_sheet(a.gold), held, gold, known)
        rows = []
        for key, label, fname, ref in METHODS + [OURS]:
            src, folder = find(key, lambda r: r["answerable_by_split"]["heldout"])
            if src:
                p = preds(folder, fname)
                h = lambda run, k: [new[i] in run.get(i, [])[:k] for i in new]
                w, l_ = (sum(x and not y for x, y in zip(*pair)) for pair in
                         ((h(ours, 1), h(p, 1)), (h(p, 1), h(ours, 1))))
                rows.append([f"{label} {ref}".strip(), frac(sum(h(p, 1)), len(new)), frac(sum(h(p, 5)), len(new)),
                             "-" if key == OURS[0] else f"{mcnemar(w, l_):.4f}"])
        changed = sum(new[i] != gold(i) for i in new)
        table(f"TABLE 4. After the human gold check ({len(held) - len(new)} dropped, {changed} replaced)",
              ["Method", "Hit@1", "Hit@5", "p-value"], rows)
    if a.audit:
        sheet = read_sheet(a.audit)
        table("TABLE 5. Citation audit (held-out questions whose first clause is correct)", ["Check", "Yes"],
              [["PDF opens on the right page", yes_of_filled(sheet, "RIGHT_PAGE (Y/N)")],
               ["Answer highlighted (partial = no)", yes_of_filled(sheet, "HIGHLIGHT (Y/P/N)")]])

    print("""
METRICS
  Hit@k        the correct clause is in the top k results (Hit@1 = ranked first)
  MRR@5        average of 1/rank of the correct clause (1st=1, 2nd=0.5, 3rd=0.33)
  nDCG@10      ranking quality of the top 10; lower positions count less (0 to 1)
  PDF@1        the first result comes from the correct policy document
  Time         median search time per question
  p-value      exact McNemar test on Hit@1, Unmochon vs that method; * = p < 0.05
  Held-out     questions never used to choose any setting (an unseen exam)
  Table 3      every tool, Unmochon included, judged by hand with the same Y/N rule""")


if __name__ == "__main__":
    main()
