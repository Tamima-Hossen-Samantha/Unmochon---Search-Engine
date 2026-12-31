"""The large models of Unmochon on a computer with a graphics card, for a laptop that cannot hold them.

The app on the laptop keeps the index, every search rule, the PDFs and the websites. It sends texts to this server and
gets back what the models say: vectors (BGE-M3), scores (reranker), sentences (NLLB translation), explanations
(passed on to Ollama), the words on a scanned page (Tesseract) and the words of a spoken question (Whisper). Models, settings and library versions are those of the app, so the results are the same.

Started by colab/model_server.ipynb, which contains a copy of this file (tests/test_remote.py compares them).
The address contains a secret key; a request without it gets 404.
"""
import base64
import gzip
import hmac
import json
import os
import secrets
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EMBEDDER, RERANKER, TRANSLATOR = "BAAI/bge-m3", "BAAI/bge-reranker-v2-m3", "facebook/nllb-200-distilled-600M"
# Bangla speech, and English speech; the second also tells which of the two it is. The first has no settings of its own.
SPEECH, SPEECH_SETTINGS, SPEECH_ENGLISH = "bengaliAI/tugstugi_bengaliai-asr_whisper-medium", "openai/whisper-medium", "openai/whisper-large-v3-turbo"
SURELY_ENGLISH = 0.9  # share of English among all languages: real English has nearly 1, a Bangla dialect can look a little like it
OLLAMA = "http://127.0.0.1:11434"
MAX_BYTES = 8_000_000
JOBS = ("embed", "rerank", "translate", "speech")
# A question, and texts with their score and similarity from the app's own models in full precision (measured on a
# computer without graphics card). A server whose models say something else does not start.
CHECK = ("বয়স্ক ভাতা পেতে আবেদনকারীর বয়স কত হতে হবে?", (
    ("আবেদনকারীর বয়স পুরুষের ক্ষেত্রে সর্বনিম্ন ৬৫ বছর এবং মহিলার ক্ষেত্রে সর্বনিম্ন ৬২ বছর হতে হবে।", 0.7962, 0.6850),
    ("বয়স্ক ভাতা", 0.1809, 0.7022)))


class Models:
    """Loaded as in the app (scripts/retrieval/search.py, rerank.py, translator.py)."""

    def __init__(self):
        import torch
        from sentence_transformers import CrossEncoder, SentenceTransformer
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        gpu = torch.cuda.is_available()
        self.device = torch.cuda.get_device_name(0) if gpu else "a computer without graphics card (slow)"
        self.embedder = SentenceTransformer(EMBEDDER)
        self.reranker = CrossEncoder(RERANKER, max_length=512)
        if gpu:
            self.reranker.model.half()
        self.tokenizer = AutoTokenizer.from_pretrained(TRANSLATOR)
        self.translator = AutoModelForSeq2SeqLM.from_pretrained(TRANSLATOR).to("cuda" if gpu else "cpu")
        self.lock = threading.Lock()  # one job at a time
        self.listener = None
        self.translate("Is it ready?", "eng_Latn", "ben_Beng", {}, {"max_length": 128})  # so that the first one is not slow
        self.difference = self.check()
        if self.difference > 0.01:
            raise SystemExit(f"STOP: the scores differ from the reference by {self.difference:.4f}")

    def check(self):
        question, texts = CHECK
        scores = self.rerank(RERANKER, [[question, text] for text, *_ in texts], 8)["scores"]
        first, *vectors = self.embed([question] + [text for text, *_ in texts])["vectors"]
        near = [sum(a * b for a, b in zip(first, v)) for v in vectors]
        return max(abs(got - wanted) for (_, *right), *found in zip(texts, scores, near) for got, wanted in zip(found, right))

    def embed(self, texts):
        return {"vectors": self.embedder.encode(texts).tolist()}

    def rerank(self, model, pairs, batch_size):
        if model != RERANKER:
            raise ValueError(f"config/reranker.json asks for {model}, this server has {RERANKER}")
        return {"scores": [float(s) for s in self.reranker.predict([tuple(p) for p in pairs], batch_size=batch_size)]}

    def translate(self, text, source, target, tokenize, generate):
        self.tokenizer.src_lang = source
        tokens = self.tokenizer(text, return_tensors="pt", **tokenize).to(self.translator.device)
        out = self.translator.generate(**tokens, forced_bos_token_id=self.tokenizer.convert_tokens_to_ids(target), **generate)
        return {"text": self.tokenizer.decode(out[0], skip_special_tokens=True)}

    def load_speech(self):
        """Loaded last. The two speech models wait in the memory of the computer and go to the graphics card when needed."""
        import torch
        from transformers import GenerationConfig, WhisperForConditionalGeneration, WhisperProcessor
        kind = torch.float16 if torch.cuda.is_available() else torch.float32
        listener = {}
        for language, name in (("bn", SPEECH), ("en", SPEECH_ENGLISH)):
            model = WhisperForConditionalGeneration.from_pretrained(name, torch_dtype=kind)
            listener[language] = WhisperProcessor.from_pretrained(name), model
        listener["bn"][1].generation_config = GenerationConfig.from_pretrained(SPEECH_SETTINGS)
        self.listener = listener

    def listening(self, language):
        """The speech model for this language, on the graphics card; the other one leaves it if there is no room for both."""
        import torch
        processor, model = self.listener[language]
        if torch.cuda.is_available() and model.device.type != "cuda":
            torch.cuda.empty_cache()
            if torch.cuda.mem_get_info()[0] < 2.7e9:
                self.listener["en" if language == "bn" else "bn"][1].to("cpu")
                torch.cuda.empty_cache()
            if torch.cuda.mem_get_info()[0] < 2.7e9:
                raise MemoryError("no room for the speech model on the graphics card")
            model.to("cuda")
        return processor, model

    def speech(self, audio):
        """The words of a spoken question and its language, Bangla or English: base64 of 16-bit samples, 16,000 per second,
        at most 30 seconds."""
        import numpy as np
        import torch
        if not self.listener:
            self.load_speech()
        sound = np.frombuffer(base64.b64decode(audio), dtype="<i2").astype("float32") / 32768

        def heard(processor, model):
            return processor.feature_extractor(sound, sampling_rate=16000, return_tensors="pt").input_features.to(model.device, model.dtype)

        processor, model = self.listening("en")
        start = torch.tensor([[model.config.decoder_start_token_id]], device=model.device)
        with torch.no_grad():
            next_word = model(heard(processor, model), decoder_input_ids=start).logits[0, -1]
        languages = model.generation_config.lang_to_id
        share = next_word.float()[list(languages.values())].softmax(-1)[list(languages).index("<|en|>")].item()
        language = "en" if share > SURELY_ENGLISH else "bn"
        processor, model = self.listening(language)
        out = model.generate(heard(processor, model), language=language, task="transcribe", max_new_tokens=200)
        return {"text": processor.batch_decode(out, skip_special_tokens=True)[0].strip(), "language": language}


