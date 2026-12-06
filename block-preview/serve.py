#!/usr/bin/env python3
"""Serve the static block gallery on the LAN.

Only the files the page actually references are exposed; the build script,
README and ``.cache`` directory stay private.
"""
from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
ALLOWED = {
    "index.html",
    "style.css",
    "app.js",
    "data/jolicraft.js",
    "data/spooky.js",
    "lib/three.min.js",
    "lib/OrbitControls.js",
}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def allowed(self) -> bool:
        path = urlparse(self.path).path
        if path in ("", "/"):
            return True
        return path.lstrip("/") in ALLOWED

    def do_GET(self) -> None:
        if not self.allowed():
            self.send_error(404, "Not Found")
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        if not self.allowed():
            self.send_error(404, "Not Found")
            return
        super().do_HEAD()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Serving {ROOT} on http://{args.host}:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
