"""Adapter for the original UI/app.py pipeline, without replacing its algorithms."""
import asyncio
import threading
import os
import re
from .cancelled import mark
from .history import attach
from .rerank import old_font, on_gpu, predict, score
from .schemas import Evidence, RagResult
from .titles import shown_title

_EN_SHORT = set("a an and are as at be by do for from if in is it no not of on or per the to up we who".split())


def looks_garbled(e):
    """True for chunks the OCR pipeline flagged (needs_review / quality_score < 0.5) or whose text is
    full of OCR debris: short Latin fragments ("wis sy sn") and mixed-script tokens."""
    m = e.metadata or {}
    if str(m.get('needs_review')).lower() == 'true':
        return True
    try:
        if float(m.get('quality_score', 1)) < 0.5:
            return True
    except (TypeError, ValueError):
        pass
    tokens = re.findall(r"[A-Za-z\u0980-\u09ff]+", e.text or "")
    if len(tokens) < 8:
        return False
    # junk: short lowercase Latin bits (acronyms like DIS, G2P are fine) or mixed-script tokens
    junk = sum(1 for t in tokens if (t.isascii() and t.islower() and len(t) <= 4 and t not in _EN_SHORT)
               or (re.search(r"[A-Za-z]", t) and re.search(r"[\u0980-\u09ff]", t)))
    english_doc = sum(t.isascii() for t in tokens) > 0.7 * len(tokens)
    return not english_doc and junk / len(tokens) > 0.12


def sentences(text):
    """The lines of a clause, cut as in app.js."""
    return [x.strip() for x in re.split(r"(?<=[।?!.;])\s+|\n+", text or "") if len(x.strip()) > 12]


class OriginalBackend:
    def __init__(self, settings, retriever=None, translator=None):
        os.environ.setdefault("UNMOCHON_HOME", str(settings.root))
        from UI import app as original
        original.initialize(retriever, translator)
        # Explanations are made only when a clause is opened (clause_assist.py, Ollama by default). The result
        # page never showed the ones the old UI made for every result with Gemini during the search.
        original.build_plain_explanation = lambda *_: None
        self.original = original
        self.lock = threading.Lock()

    def _viewer(self, clause_id, doc_id, ministry, page, text=""):
        return self.original._viewer_url(clause_id, doc_id, ministry, page, text)

    def _closest(self, question, doc_id):
        """The clause of one document that answers the question, or None if the reranker is not sure (dev-chosen threshold)."""
        reranker, retriever = self.original.reranker, self.original.retriever
        if not reranker:
            return None
        got = retriever.collection.query(query_embeddings=retriever.model.encode([question]).tolist(), n_results=10,
                                         where={'doc_id': doc_id}, include=['documents', 'metadatas'])
        clauses = [{'id': i, 'text': t or '', 'doc_id': doc_id, 'ministry': m.get('ministry'), 'page': m.get('page_number')}
                   for i, t, m in zip(got['ids'][0], got['documents'][0], got['metadatas'][0]) if not old_font(t)]
        scores = score(reranker.cross, question, clauses, reranker.cfg.get('title', False), reranker.cfg.get('numbers', False))
        best = max(zip(scores, clauses), key=lambda pair: pair[0], default=None)
        return best[1] if best and best[0] >= reranker.cfg.get('threshold', float('inf')) else None

    def _answer_lines(self, question, evidence):
        """The line of each result that answers the question, chosen by the reranker; the page and the PDF mark it. It is right more
        often than the line with the most words of the question (benchmarks/dataset300/answer_line.py). Without a graphics card
        this would take seconds, so the browser counts words there."""
        lines = [(i, line) for i, e in enumerate(evidence) for line in sentences(e.text)]
        if not (lines and self.original.reranker and on_gpu()):
            return evidence
        best = {}
        for (i, line), s in zip(lines, predict(self.original.reranker.cross, [(question, line) for _, line in lines])):
            if i not in best or s > best[i][0]:
                best[i] = s, line
        return [e.model_copy(update={'answer_line': best[i][1]}) if i in best else e for i, e in enumerate(evidence)]

    def _search(self, question, top_k):
        # Original model objects and Gemini SDK key selection have mutable state.
        with self.lock:
            data = self.original.search_question(question, return_k=top_k)
            evidence = []
            for row in data['results']:
                if row.get('confidence_tier') == 'out_of_scope' or not row.get('clause_text'):
                    continue
                metadata = row.get('metadata', {})
                docmeta = row.get('document_metadata', {})
                evidence.append(Evidence(
                    id=row['clause_id'], text=row['clause_text'], source_kind='corpus_clause',
                    title=shown_title(row['doc_id'], row['display_name']), source_url=row.get('source_url') or metadata.get('source_url') or None,
                    document_id=row['doc_id'], page=row['page'], ministry=row['ministry'],
                    published_at=metadata.get('circular_date') or docmeta.get('date_display'),
                    viewer_url=row.get('viewer_url'), confidence_tier=row['confidence_tier'],
                    extracted=row['extracted'], explanation=row.get('explanation'), bbox=row.get('bbox'),
                    metadata=metadata, document_metadata=docmeta))
            # drop OCR garbage below the top result (pipeline quality flags + junk-token ratio)
            evidence = evidence[:1] + [e for e in evidence[1:] if not looks_garbled(e)]
            evidence = self._answer_lines(question, evidence)
            closest = lambda doc_id: self._closest(data.get('translated') or question, doc_id)
            evidence = mark(evidence, self._viewer, closest)
            evidence = attach(evidence, f"{question} {data.get('translated') or ''}", self._viewer, closest)
            for conflict in data.get('conflicts', []):
                for value in conflict['values']:
                    value['display_name'] = shown_title(value['doc_id'], value['display_name'])
            sufficient = bool(evidence and any(e.confidence_tier in {'high', 'medium'} for e in evidence))
            return RagResult(backend='original_hybrid_two_stage', evidence=evidence, sufficient=sufficient,
                reason=data.get('note', ''), translated=data.get('translated'), intents=data['intents'],
                ministry=data.get('ministry'), conflicts=data.get('conflicts', []),
                original_results=data['results'])

    async def search(self, question, top_k):
        return await asyncio.to_thread(self._search, question, top_k)