def ocr(image):
    """The words of a page picture (base64) and their boxes in pixels, so that the PDF can mark the answer on a scan."""
    done = subprocess.run(["tesseract", "stdin", "stdout", "-l", "ben+eng", "tsv"], input=base64.b64decode(image), capture_output=True,
                          timeout=80, check=True)
    rows = [line.split("\t") for line in done.stdout.decode("utf-8").splitlines()[1:]]
    return {"words": [[int(r[6]), int(r[7]), int(r[6]) + int(r[8]), int(r[7]) + int(r[9]), r[11]] for r in rows if len(r) == 12 and r[11].strip()]}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    models, key = None, ""

    def log_message(self, *_):
        pass  # do_POST writes its own line, without the question

    def job(self):
        """What is asked for; None if the secret key is wrong."""
        key, _, what = self.path.strip("/").partition("/")
        return what if hmac.compare_digest(key.encode(), self.key.encode()) else None

    def reply(self, status, data):
        zipped = len(data) > 1000 and "gzip" in self.headers.get("Accept-Encoding", "")
        data = gzip.compress(data, 5) if zipped else data
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.job() == "health":
            return self.reply(200, json.dumps({"device": self.models.device}).encode())
        self.reply(404, b"{}")

    def body(self):
        """The tunnel may pass a request on in chunks instead of with its length."""
        if "chunked" not in self.headers.get("Transfer-Encoding", "").lower():
            return self.rfile.read(min(int(self.headers.get("Content-Length") or 0), MAX_BYTES))
        data = b""
        while (size := int(self.rfile.readline().split(b";")[0], 16)) and len(data) + size <= MAX_BYTES:
            data += self.rfile.read(size)
            self.rfile.readline()
        self.rfile.readline()
        return data

    def do_POST(self):
        what, body = self.job(), self.body()  # read before any answer, otherwise the connection can break before a 404 arrives
        if what not in (*JOBS, "ocr", "api/generate"):
            return self.reply(404, b"{}")
        start, status = time.time(), 200
        try:
            if self.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            if what in JOBS:
                with self.models.lock:
                    data = json.dumps(getattr(self.models, what)(**json.loads(body))).encode()
            elif what == "ocr":  # needs no graphics card, so a search does not wait for it
                data = json.dumps(ocr(**json.loads(body))).encode()
            else:
                request = urllib.request.Request(f"{OLLAMA}/{what}", body, {"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=240) as answer:
                    data = answer.read()
        except Exception as ex:  # noqa: BLE001  (the app shows that the models did not answer)
            status, data = 500, json.dumps({"error": f"{type(ex).__name__}: {str(ex)[:300]}"}).encode()
        print(time.strftime("%H:%M:%S"), what, "ok" if status == 200 else data.decode(), f"{time.time() - start:.2f} s", flush=True)
        self.reply(status, data)


if __name__ == "__main__":
    Handler.key = os.environ.get("MODEL_KEY") or secrets.token_urlsafe(16)
    Handler.models = Models()
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("MODEL_PORT") or 9000)), Handler)
    print(f"READY on {Handler.models.device}, largest difference from the reference scores {Handler.models.difference:.4f}, "
          f"port {server.server_port}, key {Handler.key}", flush=True)
    server.serve_forever()
