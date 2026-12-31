"""The large models on another computer: MODEL_SERVER=https://.../key (colab/model_server.ipynb, start_laptop.bat).

Only the model calls go there: texts out, vectors, scores and sentences back. The index, every search rule, the PDFs and
the websites stay on this computer, so a question gets the same result as with the models here. MODEL_SERVER may hold a
second address with the same models; it is used when the first stops answering. Nothing weaker ever takes over: without
a server the search stops with ServerDown and the page says why.
"""
from __future__ import annotations

import base64
import gzip
import importlib.util
import json
import os
import re
import socket
import struct
import time
import zlib
from functools import lru_cache

import httpx

NOT_THERE = {403, 404, 409, 421, 502, 503, 504, 520, 521, 522, 523, 524, 530}  # an old address, or the tunnel without the server
OLLAMA_MODEL = "qwen2.5:7b-instruct"  # the one in colab/model_server.ipynb
hears = False  # the server has the speech model; without it the browser writes down what is said
_turn = 0  # which of the addresses is in use
_ips: dict[str, str] = {}  # tunnels whose name this computer cannot look up, and the IP that works
# Every Cloudflare entry point passes a request on to the tunnel with that name. These names are looked up, the numbers are the usual ones.
ENTRIES = ("trycloudflare.com", "www.cloudflare.com", "104.16.230.132", "104.16.231.132")


class ServerDown(RuntimeError):
    pass


class NotThere(ServerDown):
    """Another try, or the other address, can help."""


def servers() -> list[str]:
    """The addresses, or [] when the models run on this computer. Other text around an address does not matter."""
    given = os.getenv("MODEL_SERVER", "").strip()
    found = [a.rstrip("/") for a in re.findall(r"https?://[^\s\"'<>,]+", given)]
    if given and not found:
        raise SystemExit("STOP: this is not the line from Colab. Copy the whole line that has https:// in it.")
    return found


@lru_cache(maxsize=None)
def _note(text: str):
    """Printed once, not at every try."""
    print("  " + text, flush=True)


def public_ip(name: str) -> str | None:
    """The IP of a tunnel, asked from the public name servers of Cloudflare and Google. The one of the internet provider may
    not know a name that is a minute old, or may refuse it."""
    for server in ("https://1.1.1.1/dns-query", "https://8.8.8.8/resolve"):
        try:
            answer = httpx.get(server, params={"name": name, "type": "A"}, headers={"Accept": "application/dns-json"}, timeout=5).json()
            for record in answer.get("Answer", []):
                if record.get("type") == 1:
                    return record["data"]
            _note(f"{server}: does not know the name (status {answer.get('Status')})")
        except (httpx.HTTPError, ValueError) as ex:
            _note(f"{server}: {type(ex).__name__} {ex}")
    return None


def other_ips(name: str):
    """Where else the tunnel can be reached when this computer cannot look up its name."""
    if ip := public_ip(name):
        yield ip
    for entry in ENTRIES if name.endswith(".trycloudflare.com") else ():
        try:
            yield socket.gethostbyname(entry)
        except OSError as ex:
            _note(f"{entry}: {ex}")


class Route(httpx.HTTPTransport):
    """Connects to this IP. The certificate is still checked for the name, so no other computer can answer."""

    def __init__(self, ip, **options):
        super().__init__(**options)
        self.ip = ip

    def handle_request(self, request):
        request.extensions = {**request.extensions, "sni_hostname": request.url.host}
        request.url = request.url.copy_with(host=self.ip)
        return super().handle_request(request)


@lru_cache(maxsize=8)
def _client(ip: str | None = None) -> httpx.Client:
    limits = httpx.Limits(keepalive_expiry=90)
    return httpx.Client(transport=Route(ip, limits=limits) if ip else None, limits=limits,
                        timeout=httpx.Timeout(90, connect=5 if ip else 10), headers={"User-Agent": "model-client"})


def _request(address: str, what: str, body: dict | None, ip: str | None) -> httpx.Response:
    if body is None:
        return _client(ip).get(f"{address}/{what}")
    return _client(ip).post(f"{address}/{what}", content=gzip.compress(json.dumps(body, ensure_ascii=False).encode("utf-8"), 5),
                            headers={"Content-Type": "application/json", "Content-Encoding": "gzip"})


def _send(address: str, what: str, body: dict | None = None) -> dict:
    name = httpx.URL(address).host
    try:
        r = _request(address, what, body, _ips.get(name))
    except httpx.ReadTimeout:
        raise ServerDown("The model server did not answer in time.") from None
    except httpx.TransportError as ex:
        r, known = None, _ips.pop(name, None)
        if not known and re.search("[a-z]", name) and isinstance(ex, (httpx.ConnectError, httpx.ConnectTimeout)):
            for ip in other_ips(name):
                try:
                    r = _request(address, what, body, ip)
                except httpx.TransportError as problem:
                    _note(f"{ip}: {type(problem).__name__} {problem}")
                    continue
                if r.status_code in (200, 500):  # the model server itself
                    _ips[name] = ip
                    break
                _note(f"{ip}: HTTP {r.status_code}")
        if r is None:
            raise NotThere(f"{type(ex).__name__} {ex}".strip()) from None
    if r.status_code in NOT_THERE:
        raise NotThere(f"HTTP {r.status_code}")
    if r.status_code != 200:
        raise ServerDown(f"The model server failed: {r.text[:300]}")
    try:
        return r.json()
    except ValueError:
        raise NotThere("another page answered") from None


