"""The web address for phones, with a program that only pretends to be cloudflared. No address is opened."""
import sys

import pytest

from unmochon_live import phone


def pretend(tmp_path, monkeypatch, *lines, stays):
    code = tmp_path / "tunnel.py"
    code.write_text("import sys, time\n" + "".join(f"print({line!r}, file=sys.stderr, flush=True)\n" for line in lines)
                    + ("time.sleep(30)\n" if stays else ""))
    real = phone.subprocess.Popen
    monkeypatch.setattr(phone, "program", lambda: "cloudflared")
    monkeypatch.setattr(phone.subprocess, "Popen", lambda command, **rest: real([sys.executable, str(code)], **rest))


def test_address_is_read_from_the_tunnel(tmp_path, monkeypatch):
    pretend(tmp_path, monkeypatch, "INF Requesting new quick Tunnel on trycloudflare.com...",
            "INF |  https://some-new-words.trycloudflare.com  |", stays=True)
    tunnel, _ = phone.cloudflare(8000)
    assert tunnel.address == "https://some-new-words.trycloudflare.com" and tunnel.poll() is None
    tunnel.kill()


def test_refused_tunnel_gives_the_reason(tmp_path, monkeypatch):
    pretend(tmp_path, monkeypatch, 'failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel": refused', stays=False)
    tunnel, lines = phone.cloudflare(8000)
    assert tunnel.address is None and "refused" in lines[0]


def test_key_stays_the_same(tmp_path, monkeypatch):
    monkeypatch.setattr(phone, "KEY_FILE", tmp_path / "phone_key.txt")
    assert phone.key() == phone.key() and len(phone.key()) == 12


@pytest.mark.parametrize("state", [b"", b'{"BackendState": "NeedsLogin"}'])
def test_cloudflare_is_used_if_tailscale_is_not_ready(monkeypatch, state):
    monkeypatch.setattr(phone.shutil, "which", lambda name: name)
    monkeypatch.setattr(phone.subprocess, "run", lambda *_, **__: type("R", (), {"stdout": state}))
    assert phone.tailscale(8000) is None
