#!/usr/bin/env python3
"""Benign lab traffic: HTTP GET loop. --role server (host side, bound to the lab address) / client (in the namespace,
source 10.77.0.3). Needs no root. Dry run by default."""
import http.client
import http.server
import threading
import time

import guard

PORT = 8765


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"flowlab ok\n" * 40
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--role", choices=["server", "client"], required=True)
    ap.add_argument("--requests", type=int, default=200)
    ap.add_argument("--duration", type=int, default=60, help="server lifetime in seconds")
    a = ap.parse_args()
    n, dur = guard.check_count(a.requests, guard.MAX_REQUESTS, "requests"), guard.check_duration(a.duration)
    src, dst = guard.endpoints(a.mode, "server" if a.role == "server" else "client")
    if a.role == "server":
        plan = [f"HTTP server on {dst}:{PORT} for {dur} s"]
        def run():
            srv = http.server.ThreadingHTTPServer((dst, PORT), Handler)
            threading.Timer(dur, srv.shutdown).start()
            srv.serve_forever()
        return guard.finish(a, plan, run, "server")
    plan = [f"{n} HTTP GETs from {src or 'default'} to {dst}:{PORT}, 0.1 s apart"]
    def run():
        for _ in range(n):
            conn = http.client.HTTPConnection(dst, PORT, timeout=3, source_address=(src, 0) if src else None)
            conn.request("GET", "/")
            conn.getresponse().read()
            conn.close()
            time.sleep(0.1)
    return guard.finish(a, plan, run, "client")


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
