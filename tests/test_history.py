import csv
import json
import re
from pathlib import Path

import pytest

from unmochon_live import history
from unmochon_live.schemas import Evidence

OLD, NEW = "Policy_2013", "Policy_2024"
INCOME_OLD = "যোগ্যতা: ৫. বয়স কমপক্ষে ১৮ বছর হতে হবে; ৬. প্রার্থীর বার্ষিক গড় আয় অনূর্ধ্ব ১২,০০০ (বার হাজার) টাকা হতে হবে।"
INCOME_NEW = "৪. বয়স কমপক্ষে ১৮ বছর হতে হবে; ৫. প্রার্থীর বার্ষিক গড় আয় অনূর্ধ্ব ১৫,০০০ (পনের হাজার) টাকা হতে হবে।"
TABLE = ("অর্থবছর উপকারভোগী ভাতা বরাদ্দ 2013-14 | 1012.00 | 300 | 364.32 2014-15 | 1012.00 | 400 | 485.76 2015-16 | 1113.20 | 400 | 534.34 "
         "2016-17 | 1150.00 | 500 | 690.00 2017-18 | 1265.00 | 500 | 999.00")
POLICIES = [{"policy": "বিধবা ভাতা", "en": "Widow allowance", "editions": [
    {"date": "2013", "docs": [OLD]}, {"date": "2024-07-14", "docs": [NEW, "Copy_2024"]}]}]


def clause(doc, page, text, n=1):
    return {"clause_id": f"{doc}_C{n:04d}", "text": text, "doc_id": doc, "page": page, "ministry": "Social Welfare"}


CLAUSES = [clause(OLD, 6, INCOME_OLD), clause(NEW, 5, INCOME_NEW), clause("Copy_2024", 2, TABLE)]


@pytest.mark.parametrize("line, expected", [
    ("আয় অনূর্ধ্ব ১৫,০০০ (পনের হাজার) টাকা", [(15000, "টাকা")]),
    ("প্রতি ৮ (চার) মাসে একটি সভা", [(4, "মাস")]),  # OCR read ৪ as ৮: the words count
    ("৫.০০ (পাঁচ) লক্ষ টাকার সনদ", [(500000, "টাকা")]),
    ("টাকা ৫,০০০/- (পাঁচ হাজার) জমা", [(5000, "টাকা")]),
    ("অনূর্ধ্ব ৩৬,০০০ (Rist হাজার) টাকা", [(36000, "টাকা")]),  # the words cannot be read: the digits count
    ("বয়স ১৮-৫০ বছর", [(18, "বছর"), (50, "বছর")]),
    ("একটানা তিন মাস অনুপস্থিত", [(3, "মাস")]),
    ("within 72 hours", [(72, "ঘণ্টা")]),
    ("২০১৩-১৪ অর্থবছরে একটি কমিটি", []),
])
def test_numbers_of_a_line(line, expected):
    assert [(n["value"], n["unit"]) for n in history.numbers(history.clean(line))] == expected


def test_number_words():
    said = {"বার হাজার": 12000, "একশত পঞ্চাশ": 150, "তিন লক্ষ বিশ হাজার টাকা মাত্র": 320000, "পয়ত্রিশ": 35, "হাজার": None, "কমিটির": None}
    assert {k: history.in_words(k) for k in said} == said


def test_a_changed_and_an_unchanged_rule_are_followed():
    [policy] = history.build(CLAUSES, POLICIES)
    assert [[s["changed"] for s in r["steps"][1:]] for r in policy["rules"]] == [[[]], [["টাকা"]]]
    old, new = policy["rules"][1]["steps"]
    assert old["line"] in INCOME_OLD and new["line"] in INCOME_NEW  # exact quotes
    assert (old["page"], new["page"], new["clause_id"]) == (6, 5, f"{NEW}_C0001")


