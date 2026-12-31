"""Second-stage reranking used by BOTH the app (UI/app.py) and the evaluation, so what is
measured is what is served.

  candidates  hybrid top 30, optionally united with dense top 30 ("union")
  reranker    a cross-encoder reads (question, clause) pairs; optionally the clause is prefixed
              with its document title ("title") and Bangla digits are written as 0-9 ("numbers")
  confident   best score >= threshold; below it the app still shows the clauses, with a
              "could not verify" warning and an offer to search official websites

Settings (which options, threshold) are chosen on the DEV questions by eval_known_item.py and
stored in config/reranker.json; the app reads that file.
"""
from __future__ import annotations

import json
import os
import re
import time
from functools import lru_cache
from pathlib import Path

from . import remote

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "reranker.json"
POOL = 30
# Without a GPU the app reads the top 10 + 10 instead of 30 + 30 (about a third of the work). From the saved
# v5 results: dev Hit@1 61/112 instead of 65/112, held-out 35/53 in both. RERANK_POOL overrides it.
CPU_POOL = 10
_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def numbers(text: str) -> str:
    return (text or "").translate(_BN_DIGITS)


@lru_cache(maxsize=1)
def _doc_meta():
    p = ROOT / "data" / "doc_metadata.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def doc_title(doc_id: str) -> str:
    """Human title of a document: doc_metadata display_name, else the file name made readable."""
    d = doc_id or ""
    m = _doc_meta().get(d) or _doc_meta().get(d.removesuffix(".pdf")) or {}
    if m.get("display_name"):
        return m["display_name"]
    d = re.sub(r"\.pdf$", "", d, flags=re.I)
    d = re.sub(r"_v\d+$", "", d)
    d = re.sub(r"_\d{2}_(Policy|Gazette|Circular|Webpage|Law)$", "", d)
    return re.sub(r"[_\s]+", " ", d).strip()


def candidates(retriever, query: str, pool: str = "rrf", k: int = POOL):
    """Hybrid top k, or hybrid top k united with dense top k (dense-only ones appended)."""
    from .retrieval.query_expansion import expand
    cands = retriever.search(query, top_k=k)
    if pool != "union":
        return cands
    have = {c["id"] for c in cands}
    extra = [i for i in retriever._dense(expand(query), k) if i not in have]
    if extra:
        g = retriever.collection.get(ids=extra, include=["documents", "metadatas"])
        by = {i: (t, m or {}) for i, t, m in zip(g["ids"], g["documents"], g["metadatas"])}
        cands = cands + [{"id": i, "text": by[i][0], "doc_id": by[i][1].get("doc_id", ""),
                          "ministry": by[i][1].get("ministry", ""), "page": by[i][1].get("page_number", 0),
                          "bbox": by[i][1].get("bbox", ""), "rrf_score": 0.0, "dense_only": True}
                         for i in extra if i in by]
    return cands


def old_font(text: str) -> bool:
    """Text typed for an old Bangla font (Bijoy): unreadable as stored ("Kv‡Ri bvg"), so never an answer."""
    return len(re.findall("[\u00a1-\u00ff†‡ƒˆ‰Š‹Œ™š›œŸ]", text or "")) > 0.03 * len(text or "")


def pair_text(c, title: bool, nums: bool) -> str:
    t = (c.get("text") or "")[:2000]
    if title:
        t = f"{doc_title(c.get('doc_id', ''))}: {t}"
    return numbers(t) if nums else t


def score(cross, query: str, cands, title=False, nums=False):
    if not cands:
        return []
    q = numbers(query) if nums else query
    return predict(cross, [(q, pair_text(c, title, nums)) for c in cands])


def predict(cross, pairs):
    """Scores in the order of pairs; similar lengths are read together, so little time goes to padding."""
    order = sorted(range(len(pairs)), key=lambda i: -len(pairs[i][1]))
    out = [0.0] * len(pairs)
    for i, s in zip(order, cross.predict([pairs[i] for i in order], batch_size=8)):
        out[i] = float(s)
    return out


def load_cross(model: str):
    if remote.servers():
        return remote.Cross(model)
    from sentence_transformers import CrossEncoder
    cross = CrossEncoder(model, max_length=512)
    try:
        if on_gpu():
            cross.model.half()  # same ranking in practice, ~2x faster
        elif os.getenv("RERANK_INT8", "").lower() == "true":
            compress(cross)
    except Exception as e:  # noqa: BLE001
        print(f"[reranker] running uncompressed ({e})")
    return cross


