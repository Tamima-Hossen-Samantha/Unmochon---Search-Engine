"""Read-only endpoints for the PDF-viewer clause tooltip.

GET /ui/clause/{clause_id}                         clause text, page, bbox
GET /ui/clause/{clause_id}/explain?lang=bn|en      plain-language explanation (en = machine translated)
GET /ui/clause/{clause_id}/translation             English machine translation of the text
GET /ui/clause/{clause_id}/audio?part=clause|explanation&lang=bn|en   audio/wav
GET /ui/page/{clause_id}                           the official web page with the highlight and the panel

GET (not POST) because the PDF.js viewer is a static page without the UI's CSRF token. They
are safe: keyed by clause_id only (the server looks the text up itself, so arbitrary text
cannot be synthesised), side-effect free apart from caching, and still require the same
same-origin check and signed session cookie as /verified-pdf.
"""
from __future__ import annotations

import asyncio
import re
from typing import Callable

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from .web_page import CSP, live_link, page_copy, same_line

CLAUSE_ID = re.compile(r"^.{1,300}_C\d{1,6}$", re.S)
# Not "application/pdf": download managers grab that type. PDF.js reads the bytes regardless.
DOC_MIME = "application/x-unmochon-document"


def resolve_doc(token: str, root=None):
    """base64url(relative path) -> file inside the PDF folder, or None. No traversal outside it."""
    import base64
    from pathlib import Path
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,800}", token or ""):
        return None
    try:
        rel = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    if root is None:
        from original_paths import PDF_ROOT as root
    base = Path(root).resolve()
    path = (base / rel).resolve()
    if not rel.lower().endswith(".pdf") or base not in path.parents or not path.is_file():
        return None
    return path


