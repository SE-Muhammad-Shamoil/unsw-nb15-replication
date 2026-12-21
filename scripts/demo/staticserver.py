"""Tiny static server for the built Flowwatch site (127.0.0.1 only), with SPA fallback.

The dist build carries <base href="/unsw-nb15-replication/">, which is the GitHub Pages
build: the app then uses its in-browser mocks (no PHP needed). We serve it under that prefix.
`extra` mounts more directories (for example the rendered paper pages) under other prefixes.
"""
from __future__ import annotations

import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PREFIX = "/unsw-nb15-replication/"


def make_handler(root: Path, extra: dict[str, Path]):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # silent
            pass

        def _send(self, f: Path):
            data = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(str(f))[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?", 1)[0].split("#", 1)[0]
            for pre, d in extra.items():
                if path.startswith(pre):
                    f = (d / path[len(pre):]).resolve()
                    if f.is_file() and d.resolve() in f.parents:
                        return self._send(f)
                    self.send_response(404)
                    self.end_headers()
                    return
            if not path.startswith(PREFIX):
                self.send_response(302)
                self.send_header("Location", PREFIX)
                self.end_headers()
                return
            rel = path[len(PREFIX):]
            f = (root / rel).resolve()
            if not rel or not f.is_file() or root.resolve() not in f.parents:
                f = root / "index.html"  # SPA fallback
            self._send(f)

    return H


def serve(root: Path, port: int = 8765, extra: dict[str, Path] | None = None) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(root, extra or {}))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
