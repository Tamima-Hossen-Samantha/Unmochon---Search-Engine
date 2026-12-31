import json
import io
import re
import wave

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from unmochon_live import clause_assist as ca
from unmochon_live.clause_assist_routes import install_clause_assist

CID = "SW_DA_2013_00_Policy_v1_C0030"
TEXT = "প্রার্থীর বয়স অবশ্যই ১৮ বছর হতে হবে এবং বার্ষিক আয় অনূর্ধ্ব ৩৬,০০০ টাকা হবে।"


class Store:
    def get(self, cid):
        return {"clause_id": cid, "text": TEXT, "doc_id": "D", "ministry": "SW", "page": 5,
                "bbox": [10, 20, 300, 80]} if cid == CID else None


class Prov:
    def __init__(self, out="সহজ ব্যাখ্যা।", boom=False):
        self.name, self.model, self.out, self.boom, self.calls = "fake", "m", out, boom, 0

    def explain(self, text, facts):
        self.calls += 1
        if self.boom:
            raise RuntimeError("down")
        return self.out


class Tr:
    model_name = "nllb"
    calls = 0

    def to_english(self, t):
        Tr.calls += 1
        return "plain explanation"


class FakeTTS:
    def __init__(self, boom=False):
        self.boom, self.calls = boom, []

    def synth(self, text, lang):
        if self.boom:
            raise RuntimeError("no model")
        self.calls.append((text, lang))
        return ca.wav_bytes(__import__("numpy").zeros(160, dtype="float32"), 16000)


def svc(tmp_path, prov=None, tts=None):
    p = prov or Prov()
    return ca.ClauseAssist(store=Store(), provider_factory=lambda: p, translator=Tr(),
                           tts=tts or FakeTTS(), cache_dir=tmp_path), p


def test_explanation_cached_and_translated(tmp_path):
    s, p = svc(tmp_path)
    a = s.explanation(CID, "bn")
    assert a["explanation"] == "সহজ ব্যাখ্যা।" and a["cached"] is False and a["machine_translated"] is False
    b = s.explanation(CID, "bn")
    assert b["cached"] is True and p.calls == 1
    Tr.calls = 0
    e1, e2 = s.explanation(CID, "en"), s.explanation(CID, "en")
    assert e1["explanation"] == "plain explanation" and e1["machine_translated"] and Tr.calls == 1


def test_provider_failure_gives_no_made_up_text(tmp_path):
    s, _ = svc(tmp_path, prov=Prov(boom=True))
    r = s.explanation(CID, "bn")
    assert r["explanation"] is None and r["error"]


def test_failure_while_ollama_is_away_does_not_stay(tmp_path):
    provider = Prov(boom=True)
    s, _ = svc(tmp_path, prov=provider)
    assert s.explanation(CID, "bn")["explanation"] is None
    provider.boom = False
    assert s.explanation(CID, "bn")["explanation"] == "সহজ ব্যাখ্যা।"


def test_numbers_alone_are_not_sent_to_the_translation_model():
    t, asked = ca.Translator(), []
    t._translate = lambda piece: asked.append(piece) or f"<{len(asked)}>"
    assert t.to_english("১০. সদস্য হতে হবে। ২৫।") == "10. <1> 25."
    assert t.to_english("ড. মোঃ রহমান, মহাপরিচালক") == "<2>" and t.to_english("ক. ১. নাগরিক হতে হবে।") == "<3>"
    assert asked == ["সদস্য হতে হবে।", "ড. মোঃ রহমান, মহাপরিচালক", "ক. ১. নাগরিক হতে হবে।"]


def test_missing_clause(tmp_path):
    s, _ = svc(tmp_path)
    assert s.explanation("X_C1", "bn") is None and s.audio("X_C1", "clause", "bn") == (None, "none")


