#!/usr/bin/env python3
"""Benign lab traffic: DNS queries to a local stub that answers every A query with 10.77.0.1. --role server/client.
No real resolver is ever contacted. No root."""
import socket
import struct
import time

import guard

PORT = 5353


def query(qid: int, name: str) -> bytes:
    q = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"
    return struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0) + q + struct.pack("!HH", 1, 1)


def answer(req: bytes) -> bytes:
    hdr = struct.pack("!HHHHHH", struct.unpack("!H", req[:2])[0], 0x8180, 1, 1, 0, 0)
    question = req[12:]
    rr = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + bytes([10, 77, 0, 1])
    return hdr + question + rr


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--role", choices=["server", "client"], required=True)
    ap.add_argument("--count", type=int, default=100)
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
                    data, peer = s.recvfrom(512)
                    if len(data) > 12:
                        s.sendto(answer(data), peer)
                except socket.timeout:
                    pass
        return guard.finish(a, [f"DNS stub on {dst}:{PORT} for {dur} s"], run, "server")
    def run():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if src:
            s.bind((src, 0))
        s.settimeout(1.0)
        for i in range(n):
            s.sendto(query(i, f"host{i % 7}.lab.test"), (dst, PORT))
            try:
                s.recvfrom(512)
            except socket.timeout:
                pass
            time.sleep(0.05)
    return guard.finish(a, [f"{n} DNS queries from {src or 'default'} to {dst}:{PORT}"], run, "client")


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
