import json
from unmochon_live import cancelled
from unmochon_live.schemas import Evidence

WIDOW = ("১৮. সরকার নীতিমালার সংশোধনের ক্ষমতা সংরক্ষণ করবে। ইতোপূর্বে জারিকৃত বিধবা ও স্বামী নিগৃহীতা নীতিমালা/২০১৩ "
         "বাতিল বলে গণ্য হবে। তবে উক্ত নীতিমালাধীনে গৃহীত ব্যবস্থা বলবৎ থাকবে।")


def clause(doc, page, text, n=1):
    return {"clause_id": f"{doc}_C{n:04d}", "text": text, "doc_id": doc, "page": page, "ministry": "Social Welfare"}


def doc(doc_id, title="", date=""):
    return {"doc_id": doc_id, "title": title, "date": date}


def test_names_and_quote_are_exact():
    [(name, year, line)] = cancelled.cancelled_names(WIDOW)
    assert name == "বিধবা ও স্বামী নিগৃহীতা নীতিমালা" and year == "2013"
    assert line in WIDOW and line.endswith("২০১৩ বাতিল বলে গণ্য হবে।")


def test_other_cancellations_are_ignored():
    assert not cancelled.cancelled_names("অসম্পূর্ণ আবেদনপত্র বাতিল বলে গণ্য হবে।")
    assert not cancelled.cancelled_names("সার ডিলার নীতিমালা-২০০৯ কার্যকর হওয়ার সাথে সাথে সকল প্রতিনিধির নিয়োগ বাতিল বলে গণ্য হবে")
    act = ("Labour Act, 1965 এর বিধানাবলী প্রযোজ্য হইবে না। ২৬। রহিতকরণ ও হেফাজত (১) এতদ্বারা The Bangladesh Agricultural "
           "Research Council Order, 1973, অতঃপর উক্ত Order বলিয়া উল্লিখিত, রহিত করা হইল।")
    assert [y for _, y, _ in cancelled.cancelled_names(act)] == ["1973"]


def test_old_document_is_found_by_its_first_page():
    rows = cancelled.find(
        [clause("New_2025", 20, WIDOW), clause("W_2013_00", 1, "বিধবা ও স্বামী পরিত্যক্তা মহিলাদের ভাতা নীতিমালা"),
         clause("OAA_2013_00", 1, "বয়স্ক ভাতা কর্মসূচি নীতিমালা")],
        [doc("New_2025", "বিধবা ভাতা"), doc("W_2013_00"), doc("OAA_2013_00")])
    assert [(r["old_doc"], r["new_clause"], r["confirmed_by"]) for r in rows] == [("W_2013_00", "New_2025_C0001", "")]


def test_law_inside_a_collection_gets_its_pages():
    title = "এই বিধিমালা ভূগর্ভস্থ পানি ব্যবস্থাপনা বিধিমালা, ১৯৮৭ নামে অভিহিত হইবে।"
    other = "এই আইন উদ্ভিদ সংগনিরোধ আইন, ১৯৯৫ নামে অভিহিত হইবে।"
    rows = cancelled.find([clause("013-057", 5, title), clause("013-057", 9, other, 2),
                           clause("New", 4, "ভূগর্ভস্থ পানি ব্যবস্থাপনা বিধিমালা, ১৯৮৭ এতদ্বারা রহিত করা হইল।")],
                          [doc("013-057"), doc("New")])
    assert [(r["old_doc"], r["page_from"], r["page_to"]) for r in rows] == [("013-057", 5, 8)]


def test_only_confirmed_rows_and_pages_are_shown(tmp_path):
    row = dict(old_doc="Old", page_from=5, page_to=8, new_doc="New", new_title="N", new_clause="New_C1", new_page=4,
               new_ministry="", line="x", confirmed_by="")
    path = tmp_path / "rules.json"
    path.write_text(json.dumps([row]), encoding="utf-8")
    assert cancelled.notice("Old", 6, path) is None
    path = tmp_path / "confirmed.json"
    path.write_text(json.dumps([{**row, "confirmed_by": "A"}]), encoding="utf-8")
    assert cancelled.notice("Old", 6, path)["new_clause"] == "New_C1"
    assert cancelled.notice("Old", 9, path) is None and cancelled.notice("New", 6, path) is None


def test_mark_adds_the_viewer_link(monkeypatch):
    row = {"new_doc": "New", "new_title": "N", "new_clause": "New_C1", "new_ministry": "", "new_page": 4, "line": "x"}
    monkeypatch.setattr(cancelled, "notice", lambda d, p: dict(row) if d == "Old" else None)
    ev = lambda *docs: [Evidence(id="a", text="t", source_kind="corpus_clause", document_id=d, page=1) for d in docs]
    viewer = lambda clause_id, *_: "/pdfjs/" + clause_id
    closest = lambda d: {"id": "New_C9", "doc_id": d, "ministry": "", "page": 5, "text": "নতুন নিয়ম"}
    old, new = cancelled.mark(ev("Old", "New"), viewer, closest)
    assert old.cancelled["viewer_url"] == "/pdfjs/New_C1" and new.cancelled is None
    assert "now" not in old.cancelled  # the newer document is among the results already
    first, second = cancelled.mark(ev("Old", "Old"), viewer, closest)
    assert first.cancelled["now"]["viewer_url"] == "/pdfjs/New_C9" and not first.cancelled["again"]
    assert "now" not in second.cancelled and second.cancelled["again"]
    assert "now" not in cancelled.mark(ev("Old"), viewer, lambda d: None)[0].cancelled