def ask(what: str, **body) -> dict:
    global _turn
    for wait in (0, 1, 3):  # a short break in the internet
        time.sleep(wait)
        addresses = servers()
        try:
            return _send(addresses[_turn % len(addresses)], what, body)
        except ServerDown as ex:
            _turn += 1
            last = ex
            if not isinstance(ex, NotThere):
                break
    print("Model server:", last, flush=True)
    raise ServerDown(f"The model server cannot be used ({last}) Is the Colab cell still running?")


def _white_page() -> bytes:
    """A small empty picture (PNG)."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 300, 200, 8, 0, 0, 0, 0)) \
        + part(b"IDAT", zlib.compress((b"\0" + b"\xff" * 300) * 200)) + part(b"IEND", b"")


def _try_jobs(address: str):
    """Search needs none of these three, so a problem is only told, together with what to do."""
    os.environ.update(EXPLANATION_PROVIDER="ollama", OLLAMA_MODEL=OLLAMA_MODEL)  # .env may name one that is not in the notebook
    global hears
    ask_model = {"model": OLLAMA_MODEL, "prompt": "Say yes.", "stream": False, "keep_alive": "60m", "options": {"num_predict": 5}}
    old = "Colab runs the OLD notebook. Stop it there, upload colab\\model_server.ipynb again and run all."
    for name, what, body, no_job in (("explanation", "api/generate", ask_model, "the language model is not there"),
                                     ("highlight on scanned pages", "ocr", {"image": base64.b64encode(_white_page()).decode()}, old),
                                     ("questions by voice on Colab", "speech", {"audio": base64.b64encode(bytes(32000)).decode()}, old)):
        start = time.time()
        try:
            _send(address, what, body)
            hears = hears or what == "speech"
            print(f"  OK: {name} ({time.time() - start:.1f} s)", flush=True)
        except ServerDown as ex:
            print(f"  PROBLEM: {name} will not work: {no_job if str(ex) == 'HTTP 404' else ex}", flush=True)
    if not importlib.util.find_spec("fitz"):
        print('  PROBLEM: no highlight in PDFs. Close the app and run: python -m pip install "PyMuPDF>=1.24,<2"', flush=True)


def check():
    """At the start of the app: which address answers? It takes up to two minutes until the internet knows a new one."""
    global _turn
    begin = time.time()
    for wait in (0, 3, 7, 10, 15, 20, 25, 30):
        if time.time() - begin > 150:  # blocked addresses, each try takes long
            break
        time.sleep(wait)
        there = []
        for i, address in enumerate(servers()):
            start, shown = time.time(), address.rsplit("/", 1)[0]
            try:
                device = _send(address, "health")["device"]
                print(f"AI models: on {device}, {shown} answered in {time.time() - start:.1f} s", flush=True)
                there.append(i)
            except ServerDown as ex:
                print(f"AI models: no answer from {shown} ({ex})", flush=True)
        if there:
            _turn = there[0]
            _try_jobs(servers()[_turn])
            return
        print("  A new address can need two minutes. Trying again, please wait ...", flush=True)
    raise SystemExit("STOP: no connection to the AI models. Is the Colab cell still running? Copy its newest line.\n"
                     "If it runs: this address is dead. Run cell 2 in Colab again (a few minutes) and paste the new line.\n"
                     "If that does not help either: write BACKUP = True at the top of cell 2 first.")


class Embedder:
    """Stands for SentenceTransformer. One search asks for the same vector twice; the second time it is remembered."""

    def __init__(self):
        self._vector = lru_cache(maxsize=256)(lambda text: ask("embed", texts=[text])["vectors"][0])

    def encode(self, texts):
        import numpy as np
        return np.array([self._vector(t) for t in texts])


class Cross:
    """Stands for CrossEncoder."""

    def __init__(self, model: str):
        self.model = model  # from config/reranker.json; the server refuses to score with another one

    def predict(self, pairs, batch_size=32):
        return ask("rerank", model=self.model, pairs=[list(p) for p in pairs], batch_size=batch_size)["scores"]


def translate(text: str, source: str, target: str, tokenize: dict, generate: dict) -> str:
    return ask("translate", text=text, source=source, target=target, tokenize=tokenize, generate=generate)["text"]


def page_words(png: bytes) -> list:
    """The words on the picture of a page: [x0, y0, x1, y1, word] in pixels."""
    return ask("ocr", image=base64.b64encode(png).decode())["words"]


def write_down(audio: str) -> dict:
    """The words of a spoken question (base64 of 16-bit samples, 16,000 per second) and its language. The notebook of an
    earlier version only knows Bangla."""
    return {"language": "bn", **ask("speech", audio=audio)}
