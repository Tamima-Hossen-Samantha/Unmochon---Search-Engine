import asyncio
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin, parse_qs, unquote
from dataclasses import asdict, dataclass, field
import httpx
from bs4 import BeautifulSoup
from .schemas import Evidence, now
from .text import normalize, tokens

class SourceError(ValueError): pass

def page_key(url):return hashlib.sha256(url.encode()).hexdigest()[:24]  # name of the saved copy of a page

PASSAGE_CHARS=900  # target passage length
SAVED_FRESH=timedelta(hours=24)  # a saved copy younger than this is used without visiting the site
PARALLEL=4         # pages read at the same time
MAX_RERANK=16      # passages the reranker reads per question
CLOSEST=3          # passages shown with "not certain" when none is above the threshold
CLOSEST_SCORE=0.05 # ... and only with at least this score; lower ones were unrelated notices (30 development questions)
SAME_THING=(("নামজারি","মিউটেশন"),("জিডি","সাধারণ ডায়েরি"),("খতিয়ান","পর্চা"))  # people / websites use either name


def wordings(question):
    """The question, and the same question with the other name of a service."""
    out=[question]
    for pair in SAME_THING:
        for name,other in (pair,pair[::-1]):
            changed=re.sub(r"(?<![\u0980-\u09ff])"+name,other,question).replace("মিউটেশনর","মিউটেশনের")
            if changed!=question:out.append(changed)
    return out


def answer_line(question,text):
    """The line of a passage that shares most words with the question, copied exactly, or None.
    A line with a number wins when the question asks for one. Long paragraphs are cut at sentence ends."""
    common=set(map(normalize,("করা","যায়","না","গিয়ে","হয়","যাবে","লাগে","টাকা","পারি")))
    asked={w for w in tokens(" ".join(wordings(question))) if w not in common}
    number=re.search(r"কত|কয়|fee|cost|how (much|many|long)|age|koto",normalize(question))
    def score(line):
        words=set(tokens(line))
        same=sum(any(a==w or min(len(a),len(w))>3 and (a.startswith(w) or w.startswith(a)) for w in words) for a in asked)
        return same+(0.5 if same and number and re.search(r"[0-9০-৯]{2}",line) else 0)
    lines=[]
    for line in text.split("\n"):
        lines+=[line] if " | " in line or len(line)<150 else re.split(r"(?<=[।?!])\s+",line)
    best=max(lines,key=score,default="")
    return best.strip() if score(best)>0 else None


def saved_passage(folder,passage_id):
    """The passage behind a web result id (WEB_<page>_C<number>), from the saved copy of the page."""
    m=re.fullmatch(r"WEB_([0-9a-f]{24})_C(\d{4})",passage_id)
    try:
        page=json.loads((Path(folder)/(m[1]+".json")).read_text(encoding="utf-8"))
        text=page["passages"][int(m[2])]
    except (TypeError,OSError,ValueError,LookupError):return None
    return {"clause_id":passage_id,"text":text,"lines":text.split("\n"),"doc_id":page["title"],"ministry":urlsplit(page["url"]).hostname,
            "page":None,"bbox":None,"source_url":page["url"],"checked_at":page["checked_at"]}


def has_word(text, word):
    """Whole-word match: "ফি" (fee) must not match inside "অফিস" (office), even when the page puts
    invisible joiners (U+200C/U+200D) inside words, as in "অ\u200cফি\u200cসিয়াল"."""
    text = text.replace("\u200c", "").replace("\u200d", "")
    return re.search(r"(?<![\w\u0980-\u09ff])" + re.escape(word) + r"(?![\w\u0980-\u09ff])", text) is not None


def tls_verify():
    """Certificates are always verified. With the `truststore` package the OS trust store is used,
    which (on Windows) also completes the incomplete certificate chains many .gov.bd sites send;
    plain Python/certifi rejects those, so every page would fail as unreadable."""
    try:
        import ssl
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        return True

def host_allowed(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)

def verify_url(url, domains=()):
    p = urlsplit(url)
    host = (p.hostname or "").lower().rstrip(".")
    if p.scheme != "https" or not host or p.username or p.password or p.port not in (None,443):
        raise SourceError("Expected public HTTPS government URL")
    if not host.endswith(".gov.bd"):
        raise SourceError("Non-government domain rejected")
    if domains and not host_allowed(host, domains):
        raise SourceError("Outside relevant authority domains")
    return host

async def public_dns(host):
    loop = asyncio.get_running_loop()
    addresses = await loop.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
        raise SourceError("Non-public address rejected")