def test_different_rules_are_not_joined():
    other = clause(NEW, 9, "কমিটি প্রতি ৩ মাসে অন্তত একটি সভা আহ্বান করবে এবং কার্যবিবরণী পাঠাবে।")
    [policy] = history.build([CLAUSES[0], other], POLICIES)
    assert policy["rules"] == []


def test_a_table_row_must_prove_itself():
    good, odd = history.yearly_rates([clause("P", 4, TABLE)])
    assert [(r["year"], r["rate"]) for r in good] == [(2013, 300), (2014, 400), (2015, 400), (2016, 500)] and [r["year"] for r in odd] == [2017]
    assert [r["year"] for r in history.steps_of(good)] == [2013, 2014, 2016]


@pytest.fixture
def saved(tmp_path, monkeypatch):
    for name, file in (("HISTORY", "history.json"), ("SHEET", "sheet.csv"), ("EDITIONS", "editions.json")):
        monkeypatch.setattr(history, name, tmp_path / file)
    history.EDITIONS.write_text(json.dumps(POLICIES), encoding="utf-8")
    monkeypatch.setattr(history, "index_clauses", lambda: CLAUSES)
    history.scan()

    def answer(text, separator=","):
        rows = list(csv.reader(history.SHEET.read_text(encoding="utf-8-sig").splitlines()))
        for row, y in zip(rows[1:], text):
            row[1] = y
        with open(history.SHEET, "w", encoding="cp1252", errors="replace", newline="") as f:  # Excel can lose the Bangla letters
            csv.writer(f, delimiter=separator).writerows(rows)
        history.read("A")
        history.checked.__globals__["_checked"].cache_clear()
        return rows
    return answer


def found(question, *docs, closest=lambda doc_id: None, **more):
    text = {OLD: INCOME_OLD, NEW: INCOME_NEW, "Copy_2024": INCOME_NEW, "Other": "অন্য কথা"}
    evidence = [Evidence(id=d + "_C0001", text=text[d], source_kind="corpus_clause", document_id=d, page=1, **more) for d in docs]
    out = history.attach(evidence, question, lambda clause_id, *_: "/pdfjs/" + clause_id, closest)
    assert [e.id for e in out] == [e.id for e in evidence]  # the order of the results never changes
    return [e.history for e in out]


def test_only_checked_changes_are_shown(saved):
    assert found("বিধবা ভাতার আয়ের সীমা কত?", OLD) == [None]
    rows = saved("YYN", ";")  # edition, income, table
    assert [r[2][:7] for r in rows[1:]] == ["Is NEW ", "Same ru", "Are the"]
    [old, other] = found("বিধবা ভাতার আয়ের সীমা কত?", OLD, "Other")
    assert other is None and old["newer"]["bn"] == "২০২৪" and old["rates"] is None
    [[before, after]] = old["shown"]
    assert (before["values"], after["values"]) == ([[12000, "টাকা"]], [[15000, "টাকা"]])
    assert (before["latest"], after["latest"], after["viewer_url"]) == (False, True, f"/pdfjs/{NEW}_C0001")
    history.scan()  # answers survive a new scan
    assert [r["store"].get("answer") for r in history.questions(json.loads(history.HISTORY.read_text(encoding="utf-8")))] == ["Y", "Y", "N"]
    saved("YNY")
    assert found("বিধবা ভাতার আয়ের সীমা কত?", OLD)[0]["shown"] == []
    saved("NYY")
    assert found("বিধবা ভাতার আয়ের সীমা কত?", OLD) == [None]


def test_a_new_scan_never_deletes_answers_that_were_not_read(saved):
    sheet = history.SHEET.read_text(encoding="utf-8-sig").replace("\n1,,", "\n1,Y,", 1)
    history.SHEET.write_text(sheet, encoding="utf-8")
    with pytest.raises(SystemExit, match="--read"):
        history.scan()
    assert history.SHEET.read_text(encoding="utf-8") == sheet
    history.read("A")
    history.scan()  # now they are kept in the result
    assert history.filled() == {"1": "Y"}


