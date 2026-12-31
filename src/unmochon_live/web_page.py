"""An official web page shown with our highlight and explain/listen panel on it.

Nothing can be added to somebody else's live website, so the server gives the page's own HTML back with its design and
pictures, without its scripts and forms, plus our panel. A label on the page says that it is a copy, when it was read,
and links to the live page.
"""
from __future__ import annotations

import re
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup, Comment

from .web import absolute_css

REMOVE = "script,noscript,iframe,frame,object,embed,applet,base,meta,template,portal"
KEEP_LINKS = {"stylesheet", "icon"}
CSP = ("default-src 'none'; script-src 'self'; connect-src 'self'; media-src 'self' blob:; style-src 'self' 'unsafe-inline' https:; "
       "img-src 'self' data: https:; font-src 'self' data: https:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
OURS = ('<link rel="stylesheet" href="/pdfjs/web/unmochon_tooltip.css"><link rel="stylesheet" href="/static/page.css">'
        '<link rel="stylesheet" href="/static/access.css"><script src="/static/access.js"></script>'
        '<script src="/pdfjs/web/unmochon_colors.js" defer></script><script src="/static/page.js" defer></script>'
        '<script src="/pdfjs/web/unmochon_tooltip.js" defer></script>')


def _absolute(base, value, images=False):
    try:
        url = urljoin(base, value.strip())
        return url if urlsplit(url).scheme in ("http", "https") or images and url.startswith("data:image/") else None
    except ValueError:
        return None


def page_copy(html: str, url: str, checked_at: str, line: str = "") -> str:
    """The page with its own design, without anything that runs. `line` is the text to highlight."""
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select(REMOVE):
        node.decompose()
    for node in soup.find_all(string=lambda s: isinstance(s, Comment)):
        node.extract()
    for node in soup.find_all(True):
        if node.name == "link" and not KEEP_LINKS & set(node.get("rel") or []):
            node.decompose()
            continue
        if node.name == "style":
            node.string = absolute_css(url, node.get_text())
        if node.name == "img" and node.get("data-src"):  # pictures that a script loads later
            node["src"] = node["data-src"]
        for name in list(node.attrs):
            key = name.lower()
            if key.startswith("on") or key in ("srcdoc", "srcset", "ping", "action", "formaction", "nonce", "integrity", "crossorigin", "target", "autofocus"):
                del node[name]
            elif key in ("href", "src", "xlink:href", "poster", "background", "data"):
                if str(node[name]).startswith("#"):
                    continue
                fixed = _absolute(url, str(node[name]), images=node.name == "img")
                if fixed:
                    node[name] = fixed
                else:
                    del node[name]
            elif key == "style":
                node[name] = absolute_css(url, node[name])
        if node.name == "a" and str(node.get("href", "")).startswith("http"):
            node["target"], node["rel"] = "_blank", "noopener noreferrer"
    root = soup.html
    if root is None:
        soup = BeautifulSoup(f"<html><head></head><body>{soup}</body></html>", "html.parser")
        root = soup.html
    if soup.head is None:
        root.insert(0, soup.new_tag("head"))
    root["data-unm-url"], root["data-unm-checked"], root["data-unm-line"] = url, checked_at, line
    soup.head.insert(0, BeautifulSoup('<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">', "html.parser"))
    soup.head.append(BeautifulSoup(OURS, "html.parser"))
    return "<!DOCTYPE html>\n" + str(soup)


def same_line(wanted: str, passages: list[str]) -> str | None:
    """The line of the page that is the wanted text. Our stored text of a page can have small reading errors,
    so 70% of its words are enough."""
    split = lambda text: re.findall(r"[\w\u0980-\u09ff]+", re.sub(r"([\u09be-\u09cc])\1+", r"\1", text))
    words, best, line = set(split(wanted)), 0.0, None
    if len(words) < 3:
        return None
    for text in (part for p in passages for row in p.split("\n") for part in ([row] + re.split(r"(?<=[।?!])\s+", row))):
        found = set(split(text))
        share = len(words & found) / len(words)
        if share >= 0.7 and share - 0.002 * len(found) > best:  # the shortest line that has them
            best, line = share - 0.002 * len(found), text
    return line


def live_link(url: str, text: str) -> str:
    """The live page; the browser marks the text itself where it can (#:~:text=)."""
    words = re.sub(r"^\s*(?:\(?[০-৯0-9a-zক-ঙ]{1,3}[).।:]\s*)+", "", text).rstrip("…").split()
    if len(words) < 3:
        return url
    part = lambda w: quote(" ".join(w), safe="").replace("-", "%2D")
    return url.split("#")[0] + "#:~:text=" + (part(words) if len(words) <= 8 else part(words[:4]) + "," + part(words[-3:]))