@dataclass
class Page:
    url: str
    title: str
    passages: list[str]
    links: list[str]
    checked_at: str
    sha256: str
    link_text: dict[str,str]=field(default_factory=dict)
    html: str=field(default="",repr=False)  # saved next to the JSON; shown with the highlight on it (web_page.py)

class OfficialFetcher:
    def __init__(self, settings, transport=None, resolver=public_dns, saved_dir=None):
        self.settings=settings; self.transport=transport; self.resolver=resolver; self.saved_dir=saved_dir

    def _saved_file(self,url):
        return self.saved_dir/(page_key(url)+".json")

    def saved_as(self,key):
        """The saved page behind a web result id (WEB_<key>_C<number>)."""
        try:
            file=self.saved_dir/(key+".json");html=file.with_suffix(".html")
            return Page(**json.loads(file.read_text(encoding="utf-8")),html=html.read_text(encoding="utf-8") if html.exists() else "")
        except (TypeError,OSError,ValueError):return None

    def saved(self,url):
        """The copy of this page from the last successful visit (many .gov.bd sites are often down)."""
        return self.saved_as(page_key(url)) if self.saved_dir else None

    async def fetch(self,url,domains=()):
        page=await self._fetch(url,domains)
        self.save(url,page)
        return page

    def save(self,url,page):
        if self.saved_dir is not None and page.passages:
            self.saved_dir.mkdir(parents=True,exist_ok=True)
            data=asdict(page);html=data.pop("html")
            self._saved_file(url).write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding="utf-8")
            self._saved_file(url).with_suffix(".html").write_text(html,encoding="utf-8")

    def _client(self):
        return httpx.AsyncClient(timeout=self.settings.web_timeout, follow_redirects=False,
                transport=self.transport, trust_env=False, verify=tls_verify(),
                headers={"User-Agent":"Mozilla/5.0 (compatible; UnmochonResearch/0.1; read-only official information retrieval)"})

    async def add_styles(self,url,page):
        """Keep the page's stylesheets in the saved copy (as "Save page as" does): some sites let browsers use them only
        on the site itself. Same rules as for pages: https .gov.bd only. A file that fails stays a link."""
        soup=BeautifulSoup(page.html,"html.parser")
        links=[n for n in soup.select('link[rel~="stylesheet"][href]') if not n.has_attr("data-unm-tried")][:40]
        if not links:return page
        async def read(client,href):
            await self.resolver(verify_url(href,()))
            async with client.stream("GET",href) as r:
                if r.has_redirect_location:  # kept in the government's cloud storage: the browser reads it there itself
                    return urljoin(href,r.headers["location"]),None
                r.raise_for_status();css=b""
                if "css" not in r.headers.get("content-type",""):raise SourceError("Not a stylesheet")
                async for chunk in r.aiter_bytes():
                    css+=chunk
                    if len(css)>self.settings.web_max_bytes:raise SourceError("Stylesheet exceeds byte limit")
            return href,css.decode("utf-8",errors="replace")
        async with self._client() as client:
            hrefs=[urljoin(page.url,n["href"]) for n in links]
            found=await asyncio.gather(*(asyncio.wait_for(read(client,h),10) for h in hrefs),return_exceptions=True)
        for node,got in zip(links,found):
            node["data-unm-tried"]="1"
            if isinstance(got,BaseException):continue
            href,css=got
            if css is None:
                if href.startswith("https://"):node["href"]=href
                continue
            style=soup.new_tag("style")
            if node.get("media"):style["media"]=node["media"]
            style.string=absolute_css(href,css).replace("</","<\\/")
            node.replace_with(style)
        page.html=str(soup);self.save(url,page)
        return page

    async def _fetch(self,url,domains=()):
        async with self._client() as client:
            for _ in range(5):
                host=verify_url(url,domains)
                await self.resolver(host)
                async with client.stream("GET",url) as response:
                    if response.status_code in (301,302,303,307,308):
                        location=response.headers.get("location")
                        if not location: raise SourceError("Missing redirect location")
                        url=urljoin(url,location); continue
                    response.raise_for_status()
                    ct=response.headers.get("content-type","").lower()
                    if "html" not in ct and "text/plain" not in ct:
                        raise SourceError("Unsupported content: PDF/OCR processing belongs to acquisition phase")
                    chunks=[];size=0
                    async for chunk in response.aiter_bytes():
                        size+=len(chunk)
                        if size>self.settings.web_max_bytes: raise SourceError("Page exceeds byte limit")
                        chunks.append(chunk)
                    raw=b"".join(chunks)
                    encoding=response.encoding or "utf-8"
                return parse_page(url,raw,encoding)
        raise SourceError("Too many redirects")

