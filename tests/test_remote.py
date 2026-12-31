"""The large models on another computer (remote.py, colab/model_server.py): same results, clear message when it is away."""
import base64
import http.client
import importlib.util
import json
import os
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from unmochon_live import remote, rerank
from unmochon_live import clause_assist as ca

ROOT = Path(__file__).resolve().parents[1]
MODEL = "BAAI/bge-reranker-v2-m3"


def server_module():
    spec = importlib.util.spec_from_file_location("model_server", ROOT / "colab" / "model_server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeModels:
    device = "test card"

    def __init__(self):
        self.lock, self.jobs = threading.Lock(), []

    def embed(self, texts):
        self.jobs.append("embed")
        return {"vectors": [[len(t) / 7, 0.1] for t in texts]}

    def rerank(self, model, pairs, batch_size):
        if model != MODEL:
            raise ValueError(f"asks for {model}")
        return {"scores": [len(text) / 1000 for _, text in pairs]}

    def translate(self, text, source, target, tokenize, generate):
        return {"text": f"{source}>{target}: {text}"}

    def speech(self, audio):
        return {"text": f"{len(base64.b64decode(audio)) / 32000:.0f} s"}


@pytest.fixture
def start(monkeypatch):
    running = []

    def run(key="right-key"):
        module = server_module()
        handler = type("Handler", (module.Handler,), {"models": FakeModels(), "key": key})
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        running.append(server)
        return f"http://127.0.0.1:{server.server_port}/{key}", handler
    monkeypatch.setattr(remote.time, "sleep", lambda _: None)
    monkeypatch.setattr(remote, "_turn", 0)
    monkeypatch.setattr(remote, "_ips", {})
    remote._client.cache_clear()
    yield run
    for server in running:
        server.shutdown()
        server.server_close()


def test_models_run_here_without_an_address(monkeypatch):
    monkeypatch.delenv("MODEL_SERVER", raising=False)
    assert remote.servers() == []


def test_address_is_found_in_the_pasted_line(monkeypatch):
    monkeypatch.setenv("MODEL_SERVER", "COPY THIS LINE:   https://a-b.trycloudflare.com/k_1-X  https://c.trycloudflare.com/k2/ ")
    assert remote.servers() == ["https://a-b.trycloudflare.com/k_1-X", "https://c.trycloudflare.com/k2"]
    monkeypatch.setenv("MODEL_SERVER", "READY on Tesla T4")
    with pytest.raises(SystemExit):
        remote.servers()


def test_same_numbers_as_from_the_models(start, monkeypatch):
    address, handler = start()
    monkeypatch.setenv("MODEL_SERVER", address)
    embedder = remote.Embedder()
    assert embedder.encode(["ভাতা"]).tolist() == [[4 / 7, 0.1]] == embedder.encode(["ভাতা"]).tolist()
    assert handler.models.jobs == ["embed"]  # the second time it is remembered
    texts = ["ক" * n for n in (5, 900, 40)]
    assert rerank.predict(rerank.load_cross(MODEL), [("প্রশ্ন", t) for t in texts]) == [0.005, 0.9, 0.04]
    assert rerank.Reranker.from_config().pool() == rerank.POOL  # the full search of the evaluation, not the one for a CPU
    assert ca.Translator().to_english("১০. সদস্য হতে হবে।") == "10. ben_Beng>eng_Latn: সদস্য হতে হবে।"
    remote.check()


def test_another_reranker_is_refused(start, monkeypatch):
    monkeypatch.setenv("MODEL_SERVER", start()[0])
    with pytest.raises(remote.ServerDown, match="other/model"):
        rerank.load_cross("other/model").predict([("q", "t")])


def test_wrong_key_gets_nothing(start, monkeypatch):
    monkeypatch.setenv("MODEL_SERVER", start()[0].replace("right-key", "wrong-key"))
    with pytest.raises(remote.ServerDown, match="404"):
        remote.Embedder().encode(["ভাতা"])
    with pytest.raises(SystemExit):
        remote.check()


def test_second_address_takes_over(start, monkeypatch):
    address, handler = start()
    monkeypatch.setenv("MODEL_SERVER", f"http://127.0.0.1:9/gone {address}")
    for text in ("এক", "দুই"):
        remote.Embedder().encode([text])
    assert handler.models.jobs == ["embed", "embed"] and remote._turn == 1  # asked directly from then on


def test_a_name_that_the_provider_does_not_know(start, monkeypatch):
    address, handler = start()
    asked = []
    monkeypatch.setattr(remote, "public_ip", lambda name: asked.append(name) or "127.0.0.1")
    monkeypatch.setenv("MODEL_SERVER", address.replace("127.0.0.1", "new-name.invalid"))
    remote.check()
    assert remote.Embedder().encode(["ভাতা"]).tolist() == [[4 / 7, 0.1]]
    assert asked == ["new-name.invalid"]  # known from then on


def test_public_name_servers(monkeypatch):
    import httpx
    def get(url, **_):
        if "1.1.1.1" in url:  # refused by the provider
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json={"Answer": [{"type": 5, "data": "other.name."}, {"type": 1, "data": "104.16.0.1"}]})
    monkeypatch.setattr(httpx, "get", get)
    assert remote.public_ip("new-name.trycloudflare.com") == "104.16.0.1"
    monkeypatch.setattr(httpx, "get", lambda url, **_: httpx.Response(200, json={"Status": 3}))
    assert remote.public_ip("gone.trycloudflare.com") is None