def test_newer_rule_is_shown_only_when_the_reranker_is_sure():
    from types import SimpleNamespace as NS
    from unmochon_live.original import OriginalBackend
    asked = {}
    def query(**k):
        asked.update(k)
        return {"ids": [["a", "b"]], "documents": [["ভিন্ন কথা", "বয়স ১৮ বছর"]], "metadatas": [[{"page_number": 1}, {"page_number": 5}]]}
    backend = OriginalBackend.__new__(OriginalBackend)
    cross = NS(predict=lambda pairs, batch_size: [0.9 if "১৮" in t else 0.1 for _, t in pairs])
    backend.original = NS(reranker=NS(cross=cross, cfg={"threshold": 0.7}), retriever=NS(
        model=NS(encode=lambda q: NS(tolist=lambda: [[0.0]])), collection=NS(query=query)))
    assert backend._closest("বয়স কত", "New")["id"] == "b" and asked["where"] == {"doc_id": "New"}
    backend.original.reranker.cfg["threshold"] = 0.95
    assert backend._closest("বয়স কত", "New") is None


def test_the_reranker_picks_the_line_that_is_marked(monkeypatch):
    from types import SimpleNamespace as NS
    from unmochon_live import original
    backend = original.OriginalBackend.__new__(original.OriginalBackend)
    backend.original = NS(reranker=NS(cross=NS(predict=lambda pairs, batch_size: [0.9 if "১৮" in t else 0.1 for _, t in pairs])))
    evidence = [Evidence(id="a", source_kind="corpus_clause", text="স্থায়ী বাসিন্দা হতে হবে;\nবয়স কমপক্ষে ১৮ বছর হতে হবে। আবেদন করতে হবে।"),
                Evidence(id="b", source_kind="corpus_clause", text="ছোট")]
    monkeypatch.setattr(original, "on_gpu", lambda: True)
    assert [e.answer_line for e in backend._answer_lines("বয়স", evidence)] == ["বয়স কমপক্ষে ১৮ বছর হতে হবে।", None]
    monkeypatch.setattr(original, "on_gpu", lambda: False)  # too slow on a processor: the browser counts words
    assert backend._answer_lines("বয়স", evidence) == evidence


def test_confirm_pages_survive_a_new_search(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir(), (tmp_path / "results" / "human").mkdir(parents=True)
    path = tmp_path / "data" / "cancelled_rules.json"
    monkeypatch.setattr(cancelled, "ROOT", tmp_path)
    monkeypatch.setattr(cancelled, "RULES", path)
    monkeypatch.setattr(cancelled, "load", lambda p=path: json.loads(p.read_text(encoding="utf-8")) if p.exists() else [])
    monkeypatch.setattr(cancelled, "index_clauses", lambda: [clause("New", 20, WIDOW), clause("W_2013", 1, "বিধবা ও স্বামী ভাতা")])
    monkeypatch.setattr(cancelled, "known_documents", lambda: [doc("New"), doc("W_2013")])
    for args in ([], ["--confirm", "1", "--pages", "11-34", "--by", "A"], []):
        monkeypatch.setattr("sys.argv", ["x", *args])
        cancelled.main()
    assert cancelled.notice("W_2013", 11, path) and not cancelled.notice("W_2013", 10, path)


def test_cancelled_rate_uses_dev_questions_only():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).parents[1] / "benchmarks/dataset300/cancelled_rate.py"
    spec = importlib.util.spec_from_file_location("cancelled_rate", path)
    rate = importlib.util.module_from_spec(spec); spec.loader.exec_module(rate)
    questions = list(rate.questions())
    assert len(questions) == 119 and all(q["split"] == "dev" for _, q in questions)
    assert rate.judge([{"cancelled": None}, {"cancelled": {"now": {"id": "x"}}}]) == {
        "first": False, "any": True, "all": False, "newer_rule": True}
    assert rate.judge([{"cancelled": {}}]) == rate.judge([]) == {"first": False, "any": False, "all": False, "newer_rule": False}
    # a comparison question: a copy of the document counts, the history box counts, folded changes do not
    seen = [{"document_id": "Old_copy", "history": {"shown": [], "more": [[{"id": "New_C1"}]], "others": []}}]
    copies = {"Old": {"Old", "Old_copy"}, "New": {"New"}}
    assert rate.editions_shown(seen, ["Old", "New"], copies) == {"results": False, "with_history": False}
    seen[0]["history"]["others"] = [{"id": "New_C0002"}]
    assert rate.editions_shown(seen, ["Old", "New"], copies) == {"results": False, "with_history": True}