def absolute_css(base,text):
    """url(...) in a stylesheet, relative to where the stylesheet came from."""
    return re.sub(r"url\(\s*['\"]?(?!data:|https?:|#)([^'\")]+)['\"]?\s*\)",lambda m:f'url("{urljoin(base,m[1])}")',text or "")

def parse_page(url,raw,encoding="utf-8"):
    html=raw.decode(encoding,errors="replace")
    soup=BeautifulSoup(html,"html.parser")
    title=soup.title.get_text(" ",strip=True) if soup.title else urlsplit(url).hostname or ""
    link_text={urljoin(url,a["href"]):a.get_text(" ",strip=True) for a in soup.select("a[href]")}
    links=list(link_text)
    for node in soup.select("script,style,nav,footer,header,aside,noscript"):
        node.decompose()
    for node in soup.select("form"):  # some sites (Oracle APEX, ASP.NET) put the whole page in one form
        if not node.decomposed and sum(len(x.get_text(strip=True)) for x in node.select("p,li,td,h1,h2,h3"))<200:
            node.decompose()
    # Government portal templates put menus in plain divs/lists: drop blocks named like navigation.
    for node in soup.select('[class*="menu"],[id*="menu"],[class*="nav"],[id*="nav"],[class*="breadcrumb"],'
                            '[class*="footer"],[id*="footer"],[class*="sidebar"],[id*="sidebar"],[class*="dropdown"]'):
        if node.name not in ("html","body","main","form"):  # e.g. <body class="apex-side-nav"> is the whole page
            node.decompose()
    content=soup.select_one("main,article,#content,.content") or soup.body or soup
    # One passage = a heading with the text or table rows under it, so "Fee" and "1500 taka" stay together.
    layout=lambda n:n.find("tr") is not None  # a table used for page layout is not one row
    passages=[];block=[];seen=set();headings=set()
    def flush():
        text="\n".join(block);only_heading=len(block)==1 and block[0] in headings;block.clear()
        # a heading alone (e.g. an FAQ question whose answer loads on click) answers nothing
        if len(text)>=30 and not only_heading and text not in passages:passages.append(text)
    for node in content.select("h1,h2,h3,h4,p,li,tr,dt,dd,div"):
        if node.name=="div" and node.find(["h1","h2","h3","h4","p","li","tr","dt","dd","div"]): continue  # only text divs
        if layout(node) or any(not layout(p) for p in node.find_parents(["h1","h2","h3","h4","p","li","tr","dt","dd"])): continue
        if node.name=="tr":
            t=" | ".join(x for c in node.find_all(["td","th"]) if (x:=" ".join(c.get_text(" ",strip=True).split())))
        else:
            t=" ".join(node.get_text(" ",strip=True).split())
        links_text=sum(len(x.get_text(" ",strip=True)) for x in node.select("a"))
        if len(t)<4 or t in seen or links_text>0.5*len(t): continue  # a block of links is a menu
        seen.add(t);t=t[:4000]
        if node.name[0]=="h" or sum(map(len,block))+len(t)>PASSAGE_CHARS:
            heading=block[0] if block and node.name[0]!="h" and len(block[0])<150 else ""
            flush()
            if heading:block.append(heading)  # a long section keeps its heading in every part
        if node.name[0]=="h":headings.add(t)
        block.append(t)
    flush()
    if not passages:
        text=re.sub(r"\s+"," ",content.get_text(" ",strip=True))
        if len(text)>=60: passages=[text[:4000]]
    return Page(url,title,passages,links,now(),hashlib.sha256(raw).hexdigest(),link_text,html)

def browser_page(url,domains):
    """Read a page with the installed Edge / Chrome, for sites that build their text with JavaScript.
    Used only by `save-pages`, for the entry pages in config/sources.json."""
    verify_url(url,domains)
    folders=[os.environ.get(k,"") for k in ("ProgramFiles(x86)","ProgramFiles","LOCALAPPDATA")]
    exe=os.getenv("BROWSER_PATH") or next((str(p) for f in folders if f for p in (
        Path(f)/"Microsoft/Edge/Application/msedge.exe",Path(f)/"Google/Chrome/Application/chrome.exe") if p.exists()),None) \
        or shutil.which("chromium") or shutil.which("google-chrome")
    if not exe:raise SourceError("No Edge or Chrome found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        raw=subprocess.run([exe,"--headless","--disable-gpu","--no-first-run","--user-data-dir="+profile,
            "--virtual-time-budget=15000","--dump-dom",url],capture_output=True,timeout=60).stdout
    page=parse_page(url,raw)
    if any(x in raw for x in (b'id="main-frame-error"',b'class="neterror"',b'id="main-message"')) or re.search(r"just a moment|access denied|forbidden|not found|\b[45]\d\d\b",page.title,re.I):
        raise SourceError("The browser got an error page")
    if not page.passages:raise SourceError("The browser found no text")
    return page

