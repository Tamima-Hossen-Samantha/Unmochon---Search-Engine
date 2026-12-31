"""Cancelled-rule check: warns when an answer comes from a document that a newer document has cancelled.

  python -m unmochon_live.cancelled                          find cancelling lines, write data/cancelled_rules.json
  python -m unmochon_live.cancelled --confirm 1,3 --by NAME   a person has read these lines and agrees
  python -m unmochon_live.cancelled --confirm 19 --pages 11-34 --by NAME   only these pages of the old PDF are cancelled
  python -m unmochon_live.cancelled --undo 3                  take a confirmation back

Nothing is generated: every warning quotes a line of the newer document ("... নীতিমালা, ২০১৩ বাতিল বলে গণ্য হবে").
The app shows confirmed rows only.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .titles import shown_title

ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "data" / "cancelled_rules.json"
KG = ROOT / "data" / "govkg" / "govkg.json"
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
KIND = r"(?:নীতিমালা|আইন|বিধিমালা|প্রবিধানমালা|অধ্যাদেশ|নির্দেশিকা|আদেশ|শর্তাবলি|Ordinance|Act|Order|Rules)"
NAMED = re.compile(rf"([^।;|]{{0,150}}?{KIND})['’”\"]?\s*(?:\([^)]{{0,30}}\))?\s*[,/–-]?\s*((?:19|20)\d\d)(?!\d)")
CANCEL = re.compile(r"(?:বাতিল|রহিত)\s*(?:বলে|বলিয়া)\s*গণ্য|(?:বাতিল|রহিত)\s*(?:করা\s*)?(?:হলো|হল|হইল|হইবে|হবে)")
SHORT_TITLE = re.compile(r"নামে\s*অভিহিত")
LEAD = re.compile(r".*(?:জারি?ী?কৃত|প্রণীত|সঙ্গে সঙ্গে|সাথে সাথে|তারিখ হতে|এতদ্?বারা|\(\s*[1>]\s*\)|€1\))", re.S)
GENERIC = set("ও এর এবং সংক্রান্ত বাস্তবায়ন কার্যক্রম কর্মসূচি নীতিমালা আইন বিধিমালা প্রবিধানমালা অধ্যাদেশ নির্দেশিকা আদেশ "
              "বাংলাদেশ সংশোধিত the of and act ordinance order rules policy policies guideline bangladesh ministry".split())


def one_line(text) -> str:
    return " ".join(unicodedata.normalize("NFC", str(text or "")).split())


def clean(text) -> str:
    return one_line(text).translate(DIGITS)  # same length as one_line(text)


def words(text) -> set:
    found = re.findall(r"[a-z\u0980-\u09ff]+", clean(text).lower().replace("_", " "))
    return {w for w in found if len(w) > 2 and w not in GENERIC}


def years(text) -> set:
    return set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", clean(text)))


def cancelled_names(text: str) -> list[tuple[str, str, str]]:
    """(name, year, quoted line) for every dated law or policy that this clause cancels."""
    original, text, out = one_line(text), clean(text), []
    for hit in CANCEL.finditer(text):
        start = max(0, hit.start() - 330)
        before = text[start:hit.start()]
        heading = before.rfind("রহিতকরণ ও হেফাজত")  # names before this heading belong to the section above
        if heading >= 0:
            start, before = start + heading, before[heading:]
        for m in NAMED.finditer(before):
            after = before[m.end():m.end() + 14]
            if "কার্যকর" in after:  # the new rule itself: "from the day policy-2025 takes effect ..."
                continue
            if "।" in before[m.end():].rstrip("। ")[:-1] and "উল্লিখিত" not in before[m.end():]:
                continue  # another sentence
            name = LEAD.sub("", m.group(1)).strip(" ,'‘“\"-।")
            stop = original.find("।", hit.end(), hit.end() + 15)
            row = (name, m.group(2), original[start + m.start():stop + 1 or hit.end()].strip(" ,|;"))
            if row[:2] not in [r[:2] for r in out]:
                out.append(row)
    return out


def match_documents(name: str, year: str, newer: dict, docs: list[dict], starts: list[dict]) -> list[dict]:
    """Our documents that are the cancelled one: same year and at least half of the words of the name.
    `starts` are "this may be called ..." clauses; they find a law printed inside a collection PDF."""
    wanted = words(name) or words(newer["title"])  # "the policy of 2014 issued earlier": the same subject
    if not wanted:
        return []
    found = []
    for d in docs:
        if d["doc_id"] != newer["doc_id"] and year in d["years"]:
            score = max(len(wanted & d["words"]), len(wanted & d["opening"])) / len(wanted)
            if score >= 0.5:  # a wide net: a person confirms every row
                found.append({"doc_id": d["doc_id"], "page_from": None, "page_to": None, "score": round(score, 2)})
    if found:
        return found
    for i, s in enumerate(starts):
        if year in s["years"] and len(wanted & s["words"]) / len(wanted) >= 0.8 \
                and (s["doc_id"], s["page"]) != (newer["doc_id"], newer["page"]):
            following = [t["page"] for t in starts if t["doc_id"] == s["doc_id"] and t["page"] > s["page"]]
            found.append({"doc_id": s["doc_id"], "page_from": s["page"],
                          "page_to": min(following) - 1 if following else None, "score": 1.0})
    return found


def find(clauses: list[dict], docs: list[dict]) -> list[dict]:
    """clauses: clause_id, text, doc_id, page, ministry. docs: doc_id, title, date."""
    opening: dict = {}  # many files have a code as their name (SW_DA_2013_...): use the first lines of the text too
    for c in clauses:
        if c["page"] <= 3 and len(opening.get(c["doc_id"], "")) < 900:
            opening[c["doc_id"]] = (opening.get(c["doc_id"], "") + " " + one_line(c["text"]))[:900].strip()
    for d in docs:
        d["words"] = words(d["doc_id"] + " " + d["title"])
        d["opening"] = words(opening.get(d["doc_id"], ""))
        d["years"] = years(d["doc_id"].replace("_", " ") + " " + d["title"] + " " + d["date"])
        d["title"] = d["title"] or opening.get(d["doc_id"], "")[:160]
    titles = {d["doc_id"]: d for d in docs}
    starts = []
    for c in clauses:
        text = clean(c["text"])
        for m in SHORT_TITLE.finditer(text):
            named = NAMED.findall(text[max(0, m.start() - 200):m.start()])
            if named:
                starts.append({"doc_id": c["doc_id"], "page": c["page"], "words": words(named[-1][0]), "years": {named[-1][1]}})
    rows, seen = [], set()
    for c in clauses:
        newer = {"doc_id": c["doc_id"], "page": c["page"], "title": titles.get(c["doc_id"], {}).get("title") or c["doc_id"]}
        for name, year, line in cancelled_names(c["text"]):
            for old in match_documents(name, year, newer, docs, starts):
                key = (old["doc_id"], old["page_from"], line)  # the index holds some documents twice
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"old_doc": old["doc_id"], "old_title": titles.get(old["doc_id"], {}).get("title", ""),
                             "page_from": old["page_from"], "page_to": old["page_to"], "match": old["score"],
                             "new_doc": c["doc_id"], "new_title": newer["title"], "new_clause": c["clause_id"],
                             "new_page": c["page"], "new_ministry": c["ministry"], "line": line, "confirmed_by": ""})
    return sorted(rows, key=lambda r: -r["match"])


# ------------------------------------------------------------------ used by the app
def load(path: Path = RULES) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


@lru_cache(maxsize=2)
def _confirmed(path: Path, stamp: float) -> list[dict]:
    return [r for r in load(path) if r["confirmed_by"]]


def notice(doc_id, page, path: Path = RULES):
    """The confirmed cancellation of this page of this document, or None."""
    if not doc_id or not path.exists():
        return None
    for r in _confirmed(path, os.path.getmtime(path)):
        if r["old_doc"] == doc_id and (r["page_from"] is None or (
                page is not None and r["page_from"] <= page <= (r["page_to"] or 10**6))):
            return {k: r[k] for k in ("new_doc", "new_title", "new_clause", "new_page", "new_ministry", "line")}
    return None


def mark(evidence: list, viewer, closest) -> list:
    """Adds the notice to every stored clause of a cancelled document.
    viewer(clause_id, doc_id, ministry, page, text) -> PDF viewer link. closest(doc_id) -> the clause of the newer
    document that answers the question, or None; added once, and only if no result comes from that document."""
    out, shown, warned = [], {e.document_id for e in evidence}, set()
    for e in evidence:
        n = notice(e.document_id, e.page) if e.source_kind == "corpus_clause" else None
        if n:
            n["new_title"] = shown_title(n["new_doc"], n["new_title"])
            n["viewer_url"] = viewer(n["new_clause"], n["new_doc"], n["new_ministry"], n["new_page"], n["line"])
            n["again"] = e.document_id in warned  # the full warning is above
            warned.add(e.document_id)
            if n["new_doc"] not in shown:
                shown.add(n["new_doc"])
                c = closest(n["new_doc"])
                if c:
                    n["now"] = {**c, "viewer_url": viewer(c["id"], c["doc_id"], c["ministry"], c["page"], c["text"])}
            e = e.model_copy(update={"cancelled": n})
        out.append(e)
    return out


# ------------------------------------------------------------------ command line
def index_clauses() -> list[dict]:
    from .clause_assist import ClauseStore
    got = ClauseStore()._collection().get(include=["documents", "metadatas"])
    return [{"clause_id": i, "text": t or "", "doc_id": m.get("doc_id") or "", "page": int(float(m.get("page_number") or 0)),
             "ministry": m.get("ministry") or ""} for i, t, m in zip(got["ids"], got["documents"], got["metadatas"])]


def known_documents() -> list[dict]:
    meta = json.loads((ROOT / "data" / "doc_metadata.json").read_text(encoding="utf-8"))
    nodes = json.loads(KG.read_text(encoding="utf-8"))["nodes"]
    docs = []
    for n in nodes:
        if n["node_type"] == "document":
            m = meta.get(n["doc_id"], {})
            docs.append({"doc_id": n["doc_id"], "title": (m.get("display_name") or n.get("program") or "").replace(" 00:00:00", ""),
                         "date": f"{n.get('circular_date') or ''} {m.get('date_display') or ''}"})
    return docs


def main():
    p = argparse.ArgumentParser(description="Find documents that a newer document has cancelled")
    p.add_argument("--confirm", help="numbers of the rows that are right, for example 1,3")
    p.add_argument("--by", default="", help="name of the person who read them")
    p.add_argument("--pages", help="with --confirm: only these pages of the old PDF, for example 11-34")
    p.add_argument("--undo", help="numbers of the rows to take back")
    a = p.parse_args()
    if a.confirm or a.undo:
        rows = load()
        chosen = {int(x) for x in (a.confirm or a.undo).split(",")}
        if a.confirm and not a.by.strip():
            raise SystemExit("Add your name: --by NAME")
        if not chosen <= set(range(1, len(rows) + 1)):
            raise SystemExit(f"Row numbers go from 1 to {len(rows)}")
        if a.pages and not (a.confirm and re.fullmatch(r"\d+-\d+", a.pages)):
            raise SystemExit("Write pages like this: --confirm 19 --pages 11-34")
        for i in chosen:
            rows[i - 1]["confirmed_by"] = a.by.strip() if a.confirm else ""
            if a.pages:
                rows[i - 1]["page_from"], rows[i - 1]["page_to"] = map(int, a.pages.split("-"))
    else:
        key = lambda r: (r["old_doc"], r["new_clause"], r["line"])
        confirmed = {key(r): r for r in load() if r["confirmed_by"]}
        clauses = index_clauses()
        rows = [confirmed.get(key(r), r) for r in find(clauses, known_documents())]
        print(f"{len(clauses)} clauses read, {len(rows)} possible cancelled documents")
    RULES.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    sheet = ROOT / "results" / "human" / "cancelled_rules_to_check.csv"
    with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["No", "OLD document", "OLD title", "Pages", "NEW document", "NEW title", "NEW page", "Cancelling line", "Confirmed by"])
        for i, r in enumerate(rows, 1):
            pages = f"{r['page_from']}-{r['page_to'] or 'end'}" if r["page_from"] else "all"
            w.writerow([i, r["old_doc"], r["old_title"], pages, r["new_doc"], r["new_title"], r["new_page"], r["line"], r["confirmed_by"]])
    print(f"Read this file in Excel: {sheet}\nConfirmed: {[i for i, r in enumerate(rows, 1) if r['confirmed_by']]}")


if __name__ == "__main__":
    main()
