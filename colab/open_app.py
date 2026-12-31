"""Run the app on Google Colab. Colab shows it at its own web address, which only the signed-in Colab user can open.

Colab's address differs from the server's, so the app's same-address check and browser cookie would fail there. This
launcher keeps the one browser session itself; the page's request token is still checked. Not used on the laptop.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]


def for_colab(app):
    session = {}

    async def wrapped(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        drop = (b"origin", b"sec-fetch-site", b"cookie", b"host", b"x-forwarded-for")
        headers = [h for h in scope["headers"] if h[0] not in drop] + [(b"host", b"localhost")]  # Colab let in only its own user
        if session:
            headers.append((b"cookie", session["cookie"]))

        async def keep(message):
            for name, value in message.get("headers", []):
                if name == b"set-cookie":
                    session["cookie"] = value.split(b";")[0]
            await send(message)
        await app({**scope, "headers": headers}, receive, keep)
    return wrapped


if __name__ == "__main__":
    import uvicorn
    from unmochon_live.api import create_app
    os.chdir(ROOT)
    uvicorn.run(for_colab(create_app()), host="127.0.0.1", port=8000, proxy_headers=False)