class DuckDuckGoSearch:
    """Best-effort, key-free discovery. Search snippets are NEVER answer evidence."""
    def __init__(self, settings): self.settings=settings
    async def search(self, question, domains):
        filters=" OR ".join("site:"+d for d in domains) if domains else "site:gov.bd"
        async with httpx.AsyncClient(timeout=self.settings.web_timeout,trust_env=False,verify=tls_verify()) as client:
            async with client.stream("GET","https://html.duckduckgo.com/html/",params={"q":question+" "+filters}) as r:
                r.raise_for_status();chunks=[];size=0
                async for chunk in r.aiter_bytes():
                    size+=len(chunk)
                    if size>self.settings.web_max_bytes: raise SourceError("Search response too large")
                    chunks.append(chunk)
        soup=BeautifulSoup(b"".join(chunks),"html.parser");urls=[]
        for a in soup.select("a.result__a"):
            link=a.get("href","");p=urlsplit(link)
            if "duckduckgo.com" in (p.hostname or ""):
                link=parse_qs(p.query).get("uddg",[""])[0]
            try: verify_url(link,domains)
            except (SourceError,ValueError): continue
            if link not in urls:urls.append(link)
        return urls[:6]

class LiveRetriever:
    """Reads official pages for one question. With the app's reranker, a passage is shown only if the
    reranker is as confident as for our own documents (same threshold); without it, by matching words."""
    def __init__(self,settings,registry,fetcher=None,searcher=None,reranker=None):
        self.settings=settings;self.registry=registry;self.reranker=reranker
        self.fetcher=fetcher or OfficialFetcher(settings,saved_dir=settings.root/"data"/"service_pages")
        self.searcher=searcher or DuckDuckGoSearch(settings)

    def _best(self,question,candidates):
        """candidates: (page, text, freshness, words matched, passage id) -> passages, whether they are confident, best score.
        Below the threshold the closest passages are returned as not confident, as for our own documents."""
        candidates=sorted(candidates,key=lambda c:-c[3])[:MAX_RERANK]
        if self.reranker is None:
            found=[c for c in candidates if self._words_answer(question,c)][:6]
            return found,bool(found),None
        if not candidates:return [],False,None
        from .rerank import predict
        texts=[f"{c[0].title}: {c[1][:2000]}" for c in candidates]
        asked=wordings(question)
        scores=predict(self.reranker.cross,[(q,t) for q in asked for t in texts])
        scores=[max(scores[i::len(texts)]) for i in range(len(texts))]
        ranked=sorted(zip(scores,range(len(candidates))),reverse=True)
        found=[candidates[i] for s,i in ranked if s>=self.reranker.cfg.get("threshold",0)][:6]
        return found or [candidates[i] for s,i in ranked if s>=CLOSEST_SCORE][:CLOSEST],bool(found),ranked[0][0]

    @staticmethod
    def _words_answer(question,candidate):
        _,text,_,matched,_=candidate
        q,t=question.lower(),text.lower()
        intent_groups=[
            (("document","কাগজ","নথি"),("document","কাগজ","নথি","nid","brc","birth","জন্ম","পরিচয়","পরিচয়")),
            (("fee","fees","ফি","খরচ"),("fee","fees","ফি","টাকা","bdt","cost","tk")),
            (("age","বয়স","বয়স"),("age","বয়স","বয়স","বছর")),
        ]
        requested=[terms for asked,terms in intent_groups if any(has_word(q,w) for w in asked)]
        # Service name alone or a maintenance banner is not an answer.
        requirement_words=("document","application","registration","eligib","require","কাগজ","আবেদন","নিবন্ধ","প্রয়োজন","যোগ্য","ফরম","বয়স","fee","cost","ফি","টাকা")
        return bool((matched or requested) and any(w in t for w in requirement_words)
                    and all(any(has_word(t,w) for w in terms) for terms in requested))

    async def retrieve(self,question,service=None,extra_seeds=()):
        domains=service.domains if service else self.registry.policy_domains if extra_seeds else ()
        queue=list(service.seeds if service else extra_seeds)
        warnings=[];trace=["OFFICIAL_DISCOVERY"];candidates=[];fetched=0
        qt=set(tokens(" ".join(wordings(question))))
        async def read(url):
            host=urlsplit(url).hostname
            page=self.fetcher.saved(url) if hasattr(self.fetcher,"saved") else None
            if page and page.html and datetime.now(timezone.utc)-datetime.fromisoformat(page.checked_at)<SAVED_FRESH:
                warnings.append(f"{host}: using the copy saved on {page.checked_at[:10]}.")
                return page,"not_checked"
            try:
                live=await self.fetcher.fetch(url,domains)
                if live.passages or not page:return live,"checked_now_version_unknown"
                warnings.append(f"{host} shows no readable text; using the copy saved on {page.checked_at[:10]}.")
                return page,"not_checked"
            except (httpx.HTTPError,SourceError,OSError,UnicodeError) as ex:
                code=f" {ex.response.status_code}" if isinstance(ex,httpx.HTTPStatusError) else ""
                if page:
                    warnings.append(f"{host} is not reachable now; using the copy saved on {page.checked_at[:10]}.")
                    return page,"not_checked"
                warnings.append(f"Could not read {host} ({type(ex).__name__}{code}); no facts inferred from it.")
                return None,None
        async def work():
            nonlocal fetched
            if self.settings.enable_web_search:
                try:
                    found=await self.searcher.search(question,domains)
                    trace.append(f"SEARCH_RESULTS:{len(found)}");queue[:0]=found  # specific pages before home pages
                except (httpx.HTTPError,SourceError):warnings.append("Search unavailable; using curated official entry points.")
            seen=set();texts=set()
            while queue and len(seen)<self.settings.web_max_pages:
                batch=[]
                while queue and len(batch)<PARALLEL and len(seen)<self.settings.web_max_pages:
                    url=queue.pop(0)
                    if url in seen:continue
                    try:verify_url(url,domains)
                    except (SourceError,ValueError):continue
                    seen.add(url);batch.append(url)
                deeper=[]
                for url,(page,freshness) in zip(batch,await asyncio.gather(*map(read,batch))):
                    if page is None:continue
                    fetched+=1
                    for number,text in enumerate(page.passages):
                        if text not in texts:  # same block on every page of a site
                            texts.add(text)
                            candidates.append((page,text,freshness,len(qt&set(tokens(text))),f"WEB_{page_key(url)}_C{number:04d}"))
                    for link in page.links:
                        try:verify_url(link,domains)
                        except (SourceError,ValueError):continue
                        words=len(qt&set(tokens(page.link_text.get(link,"")+" "+unquote(link))))
                        if link not in seen and link not in queue and (words or any(s in unquote(link).lower() for s in
                            ("instruction","document","faq","enroll","registration","fee","clearance","khatian","porcha",
                             "mutation","namjari","charter","নিবন্ধ","কাগজ","প্রয়োজন","ফি","খতিয়ান","নামজারি"))):
                            deeper.append((words,link))
                # links whose text shares two or more words with the question go before the other entry pages
                deeper.sort(key=lambda x:-x[0])
                queue[:0]=[u for w,u in deeper if w>=2]
                queue.extend(u for w,u in deeper if w<2)
        try:
            async with asyncio.timeout(self.settings.web_total):await work()
        except TimeoutError:warnings.append("Official retrieval reached the time budget.")
        trace.append(f"OFFICIAL_PAGES_FETCHED:{fetched}")
        best,confident,score=await asyncio.to_thread(self._best,question,candidates)
        trace.append(f"PASSAGES:{len(best)}/{len(candidates)}"+("" if score is None else f" best {score:.4f}"))
        evidence=[Evidence(id=passage_id,text=text,answer_line=answer_line(question,text),source_kind="official_web",title=page.title,source_url=page.url,
            checked_at=page.checked_at,content_sha256=page.sha256,
            verification="official_fetched",freshness=freshness) for page,text,freshness,_,passage_id in best]
        warnings.append("Live passages are source excerpts; fetching today does not establish latest-version validity or a complete personalised checklist.")
        # Separate source availability from answer adequacy.
        status="EVIDENCE_FOUND" if confident else "NEEDS_VERIFICATION" if fetched else "UNAVAILABLE"
        return evidence,list(dict.fromkeys(warnings)),trace,status