def test_history_box(saved):
    saved("YYY")
    asked = []
    closest = lambda doc_id: asked.append(doc_id) or {"id": doc_id + "_C0009", "doc_id": doc_id, "ministry": "", "page": 3, "text": "নতুন নিয়ম"}
    # the monthly amount comes from the yearly table; the newest edition is asked because it is not among the results
    [h] = found("বিধবা ভাতা মাসে কত টাকা?", OLD, closest=closest)
    assert h["rates"]["steps"] == [[2013, 300], [2014, 400], [2016, 500]] and not h["shown"] and len(h["more"]) == 1
    assert asked == [NEW] and h["others"][0]["viewer_url"] == f"/pdfjs/{NEW}_C0009"
    # an old year: the rule of that year is marked, and the table starts there
    asked.clear()
    [new, copy] = found("২০১৫ সালে বিধবা ভাতার আয়ের সীমা কত ছিল?", NEW, "Copy_2024", closest=closest)
    assert [s["then"] for s in new["shown"][0]] == [True, False] and new["asked"] == 2015 and not asked and "shown" not in copy
    assert found("২০১৫ সালে বিধবা ভাতা কত টাকা ছিল?", NEW)[0]["rates"]["steps"][0] == [2014, 400]
    # a comparison question asks the missing edition too; a web result has no history
    assert found("বিধবা ভাতার নীতিমালা কীভাবে বদলেছে?", NEW, closest=closest)[0]["same_rule"] is False and asked == [OLD]
    web = Evidence(id="WEB_1", text="x", source_kind="official_web", document_id=OLD)
    assert history.attach([web], "বিধবা ভাতা", None, None)[0].history is None


def test_the_question_decides_when_a_document_serves_several_policies(tmp_path):
    policy = lambda name, old: {"policy": name, "en": "", "rules": [], "rates": [], "editions": [
        {"date": "2013", "docs": [old], "title": ""}, {"date": "2025", "docs": [NEW], "title": "", "answer": "Y"}]}
    path = tmp_path / "h.json"
    path.write_text(json.dumps([policy("চা-শ্রমিক", "Tea"), policy("হিজড়া জনগোষ্ঠী", "Hijra")]), encoding="utf-8")
    e = Evidence(id="x", text="t", source_kind="corpus_clause", document_id=NEW, page=1)
    asked = []
    ask = lambda q: history.attach([e], q, None, asked.append, path)[0].history
    assert ask("ভাতা কত?") is None
    assert ask("হিজড়া ভাতা কি বদলেছে?")["policy"]["bn"] == "হিজড়া জনগোষ্ঠী" and asked == ["Hijra"]


def test_edition_list_names_real_documents():
    known = {n["doc_id"] for n in json.loads((history.ROOT / "data/govkg/govkg.json").read_text(encoding="utf-8"))["nodes"] if n["node_type"] == "document"}
    team = {x["pair_id"] for x in json.loads(history.TEAM_PAIRS.read_text(encoding="utf-8"))["pairs"]}
    for p in json.loads(history.EDITIONS.read_text(encoding="utf-8")):
        assert len(p["editions"]) > 1 and set(p.get("team_pairs", [])) <= team
        assert {d for e in p["editions"] for d in e["docs"]} <= known
        dates = [e["date"] for e in p["editions"] if e["date"][:1].isdigit()]
        assert dates == sorted(dates) and all(re.fullmatch(r"\d{4}(-\d\d-\d\d)?|\?|", e["date"]) for e in p["editions"])


def test_team_values():
    said = {"≤10,000 tk": 10000, "27.22 lakh": 2722000, "Three dealers per union": 3, "Bank solvency certificate of Tk 5.00 lakh": 500000}
    assert {k: history.team_value(k) for k in said} == said
