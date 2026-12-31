import argparse
import asyncio
import json
import logging
import os
import sys
from dataclasses import replace
from .config import Settings
from .orchestrator import Orchestrator
from .schemas import Query

def main():
    parser=argparse.ArgumentParser(description="Unmochon Live Week 1")
    sub=parser.add_subparsers(dest="command",required=True)
    ask=sub.add_parser("ask");ask.add_argument("question");ask.add_argument("--json",action="store_true")
    ask.add_argument("--web",action="store_true",help="allow the official-website search (as if the user agreed)")
    update=sub.add_parser("update-dataset", help="Offline original-filtered ChromaDB + BM25 update")
    update.add_argument("folder")
    update.add_argument("--metadata", help="Original-format doc_metadata.json updates")
    sub.add_parser("chat")
    sub.add_parser("doctor")
    sub.add_parser("save-pages",help="read every official entry page once and keep a copy for when a site is down")
    speed=sub.add_parser("speed-test",help="reranker time on this computer, normal against 8-bit")
    speed.add_argument("--n",type=int,default=5,help="number of dev questions")
    serve=sub.add_parser("serve");serve.add_argument("--host",default="127.0.0.1");serve.add_argument("--port",type=int,default=8000)
    args=parser.parse_args()
    phones=args.command=="serve" and os.getenv("PHONE")=="1"  # start_phone.bat
    if phones:
        from . import phone
        os.environ["API_KEY"]=phone.key()
    settings=Settings.load()
    if args.command=="update-dataset":
        if settings.rag_backend == "stage6":
            parser.error("Legacy update-dataset is disabled for Stage 6; use fresh source review "
                         "and a NEW isolated Stage 6 paired generation, never mutate the active index")
        from .datasets import update_dataset
        print(json.dumps(update_dataset(args.folder, args.metadata), ensure_ascii=False, indent=2));return
    if args.command=="serve":
        if args.host not in {"127.0.0.1","localhost","::1"} and not settings.api_key:
            parser.error("A non-loopback bind requires API_KEY; set APP_ENV=production for deployment")
        if settings.rag_backend=="stage6" and os.getenv("UNMOCHON_BACKEND","").lower()!="stage6":
            settings=replace(settings,rag_backend="original")  # same rule as run_unmochon.py
        from . import remote
        if remote.servers():
            remote.check()
        print(f"Search system: {settings.rag_backend} | web search: {'on' if settings.enable_web_search else 'OFF'}",flush=True)
        import uvicorn
        from .api import create_app
        print(f"Unmochon search UI: http://{args.host}:{args.port}")
        if phones:
            phone.start(args.port)
        uvicorn.run(create_app(settings),host=args.host,port=args.port);return
    if args.command=="save-pages":
        from .registry import Registry
        import httpx
        from .web import LiveRetriever,browser_page
        registry=Registry(settings.source_registry)
        fetcher=LiveRetriever(settings,registry).fetcher
        # the entry pages of the services, and the web pages that are in our own documents
        meta=json.loads((settings.root/"data"/"doc_metadata.json").read_text(encoding="utf-8"))
        ours=dict.fromkeys(m["source_url"] for name,m in meta.items() if "web" in name.lower() and m.get("source_url"))
        todo=[(s.id,s.domains,s.seeds) for s in registry.services]+[("our documents",(),list(ours))]
        async def save():
            for name,domains,seeds in todo:
                for url in seeds:
                    page,why,how=None,"no text","direct"
                    try:page=await fetcher.fetch(url,domains)
                    except Exception as ex:  # noqa: BLE001  (report and go on with the next site)
                        why=type(ex).__name__
                        if isinstance(ex,httpx.HTTPStatusError):
                            why=f"HTTP {ex.response.status_code}"
                    if not (page and page.passages) and why not in {"HTTP 401","HTTP 403","HTTP 429"}:  # those are refusals
                        try:
                            page,how=await asyncio.to_thread(browser_page,url,domains),"browser"
                            fetcher.save(url,page)
                        except Exception as ex:  # noqa: BLE001
                            why+=f", browser: {ex or type(ex).__name__}"[:90]
                    if page and page.passages:
                        try:await fetcher.add_styles(url,page)  # so the copy keeps its design when the site is down
                        except (httpx.HTTPError,ValueError,OSError):pass
                        print(f"OK    {name:<18} {len(page.passages):>3} passages ({how})  {url}\n        {page.passages[0][:90]!r}",flush=True)
                    else:print(f"FAIL  {name:<18} {why}  {url}",flush=True)
        asyncio.run(save());return
    if args.command=="speed-test":
        from .rerank import speed_test
        speed_test(args.n);return
    if args.command=="doctor":
        from .doctor import diagnose
        print(json.dumps(diagnose(settings), ensure_ascii=False, indent=2));return
    logging.basicConfig(level=logging.WARNING)
    if settings.rag_backend == "original":
        from filelock import FileLock
        database_lock = FileLock(str(settings.root / ".database.lock"), timeout=0)
        database_lock.acquire()  # released automatically on process exit

    from .api import make_orchestrator
    engine=make_orchestrator(settings)
    async def run():
        if args.command=="ask":
            result=await engine.ask(Query(question=args.question,allow_web=args.web))
            if args.json:
                print(result.model_dump_json(indent=2));return
            print(f"Route: {result.route} | Status: {result.status} | Action: {result.action}")
            print("Steps: "+" -> ".join(result.trace))
            print("Warnings:\n  "+"\n  ".join(result.warnings or ["-"]))
            for e in result.evidence:
                print(f"  [{e.source_kind}] {e.title or e.document_id} | {e.source_url or ''} | {' '.join(e.text.split())[:120]}")
            return
        print("Unmochon Live — type exit to quit; live sources may be unavailable.")
        while True:
            try:q=await asyncio.to_thread(input,"আপনি > ")
            except (EOFError,KeyboardInterrupt):break
            if q.lower().strip() in {"exit","quit"}:break
            if len(q.strip())<2:continue
            result=await engine.ask(Query(question=q))
            print(f"[{result.route} / {result.status}]\n{result.answer}\n")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nবিদায়।")