def test_audio_clause_is_bangla_and_cached(tmp_path):
    tts = FakeTTS()
    s, _ = svc(tmp_path, tts=tts)
    data, st = s.audio(CID, "clause", "en")       # clause is always read in Bangla
    assert st == "miss" and tts.calls[0][1] == "bn"
    with wave.open(io.BytesIO(data)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
    assert s.audio(CID, "clause", "en")[1] == "hit" and len(tts.calls) == 1


def test_real_extractors_feed_template():
    facts = ca.extract_facts(TEXT)
    assert "extract_age" in facts and "extract_income_limit" in facts


def app_with(tmp_path, tts=None, session=True):
    app = FastAPI()
    s, _ = svc(tmp_path, tts=tts)

    def origin(req):
        if req.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "x")
    install_clause_assist(app, origin, lambda req: session, assist=s)
    return TestClient(app)


def test_routes(tmp_path):
    c = app_with(tmp_path)
    r = c.get(f"/ui/clause/{CID}")
    assert r.status_code == 200 and r.json()["page"] == 5 and r.json()["bbox"] == [10, 20, 300, 80]
    assert c.get(f"/ui/clause/{CID}/explain?lang=en").json()["machine_translated"] is True
    a = c.get(f"/ui/clause/{CID}/audio?part=explanation&lang=bn")
    assert a.status_code == 200 and a.headers["content-type"] == "audio/wav" and a.headers["x-tts-cache"] == "miss"
    assert c.get(f"/ui/clause/{CID}/audio?part=explanation&lang=bn").headers["x-tts-cache"] == "hit"
    assert c.get("/ui/clause/not-a-clause").status_code == 404
    assert c.get("/ui/clause/Y_C0001").status_code == 404
    assert c.get(f"/ui/clause/{CID}/audio?part=other").status_code == 422
    assert c.get(f"/ui/clause/{CID}", headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_routes_need_session_and_fall_back_to_browser_voice(tmp_path):
    assert app_with(tmp_path, session=False).get(f"/ui/clause/{CID}").status_code == 401
    r = app_with(tmp_path, tts=FakeTTS(boom=True)).get(f"/ui/clause/{CID}/audio?part=clause")
    assert r.status_code == 503 and r.json()["fallback"] == "browser"


def test_clause_ids_with_spaces_and_bangla_route(tmp_path):
    assert ca.parse_bbox("[1, 2, 3, 4]") == [1.0, 2.0, 3.0, 4.0]
    from unmochon_live.clause_assist_routes import CLAUSE_ID
    assert CLAUSE_ID.match("SW_DEPR_Bede, Dalit, AND Harijan_2013_00_Policy_v3_C0012")
    assert CLAUSE_ID.match("2025.07.17-495- ছোট মনি নিবাস_C0001")


def test_official_pdf_host_rules_and_fetch():
    import httpx
    assert ca.pdf_host_allowed("https://dss.gov.bd/x.pdf")
    assert ca.pdf_host_allowed("http://www.moa.gov.bd/a/b.pdf")
    assert not ca.pdf_host_allowed("https://evil.example/x.pdf")
    assert not ca.pdf_host_allowed("https://gov.bd.evil.example/x.pdf")
    assert not ca.pdf_host_allowed("file:///etc/passwd")
    assert not ca.pdf_host_allowed("https://user:pw@dss.gov.bd/x.pdf")

    def handler(req):
        if req.url.path == "/ok.pdf":
            return httpx.Response(200, content=b"%PDF-1.7 body")
        if req.url.path == "/hop":
            return httpx.Response(302, headers={"location": "/ok.pdf"})
        if req.url.path == "/away":
            return httpx.Response(302, headers={"location": "https://evil.example/x.pdf"})
        return httpx.Response(200, content=b"<html>not a pdf</html>")

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    assert ca.fetch_pdf("https://dss.gov.bd/hop", client=client).startswith(b"%PDF")
    with pytest.raises(RuntimeError):
        ca.fetch_pdf("https://dss.gov.bd/away", client=client)  # redirect off government hosts
    with pytest.raises(RuntimeError):
        ca.fetch_pdf("https://dss.gov.bd/page", client=client)  # HTML, not a PDF


def test_source_pdf_route(tmp_path, monkeypatch):
    class Assist:
        def source_pdf(self, cid):
            if cid.startswith("NOURL"):
                return None
            if cid.startswith("FAIL"):
                raise RuntimeError("tls")
            return b"%PDF-1.7"
    app = FastAPI()
    install_clause_assist(app, lambda r: None, lambda r: True, assist=Assist())
    c = TestClient(app)
    r = c.get("/ui/clause/SW_X_v1_C0001/source")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-unmochon-document")
    assert c.get("/ui/clause/NOURL_v1_C0001/source").status_code == 404
    assert c.get("/ui/clause/FAIL_v1_C0001/source").status_code == 502


def test_context_returns_neighbours_in_order(tmp_path):
    class DocStore:
        def get(self, cid):
            texts = {"D_v1_C0004": "ক।", "D_v1_C0005": "খ।", "D_v1_C0006": "গ।"}
            return {"clause_id": cid, "text": texts[cid], "page": 3} if cid in texts else None
    a = ca.ClauseAssist(store=DocStore(), provider_factory=lambda: Prov(), translator=Tr(),
                        tts=FakeTTS(), cache_dir=tmp_path)
    ctx = a.context("D_v1_C0005", 2)
    assert [c["clause_id"] for c in ctx] == ["D_v1_C0004", "D_v1_C0005", "D_v1_C0006"]
    assert [c["target"] for c in ctx] == [False, True, False]
    assert a.context("not-a-clause-id") == []


def test_chain_tts_falls_back_and_route_sends_mp3():
    class Bad:
        MODELS = {"bn": "edge:x"}
        def synth(self, t, l):
            raise OSError("offline")
    class Good:
        MODELS = {"bn": "mms"}
        def synth(self, t, l):
            return b"RIFFok"
    assert ca.ChainTTS([Bad(), Good()]).synth("ক", "bn") == b"RIFFok"
    with pytest.raises(RuntimeError):
        ca.ChainTTS([Bad()]).synth("ক", "bn")

    class Assist:
        def audio(self, cid, part, lang):
            return b"ID3\x04mp3data", "miss"
    app = FastAPI()
    install_clause_assist(app, lambda r: None, lambda r: True, assist=Assist())
    r = TestClient(app).get("/ui/clause/SW_X_v1_C0001/audio?part=clause&lang=bn")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"


def test_resolve_doc_stays_inside_pdf_folder(tmp_path):
    import base64
    from unmochon_live.clause_assist_routes import resolve_doc
    (tmp_path / "social_welfare").mkdir()
    (tmp_path / "social_welfare" / "বিধবা A.pdf").write_bytes(b"%PDF-1.7")
    (tmp_path.parent / "secret.pdf").write_bytes(b"%PDF")
    tok = lambda s: base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")
    assert resolve_doc(tok("social_welfare/বিধবা A.pdf"), tmp_path).name == "বিধবা A.pdf"
    assert resolve_doc(tok("../secret.pdf"), tmp_path) is None
    assert resolve_doc(tok("social_welfare/x.txt"), tmp_path) is None
    assert resolve_doc("not/valid", tmp_path) is None


def test_focus_line_only_if_part_of_clause(tmp_path):
    a, _ = svc(tmp_path)
    part = " ".join(TEXT.split()[:4])
    assert a.clause(CID, part)["text"] == part
    assert a.clause(CID, "সম্পূর্ণ অন্য কোনো লেখা যা এখানে নেই")["text"] == " ".join(TEXT.split())
    assert a.clause(CID, "")["text"] == " ".join(TEXT.split())


def test_locate_line_in_text_pdf(tmp_path):
    fitz = pytest.importorskip("fitz")
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Header line of the policy", fontsize=12)
    page.insert_text((72, 400), "Applicants must be at least 18 years old", fontsize=12)
    pdf = tmp_path / "t.pdf"
    doc.save(str(pdf))
    res = ca.locate_line(pdf, 1, "Applicants must be at least 18 years old")
    assert res["method"] == "text" and len(res["rects"]) == 1
    x0, y0, x1, y1 = res["rects"][0]
    assert 380 < y1 < 420 and y1 - y0 < 30        # just that line, not the page
    assert ca.locate_line(pdf, 9, "anything at all")["rects"] == []


def test_match_line_groups_ocr_words_into_printed_lines():
    # OCR word boxes (PDF points) for a header, the answer split over two printed lines with OCR
    # noise ("বযস" for "বয়স"), then another line
    boxes = [(30, 30, 60, 40, "শিরোনাম"), (70, 30, 90, 40, "লাইন"),
             (30, 140, 40, 150, "খ"), (45, 140, 70, 150, "বযস"), (75, 140, 110, 150, "অবশ্যই"), (115, 140, 125, 150, "১৮"),
             (130, 140, 160, 150, "বছরের"), (30, 160, 60, 170, "ঊর্ধ্বে"), (65, 160, 80, 170, "হতে"), (85, 160, 100, 170, "হবে"),
             (30, 220, 40, 230, "গ"), (45, 220, 90, 230, "স্বাস্থ্যগত"), (95, 220, 120, 230, "অবস্থা")]
    rects = ca.match_line("(খ) বয়স অবশ্যই ১৮ বছরের ঊর্ধ্বে হতে হবে।", boxes)
    assert sorted(r[1] for r in rects) == [140, 160]           # the two printed lines only
    assert ca.match_line("সম্পূর্ণ আলাদা কোনো লেখা এখানে", boxes) == []


def test_locate_uses_saved_layout_word_boxes(tmp_path, monkeypatch):
    fitz = pytest.importorskip("fitz")
    doc = fitz.open()
    doc.new_page(width=600, height=800)     # scanned page: no text layer
    pdf = tmp_path / "SW_scan_v1.pdf"
    doc.save(str(pdf))
    boxes = tmp_path / "word_boxes"
    boxes.mkdir()
    # 150-dpi image of a 600x800 pt page = 1250x1667 px; answer words on one printed line at y=500px
    words = [{"text": t, "bbox": [100 + 120 * i, 500, 200 + 120 * i, 540]} for i, t in enumerate(["বয়স", "অবশ্যই", "১৮", "বছর"])]
    (boxes / "SW_scan_v1_p001.json").write_text(json.dumps(
        {"image_width": 1250, "image_height": 1667, "words": [{"text": "শিরোনাম", "bbox": [100, 100, 300, 140]}] + words},
        ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("WORD_BOX_DIR", str(boxes))
    ca._WORD_BOX_FILES.clear()
    res = ca.locate_line(pdf, 1, "বয়স অবশ্যই ১৮ বছর", doc_id="SW_scan_v1")
    assert res["method"] == "saved_word_boxes" and len(res["rects"]) == 1
    assert abs(res["rects"][0][1] - 500 * 800 / 1667) < 1      # scaled from image pixels to PDF points


def test_line_band_estimates_answer_lines_inside_clause_box():
    text = "শিরোনাম লাইন এখানে\n(ক) নাগরিকত্ব: প্রার্থীকে নাগরিক হতে হবে;\n(খ) বয়স: বয়স অবশ্যই ১৮ (আঠারো)\nবছরের ঊর্ধ্বে হতে হবে।\n(গ) স্বাস্থ্যগত অবস্থা: অক্ষম"
    band = ca.line_band(text, "(খ) বয়স: বয়স অবশ্যই ১৮ (আঠারো) বছরের ঊর্ধ্বে হতে হবে।", [50, 100, 550, 600])
    assert band == [50, 300.0, 550, 500.0]           # rows 3-4 of 5 inside the 500-pt-high box
    assert ca.line_band("one line only", "one line only", [0, 0, 10, 10]) is None


def test_line_band_caps_long_quotes_at_three_lines():
    rows = "\n".join(f"সারি {i} জেলা উপজেলা বরাদ্দ" for i in range(20))
    band = ca.line_band(rows, " ".join(f"সারি {i} জেলা উপজেলা বরাদ্দ" for i in range(20)), [0, 0, 100, 200])
    assert band[3] - band[1] <= 3 * 200 / 20 + 0.01


def test_web_passage_opens_with_answer_line_and_explanation(tmp_path):
    """A web result uses the same panel as a stored clause: its text comes from the saved official page."""
    from unmochon_live.web import OfficialFetcher, Page, answer_line, page_key, saved_passage
    url, row = "https://land.gov.bd/fee", "১ | মিউটেশন | কোর্ট ফি = ২০ টাকা"
    OfficialFetcher(None, saved_dir=tmp_path).save(url, Page(url, "ভূমি", [
        "সেবার ফি\nক্রমিক | সেবা | ফি\n" + row + "\n২ | ই-পর্চা | ফি = ১০০ টাকা", "যোগাযোগ করুন এই ঠিকানায়"], [], "2026-12-30T00:00:00+00:00", "x"))
    pid = f"WEB_{page_key(url)}_C0000"

    class Web:
        def get(self, cid):
            return saved_passage(tmp_path, cid)
    assert answer_line("ই-নামজারির ফি কত টাকা?", Web().get(pid)["text"]) == row
    assert answer_line("পাসপোর্ট", row) is None
    s = ca.ClauseAssist(store=Web(), provider_factory=lambda: Prov(), translator=Tr(), tts=FakeTTS(), cache_dir=tmp_path / "c")
    assert s.clause(pid, row)["text"] == row and s.explanation(pid, "bn", row)["explanation"]
    context = s.context(pid, 3)
    assert [x["target"] for x in context] == [True, False] and row in context[0]["lines"]
    for bad in (pid[:-1] + "9", "WEB_../../secret_C0000", "WEB_" + "0" * 24 + "_C0000"):
        assert Web().get(bad) is None


def test_website_copy_keeps_the_design_and_runs_nothing():
    from unmochon_live.web_page import live_link, page_copy, same_line
    html = ('<html><head><base href="https://evil.example/"><link rel="stylesheet" href="/a.css"><script>x()</script>'
            '<style>b{background:url(/i.png)}</style></head><body onload="x()"><a href="javascript:x()">এক</a><a href="/two">দুই</a>'
            '<form action="/send"><p style="background:url(p.png)">ফি ২০ টাকা</p></form><iframe src="https://evil.example"></iframe></body></html>')
    out = page_copy(html, "https://land.gov.bd/fee/", "2026-12-30T00:00:00+00:00", 'ফি "২০" টাকা')
    for bad in ("x()", "evil.example", "<iframe", "/send", "<base", "javascript:"):
        assert bad not in out
    for good in ("https://land.gov.bd/a.css", "https://land.gov.bd/i.png", "https://land.gov.bd/fee/p.png",
                 "https://land.gov.bd/two", "ফি ২০ টাকা", "/static/page.js", "/pdfjs/web/unmochon_tooltip.js"):
        assert good in out
    passages = ["আবেদন\nবয়স ৬৫ বছর বা তার বেশি হতে হবে।", "যোগাযোগ করুন এই ঠিকানায় আজই"]
    assert same_line("বয়স ৬৫ বছর বাা তার বেশি হতে হবে", passages) == "বয়স ৬৫ বছর বা তার বেশি হতে হবে।"  # reading error
    assert same_line("সার ডিলার নিয়োগের আবেদন ফি জমা দিতে হবে", passages) is None
    assert live_link("https://a.gov.bd/x", "এক দুই তিন").startswith("https://a.gov.bd/x#:~:text=")


def test_website_page_of_a_web_result_and_of_a_stored_clause(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from unmochon_live.clause_assist_routes import install_clause_assist
    from unmochon_live.web import OfficialFetcher, page_key, parse_page
    url, line = "https://dss.gov.bd/page", "আবেদনকারীর বয়স ৬৫ বছর বা তার বেশি হতে হবে।"
    f = OfficialFetcher(None, saved_dir=tmp_path)
    f.save(url, parse_page(url, f"<html><body><p>{line}</p></body></html>".encode()))
    clauses = {"D_C0001": line, "D_C0002": "সার ডিলার নিয়োগের আবেদন ফি জমা দিতে হবে", f"WEB_{page_key(url)}_C0000": line}

    async def down(_):
        raise OSError
    f.fetch = down
    app = FastAPI()
    install_clause_assist(app, lambda r: None, lambda r: True, fetcher=f, assist=type("A", (), {
        "clause": lambda self, i: {"text": clauses[i], "source_url": url} if i in clauses else None})())
    get = lambda i: TestClient(app).get("/ui/page/" + i, follow_redirects=False)
    page = get("D_C0001")
    assert page.status_code == 200 and line in page.text and "script-src 'self'" in page.headers["content-security-policy"]
    assert get(f"WEB_{page_key(url)}_C0000").status_code == 200
    assert get("D_C0002").headers["location"].startswith(url + "#:~:text=")  # not on the page: the live website
    assert get("X_C0009").status_code == 404
    (tmp_path / (page_key(url) + ".html")).unlink()
    assert get(f"WEB_{page_key(url)}_C0000").headers["location"] == "/static/clause.html"


def test_translation_of_the_text_warns_when_numbers_change(tmp_path):
    class Translate:
        model_name = "t"

        def __init__(self, out):
            self.out = out

        def to_english(self, text):
            return self.out
    good, bad = "Age must be 18 and income at most 36,000 taka.", "Age must be 18 and income at most 3,600 taka."
    for i, (out, ok) in enumerate(((good, True), (bad, False))):
        s = ca.ClauseAssist(store=Store(), translator=Translate(out), tts=FakeTTS(), cache_dir=tmp_path / str(i))
        assert s.translation(CID) == {"clause_id": CID, "translation": out, "numbers_ok": ok}
        assert s.translation("X_C1") is None


def test_fee_amounts_are_copied_in_taka_and_failures_are_not_remembered(tmp_path):
    row = "১ | মিউটেশন | আবেদনের কোর্ট ফি = ২০ টাকা ডিসিআর ফি = ১,১০০ টাকা"

    class Row(Store):
        def get(self, cid):
            return {**super().get(CID), "text": row} if cid == CID else None

    class Rupees:
        model_name = "t"

        def to_english(self, text):
            return "It costs Rs. 500 or 70 rupees." if "খরচ" in text else "Fee."
    s = ca.ClauseAssist(store=Row(), translator=Rupees(), provider_factory=lambda: Prov(boom=True), tts=FakeTTS(), cache_dir=tmp_path)
    assert s.translation(CID) == {"clause_id": CID, "translation": "1; Fee.; Fee = 20 taka; Fee = 1100 taka".replace("1100", "1,100"), "numbers_ok": True}
    assert s._english("খরচ") == "It costs 500 taka or 70 taka."
    app = FastAPI()
    install_clause_assist(app, lambda r: None, lambda r: True, assist=s)
    r = TestClient(app).get(f"/ui/clause/{CID}/explain")
    if r.json()["explanation"] is None:
        assert r.headers["cache-control"] == "no-store" and "down" in r.json()["error"]


def test_speech_has_no_signs_and_offline_voice_is_not_kept(tmp_path):
    assert ca.spoken("১ | মিউটেশন | কোর্ট ফি = ২০ টাকা ডিসিআর ফি + নোটিশ ফি = ৭০ টাকা") == \
        "মিউটেশন। কোর্ট ফি, ২০ টাকা। ডিসিআর ফি ও নোটিশ ফি, ৭০ টাকা"

    class Voice:
        MODELS = {"bn": "edge:x"}
        data = b"RIFFoffline"

        def synth(self, text, lang):
            return self.data
    s = ca.ClauseAssist(store=Store(), tts=Voice(), cache_dir=tmp_path)
    assert s.audio(CID, "clause", "bn") == (b"RIFFoffline", "offline")
    Voice.data = b"ID3natural"
    assert s.audio(CID, "clause", "bn") == (b"ID3natural", "miss")


def test_explanation_with_a_number_not_in_the_text_is_marked(tmp_path):
    assert ca.numbers("১,১০০ টাকা ও 20") == ["1100", "20"]

    class Says:
        name = "says"

        def __init__(self, out):
            self.out = out

        def explain(self, text, facts):
            return self.out
    number = (ca.numbers(TEXT) or ["1"])[0]
    for i, (out, ok) in enumerate((("সহজ কথা।", True), (f"ফি {number} টাকা।", number in ca.numbers(TEXT)), ("ফি ৯৮৭৬৫ টাকা।", False))):
        s = ca.ClauseAssist(store=Store(), provider_factory=lambda: Says(out), tts=FakeTTS(), cache_dir=tmp_path / str(i))
        assert s.explanation(CID, "bn")["numbers_ok"] is ok


def test_english_explanation_comes_from_the_text_and_wrong_answers_are_retried(tmp_path):
    fee = "রিভিউ ডিসিআর ফি = ১১০০ টাকা"
    answers = ["费用 is 1100 taka.", "The DR fee is 1100 taka."]
    p = ca.OllamaProvider()
    p._generate = lambda prompt: answers.pop(0) if answers else "The review DCR fee is 1100 taka."
    assert p.explain_english(fee) == "The review DCR fee is 1100 taka."
    answers = ["The review DCR fee is 900 taka.", "The review DCR fee is 1100 taka."]
    p = ca.OllamaProvider()
    p._generate = lambda prompt: answers.pop(0)
    assert p.explain_english(fee) == "The review DCR fee is 1100 taka." and not answers

    class Row(Store):
        def get(self, cid):
            return {**super().get(CID), "text": fee}
    p._generate = lambda prompt: "The review DCR fee is 1100 taka." if "in English" in prompt else "রিভিউ ডিসিআর ফি ১১০০ টাকা।"
    s = ca.ClauseAssist(store=Row(), translator=Tr(), provider_factory=lambda: p, tts=FakeTTS(), cache_dir=tmp_path)
    r = s.explanation(CID, "en")
    assert r["explanation"] == "The review DCR fee is 1100 taka." and r["numbers_ok"] and not r["machine_translated"]
    p.explain_english = lambda text: None  # not possible: the Bangla explanation is translated
    s.cache = tmp_path / "other"
    assert s.explanation(CID, "en")["machine_translated"]


def test_saved_website_copy_keeps_its_stylesheets(tmp_path):
    import asyncio
    import types
    import httpx
    from unmochon_live.web import OfficialFetcher, parse_page
    asked = []

    def site(request):
        asked.append(str(request.url))
        if request.url.path == "/css/a.css":
            return httpx.Response(200, headers={"content-type": "text/css"}, text="b{background:url(../i.png)}</style><script>x()</script>")
        if request.url.path == "/moved.css":
            return httpx.Response(302, headers={"location": "https://storage.example/main.css"})
        return httpx.Response(404)

    async def dns(_):
        return None
    f = OfficialFetcher(types.SimpleNamespace(web_timeout=5, web_max_bytes=10000), transport=httpx.MockTransport(site), resolver=dns, saved_dir=tmp_path)
    url = "https://msw.gov.bd/p"
    html = ('<html><head><link rel="stylesheet" href="/css/a.css"><link rel="stylesheet" href="/gone.css"><link rel="stylesheet" href="/moved.css">'
            '<link rel="stylesheet" href="https://other.example/x.css"></head><body><p>আবেদনকারীর বয়স ৬৫ বছর বা তার বেশি হতে হবে।</p></body></html>')
    page = asyncio.run(f.add_styles(url, parse_page(url, html.encode())))
    assert 'url("https://msw.gov.bd/i.png")' in page.html and "</style><script>" not in page.html
    assert sorted(asked) == ["https://msw.gov.bd/css/a.css", "https://msw.gov.bd/gone.css", "https://msw.gov.bd/moved.css"]  # official sites only
    asyncio.run(f.add_styles(url, f.saved(url)))
    assert 'href="https://storage.example/main.css"' in page.html
    assert len(asked) == 3  # kept in the saved copy, not asked again


def test_quote_that_left_out_a_short_sentence_is_found():
    text = "১. বিজ্ঞপ্তি ব্যতীত ডিলার নিয়োগের জন্য কোনো আবেদন গ্রহণ করা যাবে না; গ্রহণ; এবং আবেদন ফি বাবদ প্রাপ্ত অর্থ কোষাগারে জমা হবে।"
    assert ca.part_of(text, text.replace("গ্রহণ; ", "")) == text
    assert ca.part_of(text, "আবেদন ফি বাবদ") == "আবেদন ফি বাবদ"
    assert ca.part_of(text, "এই কথাটি ধারায় কোথাও নেই তাই এটি দেখানো যাবে না") is None


def test_scanned_page_is_read_on_the_model_server(tmp_path, monkeypatch):
    fitz = pytest.importorskip("fitz")
    pdf, asked = tmp_path / "scan.pdf", []
    doc = fitz.open()
    doc.new_page(width=500, height=700)
    doc.save(str(pdf))
    k = ca.OCR_DPI / 72
    words = [[x * k, 100 * k, (x + 40) * k, 112 * k, w] for x, w in ((50, "বয়স"), (100, "অবশ্যই"), (150, "১৮/২০"), (200, "বছর"), (250, "অন্য"))]
    monkeypatch.setenv("MODEL_SERVER", "https://x.example/k")
    monkeypatch.setattr(ca.remote, "page_words", lambda png: asked.append(png[:4]) or words)
    res = ca.locate_line(pdf, 1, "বয়স অবশ্যই ১৮/২০ বছর", local_ocr=False)
    assert res == {"rects": [[50, 100, 240, 112]], "method": "ocr"} and asked == [b"\x89PNG"]

    def away(_):
        raise ca.remote.ServerDown("away")
    monkeypatch.setattr(ca.remote, "page_words", away)
    assert ca.locate_line(pdf, 1, "বয়স অবশ্যই", local_ocr=False) == {"rects": [], "method": "later"}  # nothing heavy here


RULES = ("২.৩ আবেদন ফি সরকারি কোষাগারে জমা করা হবে। ৩। আবেদনকারীর যোগ্যতা ৩.১ আবেদনকারীকে সংশ্লিষ্ট ইউনিয়নের বাসিন্দা হতে হবে; "
         "৩.২ কমপক্ষে ৫০ মে.টন ধারণক্ষমতার গুদাম থাকতে হবে; ৩.৪ কমপক্ষে ১০.০০ (দশ) লক্ষ টাকার সনদ থাকতে হবে; ৩.৫ টিআইএন থাকতে হবে। "
         "৪। আবেদন বাছাই ৪.১ কমিটি আবেদন বাছাই করবে।")


def test_heading_with_its_first_rule_brings_the_whole_list():
    text = ca.nfc(RULES)
    list_ = text[text.index("৩। "):text.index(" ৪। ")]
    assert ca.whole_rule(text, list_[:60]) == list_  # 3.3 was lost when the page was read; 10.00 is an amount
    one = text[text.index("৩.২"):text.index(" ৩.৪")]
    assert ca.whole_rule(text, one) == one  # an answer inside the list stays one rule
    letters = "ভাতা পাওয়ার শর্ত: (ক) স্থায়ী বাসিন্দা হতে হবে; (খ) বয়স ৬৫ বছর হতে হবে; (গ) আয় কম হতে হবে। ৫। অন্যান্য বিষয়"
    assert ca.whole_rule(letters, letters[:45]) == letters[:letters.index(" ৫।")]
    law = "আইনের ধারা (১) অনুযায়ী আবেদন করা যাবে। উপধারা (২) বাতিল হবে।"
    assert ca.whole_rule(law, law[:39]) == law[:39]  # another law is named, no list starts
    long = "শব্দ " * 60 + "শেষ। পরের বাক্য।"
    assert ca.whole_rule(long, long[:220].strip()).endswith("শেষ।")  # cut off in the address: the sentence gets its end


def test_every_rule_of_the_list_is_marked_and_shown(tmp_path, monkeypatch):
    text = ca.nfc(RULES)
    rules = [r.strip() for r in re.split(r"(?=[২৩৪]\.[১-৯] |[৩৪]। )", text) if r.strip()]
    boxes = [(50 + 40 * i, 20 * n, 85 + 40 * i, 20 * n + 12, w) for n, r in enumerate(rules) for i, w in enumerate(r.split())]
    a, _ = svc(tmp_path)
    monkeypatch.setattr(Store, "get", lambda self, cid: {"clause_id": cid, "text": text, "doc_id": "D", "page": 1, "bbox": None})
    line = a.rule(CID, text[text.index("৩। "):][:60])
    assert [r[1] for r in ca.match_line(line, boxes)] == [20 * n for n, r in enumerate(rules) if r.startswith("৩")]
    app = app_with(tmp_path)
    q = text[text.index("৩। "):][:60]
    assert app.get(f"/ui/clause/{CID}", params={"q": q}).json()["text"] == q.strip()  # the results page shows its short line
    assert app.get(f"/ui/clause/{CID}", params={"q": q, "whole": "true"}).json()["text"] == line