def test_no_name_server_knows_the_tunnel(start, monkeypatch):
    address, handler = start()
    monkeypatch.setattr(remote, "public_ip", lambda name: None)
    monkeypatch.setattr(remote, "ENTRIES", ("unknown.invalid", "127.0.0.9", "127.0.0.1"))  # the first two do not answer
    monkeypatch.setenv("MODEL_SERVER", address.replace("127.0.0.1", "new-name.trycloudflare.com"))
    monkeypatch.setattr(remote.socket, "getaddrinfo", unknown_names(remote.socket.getaddrinfo))
    remote.check()
    assert remote._ips == {"new-name.trycloudflare.com": "127.0.0.1"}


def unknown_names(real):
    def lookup(host, *args, **options):
        if host.endswith("trycloudflare.com"):
            raise remote.socket.gaierror(11001, "getaddrinfo failed")
        return real(host, *args, **options)
    return lookup


def test_the_address_that_answers_is_used_first(start, monkeypatch, capsys):
    address, _ = start()
    monkeypatch.setenv("MODEL_SERVER", f"http://127.0.0.1:9/gone {address}")
    remote.check()
    assert remote._turn == 1 and "no answer from http://127.0.0.1:9 (ConnectError" in capsys.readouterr().out


def test_request_in_chunks_is_read(start):
    """A tunnel may send a request on without its length."""
    address, _ = start()
    host = address.split("/")[2]
    connection = http.client.HTTPConnection(host)
    body = json.dumps({"texts": ["ভাতা"]}).encode()
    for _ in range(2):  # the connection stays usable
        connection.request("POST", "/right-key/embed", iter([body[:9], body[9:]]), encode_chunked=True)
        answer = connection.getresponse()
        assert answer.status == 200 and json.loads(answer.read())["vectors"]


def test_search_stops_with_a_clear_message():
    from fastapi.testclient import TestClient
    from unmochon_live.api import create_app
    from unmochon_live.config import Settings
    settings = Settings(root=ROOT, corpus_dir=ROOT / "data/corpus", source_registry=ROOT / "config/sources.json", enable_web_search=False)

    class Away:
        async def ask(self, query):
            raise remote.ServerDown("The model server cannot be used")
    with TestClient(create_app(settings, orchestrator=Away())) as client:
        answer = client.post("/v1/query", json={"question": "বয়স্ক ভাতা কত?"})
    assert answer.status_code == 502 and "model server" in answer.json()["detail"]


