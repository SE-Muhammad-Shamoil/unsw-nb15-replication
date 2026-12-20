#!/usr/bin/env python3
"""A fake capture agent for checking the Flowwatch UI without any privilege (build step S6).

It runs the REAL agent runtime (capture-agent/flowagent.py: control API on 127.0.0.1:5055, flow table, sender, dead-man
switch) but the "network interface" is a socketpair fed by a thread that replays a generated pcap. Nothing is
captured from this computer: no raw socket, no sudo. The status shows mode "replay" and the UI says so.

  python3 scripts/fake_agent.py                    # standby on :5055, generated scenario (benign browsing + a SYN scan + a UDP sweep)
  python3 scripts/fake_agent.py --make-pcap F      # only write the scenario pcap and exit
  python3 scripts/fake_agent.py --pcap F --speed 4 # replay your own classic pcap, 4x faster
  python3 scripts/fake_agent.py --fast             # demo pacing (3x, short timeouts)

The service must be running with live endpoints on (./start.sh --live, or LIVE_ENABLED=1) for the flows to appear.
"""
from __future__ import annotations

import argparse
import os
import random
import socket
import struct
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "capture-agent"))
import flowagent as fa  # noqa: E402

ME = "192.168.1.23"
SYN, ACK, FIN, PSH = fa.SYN, fa.ACK, fa.FIN, fa.PSH
SCENARIO_SECONDS = 40.0


def _ip(a: str) -> bytes:
    return bytes(int(x) for x in a.split("."))


def _eth_ip(proto: int, src: str, dst: str, l4: bytes, payload: int = 0) -> bytes:
    total = 20 + len(l4) + payload
    ip = struct.pack("!BBHHHBBH", 0x45, 0, total, 1, 0x4000, 64, proto, 0) + _ip(src) + _ip(dst)
    return (b"\xaa" * 6 + b"\xbb" * 6 + b"\x08\x00" + ip + l4 + b"\x00" * payload)[: fa.SNAPLEN]


def _tcp(src, sport, dst, dport, flags, seq=1000, payload=0):
    return _eth_ip(6, src, dst, struct.pack("!HHIIBBHHH", sport, dport, seq, 0, 5 << 4, flags, 65535, 0, 0), payload)


def _udp(src, sport, dst, dport, payload=0):
    return _eth_ip(17, src, dst, struct.pack("!HHHH", sport, dport, 8 + payload, 0), payload)


def scenario(seed: int = 7) -> list[tuple[float, bytes]]:
    """About 40 s of traffic: ordinary web, DNS and QUIC from this PC, then a SYN scan and a UDP sweep from a LAN host."""
    rnd = random.Random(seed)
    pk: list[tuple[float, bytes]] = []
    remotes = ["142.250.180.14", "151.101.1.69", "104.18.32.7", "13.107.42.14", "172.217.168.46"]
    sport = 40000
    for i in range(14):  # HTTPS page loads: handshake, a few data packets each way, FIN both ways
        t = 0.5 + i * 2.6 + rnd.random()
        dst, sport = remotes[i % len(remotes)], sport + 1
        rtt = 0.012 + rnd.random() * 0.02
        pk += [(t, _tcp(ME, sport, dst, 443, SYN, 100)), (t + rtt, _tcp(dst, 443, ME, sport, SYN | ACK, 500)),
               (t + rtt * 1.5, _tcp(ME, sport, dst, 443, ACK, 101))]
        seqc, seqs = 101, 501
        for k in range(rnd.randint(3, 9)):
            tk = t + 0.05 + k * (0.03 + rnd.random() * 0.05)
            n = rnd.randint(200, 1300)
            pk.append((tk, _tcp(dst, 443, ME, sport, PSH | ACK, seqs, n)))
            seqs += n
            if k % 2 == 0:
                pk.append((tk + 0.004, _tcp(ME, sport, dst, 443, ACK, seqc)))
        te = t + 0.6 + rnd.random()
        pk += [(te, _tcp(ME, sport, dst, 443, FIN | ACK, seqc)), (te + 0.01, _tcp(dst, 443, ME, sport, FIN | ACK, seqs)),
               (te + 0.02, _tcp(ME, sport, dst, 443, ACK, seqc + 1))]
    for i in range(10):  # DNS to the router
        t = 1.0 + i * 3.4
        pk += [(t, _udp(ME, 50000 + i, "192.168.1.1", 53, 32)), (t + 0.012, _udp("192.168.1.1", 53, ME, 50000 + i, 96))]
    for i in range(4):  # QUIC-like UDP/443 streams
        t = 4.0 + i * 8.0
        for k in range(30):
            pk.append((t + k * 0.02, _udp(ME, 55000 + i, remotes[i], 443, 1200)))
            if k % 2:
                pk.append((t + k * 0.02 + 0.005, _udp(remotes[i], 443, ME, 55000 + i, 1200)))
    scanner = "192.168.1.40"
    for p in range(1, 1025):  # SYN scan of the first 1024 ports, ~4 s; closed ports answer with RST
        t = 18.0 + p * 0.004
        pk.append((t, _tcp(scanner, 41000 + p % 50, ME, p, SYN, 7000 + p)))
        if p in (22, 80, 443):
            pk.append((t + 0.001, _tcp(ME, p, scanner, 41000 + p % 50, SYN | ACK, 9000)))
        elif p % 3 == 0:
            pk.append((t + 0.001, _tcp(ME, p, scanner, 41000 + p % 50, fa.RST | ACK, 0)))
    for p in range(1, 1025):  # then a UDP port sweep from the same host (the prototype model flags some of these)
        pk.append((24.0 + p * 0.004, _udp(scanner, 41000, ME, p, 400)))
    pk.sort(key=lambda x: x[0])
    return pk


