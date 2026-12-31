"""Is the marked line the one with the answer? Reranker against counting the words of the question.

  python benchmarks/dataset300/answer_line.py                    development questions (about a minute; needs MODEL_SERVER or a graphics card)
  python benchmarks/dataset300/answer_line.py --split heldout    only once, after the last change

Only questions whose review hint names a number that is in the clause ("at least 50% per month"): the line is right when it holds
such a number. The correct clause is given, so this does not measure the search.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "benchmarks" / "dataset300")]
from common import read_jsonl  # noqa: E402
from show_results import frac, mcnemar, questions, table  # noqa: E402
from unmochon_live.original import OriginalBackend, sentences  # noqa: E402
from unmochon_live.rerank import load_cross  # noqa: E402
from unmochon_live.schemas import Evidence  # noqa: E402

BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
numbers = lambda text: {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text.translate(BN))}


def by_words(question, text):
    plain = lambda x: unicodedata.normalize("NFC", x).lower()
    words = [w for w in re.split(r"[\s,।?!.]+", plain(question)) if len(w) > 1]
    return max(sentences(text), key=lambda line: sum(w in plain(line) for w in words), default="")


def sample(split):
    """(question, clause text, the numbers of the answer)"""
    clauses = {c["clause_id"]: c["text"] for c in read_jsonl(ROOT / "data" / "dataset300" / "clause_sample_all.jsonl")}
    clauses |= {c["clause_id"]: c["text"] for c in read_jsonl(ROOT / "data" / "dataset300" / "sw_clause_sample.jsonl")}
    rows = [(q, clauses.get(q["source_clause_id"], "")) for q in questions().values() if q["case_type"] == "answerable" and q["split"] == split]
    return [(q, text, found) for q, text in rows if (found := numbers(q.get("review_hint") or "") & numbers(text))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("dev", "heldout"), default="dev")
    chosen = sample(ap.parse_args().split)
    from scripts.retrieval.translator import Translator
    cross, translate = load_cross(json.loads((ROOT / "config" / "reranker.json").read_text(encoding="utf-8"))["model"]), Translator().to_bengali
    backend = OriginalBackend.__new__(OriginalBackend)
    backend.original = SimpleNamespace(reranker=SimpleNamespace(cross=cross))
    line = lambda question, text: backend._answer_lines(question, [Evidence(id="x", text=text, source_kind="corpus_clause")])[0].answer_line or ""
    rows = []
    for name, key in (("Bangla", "question"), ("English", "question_en")):
        words = [bool(numbers(by_words(q[key] + (" " + translate(q[key]) if key == "question_en" else ""), text)) & found) for q, text, found in chosen]
        model = [bool(numbers(line(q[key], text)) & found) for q, text, found in chosen]
        gained, lost = sum(m and not w for w, m in zip(words, model)), sum(w and not m for w, m in zip(words, model))
        rows.append([name, frac(sum(words), len(chosen)), frac(sum(model), len(chosen)), f"{gained} / {lost}", f"{mcnemar(gained, lost):.4f}"])
    table("The marked line holds the number of the answer", ["Questions in", "Most words", "Reranker", "Gained / lost", "p-value"], rows)


if __name__ == "__main__":
    main()