def test_laptop_loads_no_model_library():
    code = ("import sys; from unmochon_live import clause_assist, rerank, remote; from scripts.retrieval.translator import Translator; "
            "import scripts.retrieval.search; rerank.Reranker.from_config().pool(); Translator(); clause_assist.Translator(); "
            "sys.exit(any(m in sys.modules for m in ('torch', 'transformers', 'sentence_transformers')))")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                          env={**os.environ, "MODEL_SERVER": "https://x.example/k", "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}"})
    assert done.returncode == 0, done.stderr


def test_notebook_has_this_server():
    cells = json.loads((ROOT / "colab" / "model_server.ipynb").read_text(encoding="utf-8"))["cells"]
    text = "".join(cells[1]["source"])
    assert text.split("\n", 1)[1].strip() == (ROOT / "colab" / "model_server.py").read_text(encoding="utf-8").strip()


def test_versions_in_the_notebook_are_those_of_the_app():
    cell = "".join(json.loads((ROOT / "colab" / "model_server.ipynb").read_text(encoding="utf-8"))["cells"][2]["source"])
    pinned = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for package in ("torch==", "transformers==", "sentence-transformers=="):
        version = pinned.split(f'"{package}')[1].split('"')[0]
        assert f"{package}{version}" in cell


def test_words_of_a_page_come_back_with_their_boxes(start, monkeypatch):
    address, handler = start()
    monkeypatch.setenv("MODEL_SERVER", address)
    table = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n" \
            "4\t1\t1\t1\t1\t0\t10\t20\t90\t12\t-1\t\n5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95\tবয়স\n"
    globals_of_server = handler.__mro__[1].do_POST.__globals__
    monkeypatch.setitem(globals_of_server, "subprocess", type("S", (), {"run": staticmethod(
        lambda command, input, **_: type("R", (), {"stdout": table.encode()}) if input == b"png" else None)}))
    assert remote.page_words(b"png") == [[10, 20, 40, 32, "বয়স"]]


def test_start_says_what_will_not_work(start, monkeypatch, capsys):
    address, handler = start()
    server = handler.__mro__[1].do_POST.__globals__
    monkeypatch.setenv("MODEL_SERVER", address)
    monkeypatch.setenv("OLLAMA_MODEL", "small-model")  # from an old .env
    monkeypatch.setenv("EXPLANATION_PROVIDER", "gemini")
    monkeypatch.setitem(server, "OLLAMA", "http://127.0.0.1:9")
    monkeypatch.setitem(server, "ocr", lambda image: {"words": []})
    monkeypatch.setattr(remote, "hears", False)
    remote.check()
    said = capsys.readouterr().out
    assert "OK: questions by voice" in said and remote.hears and remote.write_down(base64.b64encode(bytes(64000)).decode()) == {"text": "2 s", "language": "bn"}
    assert "PROBLEM: explanation" in said and "OK: highlight on scanned pages" in said
    assert ca.get_provider().name == "ollama" and ca.get_provider().model == remote.OLLAMA_MODEL

    real = remote._send  # the notebook of an earlier version does not know the job
    monkeypatch.setattr(remote, "_send", lambda a, what, body=None: real(a, "unknown" if what == "ocr" else what, body))
    remote.check()
    assert "OLD notebook" in capsys.readouterr().out
    notebook = (ROOT / "colab" / "model_server.ipynb").read_text(encoding="utf-8")
    assert f"'pull', '{remote.OLLAMA_MODEL}'" in notebook


def test_banglish_is_rewritten_by_the_model_on_colab(monkeypatch):
    from unmochon_live import text
    monkeypatch.setenv("MODEL_SERVER", "https://x.example/k")
    monkeypatch.setattr(text, "is_banglish", lambda _: True)
    monkeypatch.setattr(remote, "ask", lambda what, **body: {"response": "বয়স্ক ভাতা কত টাকা"} if what == "api/generate" else None)
    assert text.banglish_to_bangla("boyosko bhata koto taka") == "বয়স্ক ভাতা কত টাকা"