def on_gpu() -> bool:
    if remote.servers():  # the graphics card of the model server, so the search reads as many clauses as in the evaluation
        return True
    import torch
    return torch.cuda.is_available()


def compress(cross):
    """8-bit weights for CPU: faster, but scores move slightly; check with `speed-test` before using it."""
    import torch
    cross.model = torch.quantization.quantize_dynamic(cross.model, {torch.nn.Linear}, dtype=torch.qint8)


def speed_test(n: int):
    """Time per question on this computer, normal against 8-bit, on dev questions (never held-out)."""
    import torch
    from .retrieval.hybrid import HybridRetriever
    try:
        import psutil
        free = lambda: f"{psutil.virtual_memory().available / 1e9:.1f} GB free of {psutil.virtual_memory().total / 1e9:.1f}"
    except ImportError:
        free = lambda: "unknown (pip install psutil)"
    print(f"CPU threads used {torch.get_num_threads()} of {os.cpu_count()} | memory: {free()}", flush=True)
    os.environ.pop("RERANK_INT8", None)
    rr, retriever = Reranker.from_config(), HybridRetriever()
    print(f"models loaded | memory: {free()}", flush=True)
    qs = []
    for m in ("SW", "AG", "DM"):
        lines = (ROOT / "data" / "dataset300" / f"questions_draft_{m}.jsonl").read_text(encoding="utf-8").splitlines()
        qs.append([q["question"] for q in map(json.loads, filter(str.strip, lines))
                   if q["case_type"] == "answerable" and q["split"] == "dev"])
    qs = [q for group in zip(*qs) for q in group][:n]
    retriever.search(qs[0], top_k=5)  # warm up
    cands, normal = [], []
    for i, q in enumerate(qs, 1):
        t = time.time(); cands.append(candidates(retriever, q, rr.cfg.get("pool", "rrf"), rr.pool())); t1 = time.time()
        normal.append(score(rr.cross, q, cands[-1], rr.cfg.get("title", False), rr.cfg.get("numbers", False)))
        print(f"  normal {i}/{n}: find {t1 - t:.1f}s, rerank {len(cands[-1])} clauses {time.time() - t1:.1f}s", flush=True)
    if on_gpu():
        print("graphics card in use: the 8-bit mode is only for computers without one")
        return
    compress(rr.cross)
    same = conf = 0
    diff, th = 0.0, rr.cfg.get("threshold", 0)
    for i, (q, c, a) in enumerate(zip(qs, cands, normal), 1):
        t = time.time(); b = score(rr.cross, q, c, rr.cfg.get("title", False), rr.cfg.get("numbers", False))
        print(f"  8-bit  {i}/{n}: rerank {time.time() - t:.1f}s", flush=True)
        same += a.index(max(a)) == b.index(max(b))
        conf += (max(a) >= th) == (max(b) >= th)
        diff = max(diff, max(abs(x - y) for x, y in zip(a, b)))
    print(f"same first clause {same}/{n} | same confident / not verified decision {conf}/{n} | "
          f"largest score change {diff:.3f} | memory: {free()}")


class Reranker:
    """The deployed second stage, configured from config/reranker.json."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.cross = load_cross(cfg["model"])

    @classmethod
    def from_config(cls, path: Path = CONFIG):
        try:
            cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return cls(cfg) if cfg.get("enabled", True) and cfg.get("model") else None

    def pool(self) -> int:
        return int(os.getenv("RERANK_POOL") or (POOL if on_gpu() else CPU_POOL))

    def rank(self, retriever, query: str, k: int):
        """Top k clauses (best first) with 'rerank_score', and whether the best one is confident."""
        cands = candidates(retriever, query, self.cfg.get("pool", "rrf"), self.pool())
        cands = [c for c in cands if not old_font(c["text"])]
        s = score(self.cross, query, cands, self.cfg.get("title", False), self.cfg.get("numbers", False))
        for c, x in zip(cands, s):
            c["rerank_score"] = x
        cands.sort(key=lambda c: -c["rerank_score"])
        return cands[:k], bool(cands) and cands[0]["rerank_score"] >= self.cfg.get("threshold", float("-inf"))