class Replayer:
    """Plays frames into a socketpair at their recorded pace, looping, until the socket is closed."""

    def __init__(self, frames: list[tuple[float, bytes]], speed: float, period: float) -> None:
        self.frames, self.speed, self.period = frames, speed, period

    def open(self, name: str):
        rx, tx = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        rx.setblocking(False)
        threading.Thread(target=self._feed, args=(rx, tx), daemon=True, name="replay").start()
        return rx

    def _feed(self, rx: socket.socket, tx: socket.socket) -> None:
        origin = self.frames[0][0]
        while True:
            start = time.monotonic()
            for ts, buf in self.frames:
                delay = start + (ts - origin) / self.speed - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                try:
                    tx.send(buf)
                except OSError:  # the agent closed its end: capture stopped
                    tx.close()
                    return
            time.sleep(max(0.0, self.period / self.speed - (time.monotonic() - start)))


def main() -> int:
    ap = argparse.ArgumentParser(description="Fake Flowwatch capture agent: replays a pcap through the real agent runtime")
    ap.add_argument("--pcap", help="classic pcap to replay (default: the generated scenario)")
    ap.add_argument("--make-pcap", metavar="FILE", help="write the generated scenario and exit")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--fast", action="store_true", help="demo pacing: 3x speed and short idle timeouts, so scans show up within seconds")
    ap.add_argument("--port", type=int, default=fa.CONTROL_PORT)
    ap.add_argument("--server", default=fa.DEFAULT_SERVER)
    a = ap.parse_args()
    if a.make_pcap:
        fa.write_pcap(a.make_pcap, scenario())
        print(f"wrote {a.make_pcap}")
        return 0
    path = a.pcap
    if not path:
        path = os.path.join(tempfile.mkdtemp(prefix="fake-agent-"), "scenario.pcap")
        fa.write_pcap(path, scenario())
    frames = [(ts, data) for ts, _lt, data in fa.read_pcap(path)]
    if not frames:
        print("empty pcap", file=sys.stderr)
        return 2
    period = max(SCENARIO_SECONDS, frames[-1][0] - frames[0][0] + 5.0)
    fa.has_cap_net_raw = lambda *_: True  # the fake needs none; its status says mode "replay"
    if a.fast:
        a.speed = max(a.speed, 3.0)
    rep = Replayer(frames, a.speed, period)
    agent = fa.Agent(["fake0"], server_url=a.server, opener=rep.open, hatype_fn=lambda n: 1,
                     local_addrs_fn=lambda n: [ME], mode="replay",
                     params={"idle_timeout_s": 6.0, "halfopen_timeout_s": 3.0, "closed_grace_s": 1.0} if a.fast else None)
    print("FAKE AGENT: replays a recorded scenario through the real agent runtime. Nothing is captured from this computer.", file=sys.stderr)
    for sig in ("SIGINT", "SIGTERM"):
        import signal
        signal.signal(getattr(signal, sig), lambda *_: agent.quit_event.set())
    return agent.run(a.port)


if __name__ == "__main__":
    sys.exit(main())
