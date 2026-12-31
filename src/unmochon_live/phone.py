"""The app on phones and other computers (start_phone.bat): a web address that leads to this computer, shown as a QR code.

The app stays on this computer; Cloudflare or Tailscale only pass the pages on. Cloudflare needs no account, but gives a new
address at every start. If Tailscale is installed and signed in, it is used, and the address stays the same.
"""
from __future__ import annotations

import atexit
import io
import json
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import httpx

from .remote import Route, other_ips

ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = ROOT / "phone_key.txt"
PROGRAM = ROOT / "tools" / ("cloudflared.exe" if sys.platform == "win32" else "cloudflared")
SOURCE = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-" + (
    "windows-amd64.exe" if sys.platform == "win32" else "linux-amd64")
address = ""  # https://..., as soon as there is one


def key() -> str:
    """The access key: made once, so that a phone that knows it stays signed in."""
    if not (KEY_FILE.exists() and KEY_FILE.read_text(encoding="utf-8").strip()):
        KEY_FILE.write_text(secrets.token_hex(6), encoding="utf-8")
    return KEY_FILE.read_text(encoding="utf-8").strip()


def picture() -> bytes:
    """The QR code (SVG): the address with the key, so that nothing has to be typed. The part after # is not sent over the internet."""
    import segno
    out = io.BytesIO()
    segno.make(f"{address}/search#key={key()}", error="m").save(out, kind="svg", scale=8, border=4, dark="#1c1815", light="#fff")
    return out.getvalue()


def tailscale(port: int) -> str | None:
    if not shutil.which("tailscale"):
        return None
    try:
        state = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, timeout=20).stdout)
        if state.get("BackendState") != "Running":
            print("  Tailscale is not signed in, so Cloudflare is used.", flush=True)
            return None
        print("  Tailscale: if it shows a link now, open it and allow Funnel.", flush=True)
        subprocess.run(["tailscale", "funnel", "--bg", str(port)], check=True, timeout=180)
        atexit.register(subprocess.run, ["tailscale", "funnel", "reset"])
        return "https://" + state["Self"]["DNSName"].rstrip(".")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as ex:
        print(f"  Tailscale did not open an address ({type(ex).__name__}), so Cloudflare is used.", flush=True)
        return None


def program() -> str:
    """cloudflared, downloaded once from its makers."""
    if found := shutil.which("cloudflared"):
        return found
    if not PROGRAM.exists():
        print("  Downloading the tunnel program of Cloudflare (56 MB, only the first time) ...", flush=True)
        PROGRAM.parent.mkdir(exist_ok=True)
        part = PROGRAM.with_suffix(".part")
        with httpx.stream("GET", SOURCE, follow_redirects=True, timeout=60) as answer, part.open("wb") as file:
            answer.raise_for_status()
            for piece in answer.iter_bytes():
                file.write(piece)
        part.chmod(0o755)
        part.replace(PROGRAM)
    return str(PROGRAM)


def cloudflare(port: int):
    """Starts the tunnel. Gives the program and its address, or the last lines it wrote."""
    tunnel = subprocess.Popen([program(), "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{port}"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    atexit.register(tunnel.kill)
    lines, ready = [], threading.Event()

    def read():  # to the end, otherwise the program stops when nobody takes its lines
        for line in tunnel.stderr:
            lines.append(line.strip())
            del lines[:-40]
            if found := re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line):
                tunnel.address = found.group()
                ready.set()
        ready.set()
    tunnel.address = None
    threading.Thread(target=read, daemon=True).start()
    ready.wait(60)
    if not tunnel.address:
        tunnel.kill()
    return tunnel, lines


def answers(url: str) -> bool:
    """Does the app answer at the address? Asked over the internet, as a phone does."""
    def there(client):
        with client:
            return client.get(f"{url}/static/app.webmanifest").status_code == 200
    try:
        return there(httpx.Client(timeout=10))
    except httpx.TransportError:
        for ip in other_ips(httpx.URL(url).host):  # this computer may not know a new name yet
            try:
                if there(httpx.Client(transport=Route(ip), timeout=10)):
                    return True
            except httpx.TransportError:
                continue
    return False


def _show(port: int):
    for _ in range(24):  # the app starts at the same time, and a new address needs a moment
        if answers(address):
            break
        time.sleep(5)
    else:
        print(f"\n  PROBLEM: {address} does not answer yet. Try it on the phone in two minutes.", flush=True)
    line = "=" * 78
    print(f"\n{line}\nPHONE: scan the picture at http://127.0.0.1:{port}/phone (it opens now)\n"
          f"or open {address}\nAccess key: {key()}   Give it only to people you trust.\n{line}\n", flush=True)
    webbrowser.open(f"http://127.0.0.1:{port}/phone")


def _keep(port: int):
    """Opens the address, and a new one if the tunnel ends."""
    global address
    for again in range(20):
        try:
            address = tailscale(port) or ""
            if address:
                return _show(port)
            tunnel, lines = cloudflare(port)
        except (OSError, httpx.HTTPError) as ex:
            print(f"  PROBLEM: no address for phones ({type(ex).__name__} {ex}). The app works on this computer.", flush=True)
            return
        if not tunnel.address:
            print("  PROBLEM: Cloudflare gave no address. Next try in 30 seconds.\n    " + "\n    ".join(lines[-3:]), flush=True)
            time.sleep(30)
            continue
        address = tunnel.address
        if again:
            print("  THE ADDRESS FOR PHONES CHANGED. Scan the new picture.", flush=True)
        _show(port)
        tunnel.wait()
        address = ""


def start(port: int):
    print("Opening an address for phones and other computers ...", flush=True)
    threading.Thread(target=_keep, args=(port,), daemon=True).start()
