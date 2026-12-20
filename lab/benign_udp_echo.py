#!/usr/bin/env python3
"""Benign lab traffic: UDP echo. --role server (host side) / client (in the namespace, source 10.77.0.3). No root."""
import socket
import time

import guard

PORT = 7007


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--role", choices=["server", "client"], required=True)
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--duration", type=int, default=60)
    a = ap.parse_args()
    n, dur = guard.check_count(a.count, guard.MAX_REQUESTS, "count"), guard.check_duration(a.duration)
    src, dst = guard.endpoints(a.mode, "server" if a.role == "server" else "client")
    if a.role == "server":
        def run():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind((dst, PORT))
            s.settimeout(1.0)
            end = time.time() + dur
            while time.time() < end:
                try:
                    data, peer = s.recvfrom(2048)
                    s.sendto(data, peer)
                except socket.timeout:
                    pass
        return guard.finish(a, [f"UDP echo server on {dst}:{PORT} for {dur} s"], run, "server")
    def run():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if src:
            s.bind((src, 0))
        s.settimeout(1.0)
        for i in range(n):
            s.sendto(b"echo %d" % i + b"x" * 40, (dst, PORT))
            try:
                s.recvfrom(2048)
            except socket.timeout:
                pass
            time.sleep(0.05)
    return guard.finish(a, [f"{n} UDP echoes from {src or 'default'} to {dst}:{PORT}"], run, "client")


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