def install_clause_assist(app, check_origin: Callable, has_session: Callable, assist=None, fetcher=None):
    state = {"assist": assist}

    def svc():
        if state["assist"] is None:
            from .clause_assist import ClauseAssist
            state["assist"] = ClauseAssist()
        return state["assist"]

    def guard(request: Request, clause_id: str):
        check_origin(request)
        if not has_session(request):
            raise HTTPException(401, "Browser session required; reload the results page")
        if not CLAUSE_ID.match(clause_id):
            raise HTTPException(404, "Unknown clause")

    headers = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}

    async def focus(clause_id: str, q: str, whole: bool = False):
        # optional answer line (validated as part of the clause inside ClauseAssist.clause); whole: with the rest of its rule
        if q and whole:
            return (await asyncio.to_thread(svc().rule, clause_id, q[:400]),)
        return (q[:400],) if q else ()

    @app.get("/ui/clause/{clause_id:path}/explain", include_in_schema=False)
    async def clause_explain(clause_id: str, request: Request, lang: str = "bn", q: str = "", whole: bool = False):
        guard(request, clause_id)
        if lang not in ("bn", "en"):
            raise HTTPException(422, "lang must be bn or en")
        res = await asyncio.to_thread(svc().explanation, clause_id, lang, *await focus(clause_id, q, whole))
        if res is None:
            raise HTTPException(404, "এই ধারাটি সূচিতে নেই / clause not in index")
        # a failed explanation (e.g. Ollama not started yet) must not be remembered by the browser
        kept = res["explanation"] and not res.get("error")
        return JSONResponse(res, headers=headers if kept else {**headers, "Cache-Control": "no-store"})

    @app.get("/ui/clause/{clause_id:path}/translation", include_in_schema=False)
    async def clause_translation(clause_id: str, request: Request, q: str = "", whole: bool = False):
        guard(request, clause_id)
        try:
            res = await asyncio.to_thread(svc().translation, clause_id, *await focus(clause_id, q, whole))
        except (ImportError, OSError, RuntimeError) as ex:  # the translation model is not on this computer
            raise HTTPException(503, f"Translation is not available ({type(ex).__name__})")
        if res is None:
            raise HTTPException(404, "Unknown clause")
        return JSONResponse(res, headers=headers)

    @app.get("/ui/clause/{clause_id:path}/audio", include_in_schema=False)
    async def clause_audio(clause_id: str, request: Request, part: str = "clause", lang: str = "bn", q: str = "",
                           whole: bool = False):
        guard(request, clause_id)
        if part not in ("clause", "explanation") or lang not in ("bn", "en"):
            raise HTTPException(422, "part must be clause|explanation, lang bn|en")
        try:
            data, status = await asyncio.to_thread(svc().audio, clause_id, part, lang, *await focus(clause_id, q, whole))
        except (ImportError, OSError, RuntimeError) as ex:
            # model missing / cannot load: tell the browser to use its own speech engine
            return JSONResponse({"fallback": "browser", "reason": type(ex).__name__}, status_code=503)
        if data is None:
            raise HTTPException(404, "Nothing to read for this clause")
        mime = "audio/wav" if data[:4] == b"RIFF" else "audio/mpeg"
        cache = {"Cache-Control": "no-store"} if status == "offline" else {}
        return Response(data, media_type=mime, headers={**headers, **cache, "X-TTS-Cache": status})

    @app.get("/ui/clause/{clause_id:path}/locate", include_in_schema=False)
    async def clause_locate(clause_id: str, request: Request, q: str = "", f: str = "", early: bool = False,
                            whole: bool = False):
        """Rectangles of the answer line q on the clause's page of the PDF the viewer shows (f). The results page asks
        early, so that the page is read and the highlight ready when the PDF is opened."""
        guard(request, clause_id)
        if f.startswith("/ui/doc/"):
            pdf = resolve_doc(f[len("/ui/doc/"):])
        elif f.startswith("/ui/clause/") and f.endswith("/source"):
            pdf = await asyncio.to_thread(svc().source_pdf_path, clause_id)
        else:
            pdf = None
        if pdf is None or not q:
            return JSONResponse({"rects": [], "method": "none"}, headers=headers)
        found = await asyncio.to_thread(svc().locate, clause_id, *await focus(clause_id, q, whole), pdf, early)
        return JSONResponse(found, headers=headers if found["rects"] else {**headers, "Cache-Control": "no-store"})

    @app.get("/ui/page/{clause_id:path}", include_in_schema=False)
    async def website_page(clause_id: str, request: Request, q: str = ""):
        """The official web page of a result with our highlight and panel on it; the live page if the text is not on it.
        The address comes from the index or the saved page, never from the request."""
        guard(request, clause_id)
        c = await asyncio.to_thread(svc().clause, clause_id)
        if c is None or not c.get("source_url"):
            raise HTTPException(404, "No official page for this clause")
        url, wanted = c["source_url"], (q or c["text"])[:400]
        if clause_id.startswith("WEB_"):
            page = fetcher.saved_as(clause_id[4:28])
            line = "" if page and page.html else None  # page.js marks the line given in the address
        else:
            page = fetcher.saved(url)
            line = same_line(wanted, page.passages) if page and page.html else None
            if line is None:
                try:
                    page = await fetcher.fetch(url)
                    line = same_line(wanted, page.passages)
                except (httpx.HTTPError, ValueError, OSError):  # not reachable, or not an official web page (e.g. a PDF)
                    pass
        if line is None:  # an older saved copy has no HTML: the reading page still has its text
            return RedirectResponse("/static/clause.html" if clause_id.startswith("WEB_") else live_link(url, wanted), 302)
        try:
            page = await fetcher.add_styles(url if not clause_id.startswith("WEB_") else page.url, page)
        except (httpx.HTTPError, ValueError, OSError):  # the page is still readable without its design
            pass
        body = await asyncio.to_thread(page_copy, page.html, page.url, page.checked_at, line)
        return HTMLResponse(body, headers={"Content-Security-Policy": CSP, "Cache-Control": "no-store",
                                           "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})

    @app.get("/ui/doc/{token}", include_in_schema=False)
    async def local_doc(token: str, request: Request):
        """A PDF from the local PDF folder, addressed without ".pdf" and served with a neutral media
        type, so download managers (IDM) do not intercept it before PDF.js can read it."""
        check_origin(request)
        if not has_session(request):
            raise HTTPException(401, "Browser session required; reload the results page")
        path = resolve_doc(token)
        if path is None:
            raise HTTPException(404, "Unknown document")
        from fastapi.responses import FileResponse
        return FileResponse(path, media_type=DOC_MIME, headers=headers)

    @app.get("/ui/clause/{clause_id:path}/source", include_in_schema=False)
    async def clause_source_pdf(clause_id: str, request: Request):
        """Official PDF of the clause, served same-origin so PDF.js can show it with the highlight
        and the panel. The URL is taken from the index (never from the request)."""
        guard(request, clause_id)
        try:
            data = await asyncio.to_thread(svc().source_pdf, clause_id)
        except Exception as ex:  # network / TLS / not a PDF: the viewer shows its own error
            raise HTTPException(502, f"Official PDF could not be fetched ({type(ex).__name__})")
        if data is None:
            raise HTTPException(404, "No official PDF for this clause")
        return Response(data, media_type=DOC_MIME, headers=headers)

    @app.get("/ui/clause/{clause_id:path}", include_in_schema=False)
    async def clause_get(clause_id: str, request: Request, context: int = 0, q: str = "", whole: bool = False):
        guard(request, clause_id)
        c = await asyncio.to_thread(svc().clause, clause_id, *await focus(clause_id, q, whole))
        if c is None:
            raise HTTPException(404, "এই ধারাটি সূচিতে নেই / clause not in index")
        if context:
            c = {**c, "context": await asyncio.to_thread(svc().context, clause_id, min(int(context), 3))}
        return JSONResponse(c, headers=headers)

    return state
