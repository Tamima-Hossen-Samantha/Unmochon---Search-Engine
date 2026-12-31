"""The landing page as a website that needs no computer of ours: python scripts/public_site.py [folder]

The folder can be uploaded to any host for plain files (Cloudflare Pages). Search, sign-in and the list of changes need the running
app, so they are taken out and the page says so.
"""
import re
import shutil
import sys
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "src" / "unmochon_live" / "ui"
FILES = ["static/" + name for name in ("style.css", "access.css", "access.js", "landing.css", "landing.js", "site.js", "cursor.svg",
         "fonts/NotoSansBengali.ttf", "fonts/OFL.txt", "fonts/TiroBangla.woff2", "fonts/TiroBangla-latin.woff2", "fonts/LICENSES.txt")]
HEADERS = """/*
  Content-Security-Policy: default-src 'self'; base-uri 'self'; frame-ancestors 'none'; form-action 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: same-origin
"""


def text(bangla: str, english: str) -> str:
    return f'<p class="ld-note" data-bn="{bangla}" data-en="{english}">{bangla}</p>'


def page() -> str:
    html = (UI / "templates" / "landing.html").read_text(encoding="utf-8")
    for what, instead in (
            (r'<meta name="ui-csrf"[^>]*>\n', ""),
            (r'<a class="ld-button ld-home".*?</a>\n', ""),
            (r'<form id="search-form".*?</form>', text("সার্চ আমাদের নিজেদের কম্পিউটারে চলে, তাই এই ওয়েবসাইট থেকে খোলা যায় না।",
                                                       "The search runs on our own computer, so it cannot be opened from this website.")),
            (r'<section id="login-panel".*?</section>\n', ""),
            (r'<a class="ld-button" href="/changes".*?</a>', ""),
            (r'<button type="button" id="install-app".*?</button>\s*<dl>.*?</dl>', text("অ্যাপটি এখন শুধু আমাদের টিম ব্যবহার করছে।", "For now only our team uses the app.")),
            (r'<link rel="stylesheet" href="/static/style.css">', '<link rel="stylesheet" href="/static/style.css"><link rel="stylesheet" href="/static/results.css">'
                                                                  '<link rel="stylesheet" href="/static/access.css"><script src="/static/access.js"></script>'),
            (r'/static/app\.js', "/static/site.js")):
        html, found = re.subn(what, lambda _: instead, html, flags=re.S)
        if found != 1:
            raise SystemExit(f"STOP: landing.html has changed, {found} times found: {what}")
    return html


def build(folder: Path):
    html = page()
    shutil.rmtree(folder / "static", ignore_errors=True)
    for name in [*FILES, *(n[1:] for n in {*re.findall(r'src="(/logo/[^"]+)"', html), "/logo/FEVICON.png"})]:
        source = UI / (name if name.startswith("static") else "static/" + name)
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, folder / name)
    shutil.copytree(UI / "static" / "landing", folder / "static" / "landing")
    # without the colours of the PDF viewer, which is not on the website
    (folder / "static" / "results.css").write_text(re.sub(r"@import[^;]*;.*\n", "", (UI / "static" / "results.css").read_text(encoding="utf-8")), encoding="utf-8")
    (folder / "index.html").write_text(html, encoding="utf-8")
    (folder / "404.html").write_text(html, encoding="utf-8")
    (folder / "_headers").write_text(HEADERS, encoding="utf-8")


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
    build(target)
    print("Ready:", target.resolve())
