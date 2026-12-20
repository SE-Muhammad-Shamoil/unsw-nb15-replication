#!/usr/bin/env python3
"""Flowwatch capture agent, exporter core (S2): header parser, pcap reader, flow table, features.

Stdlib only (Python 3.12+ and 3.14). Metadata only: only network- and transport-layer headers inside the first
96 bytes of a packet are read; payload bytes are never parsed, copied or stored. This file contains NO capture
runtime yet (no sockets, no threads, no network I/O): the AF_PACKET reader, sender and control API are build step S5.
Offline use:  python3 capture-agent/flowagent.py --pcap FILE [--dry-run]   (prints JSON lines, sends nothing)

Feature semantics follow docs/handoff/03_live_capture_DECISION.md sections 1.2 and 4.3.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import struct
import sys
from typing import Iterable, Iterator, NamedTuple

VERSION = "0.1.0"
SNAPLEN = 96
SELF_PORTS = frozenset({8080, 5055, 5000, 4200})

DEFAULT_PARAMS = {
    "active_timeout_s": 60.0,
    "idle_timeout_s": 30.0,
    "halfopen_timeout_s": 10.0,
    "closed_grace_s": 2.0,
    "ct_window": 100,
    "snaplen": SNAPLEN,
    "max_flows": 20000,
}

FIN, SYN, RST, PSH, ACK = 0x01, 0x02, 0x04, 0x08, 0x10
PROTO_NAMES = {1: "icmp", 2: "igmp", 6: "tcp", 17: "udp", 47: "gre", 50: "esp", 51: "ah", 89: "ospf", 132: "sctp"}
LINK_ETHERNET, LINK_RAW, LINK_SLL = 1, 101, 113
FEATURE_NAMES = [
    "dur", "proto", "state", "spkts", "dpkts", "sbytes", "dbytes", "rate", "sload", "dload", "sloss", "dloss",
    "sinpkt", "dinpkt", "sjit", "djit", "tcprtt", "synack", "ackdat", "smean", "dmean",
    "ct_dst_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm", "ct_dst_src_ltm", "ct_src_ltm", "is_sm_ips_ports",
]


# ---------------------------------------------------------------------------------------------------- parsing
class Pkt(NamedTuple):
    ts: float
    src: str
    dst: str
    proto: int
    sport: int
    dport: int
    ip_len: int      # IPv4 total length (IP-layer bytes, what UNSW sbytes sums)
    flags: int       # TCP flags, else 0
    seq: int         # TCP sequence number, else 0
    payload_len: int  # TCP payload length derived from header lengths (for retransmission logic only)


def _ip4(b: bytes) -> str:
    return f"{b[0]}.{b[1]}.{b[2]}.{b[3]}"


def parse_packet(buf: bytes, ts: float, linktype: int = LINK_ETHERNET, stats: dict | None = None) -> Pkt | None:
    """Parse one captured packet (possibly snap-truncated). Returns None for non-IPv4 or malformed packets."""
    st = stats if stats is not None else {}

    def bump(k: str) -> None:
        st[k] = st.get(k, 0) + 1

    off = 0
    if linktype == LINK_ETHERNET:
        if len(buf) < 14:
            bump("parse_errors")
            return None
        etype = struct.unpack_from("!H", buf, 12)[0]
        off = 14
        while etype in (0x8100, 0x88A8) and len(buf) >= off + 4:  # VLAN tags
            etype = struct.unpack_from("!H", buf, off + 2)[0]
            off += 4
    elif linktype == LINK_SLL:
        if len(buf) < 16:
            bump("parse_errors")
            return None
        etype = struct.unpack_from("!H", buf, 14)[0]
        off = 16
    elif linktype == LINK_RAW:
        etype = 0x0800 if buf and buf[0] >> 4 == 4 else (0x86DD if buf and buf[0] >> 4 == 6 else 0)
    else:
        bump("parse_errors")
        return None
    if etype == 0x86DD:
        bump("ipv6_pkts_skipped")
        return None
    if etype != 0x0800:
        bump("non_ip_skipped")
        return None
    if len(buf) < off + 20 or buf[off] >> 4 != 4:
        bump("parse_errors")
        return None
    ihl = (buf[off] & 0x0F) * 4
    if ihl < 20:
        bump("parse_errors")
        return None
    ip_len = struct.unpack_from("!H", buf, off + 2)[0]
    frag = struct.unpack_from("!H", buf, off + 6)[0]
    proto = buf[off + 9]
    src, dst = _ip4(buf[off + 12:off + 16]), _ip4(buf[off + 16:off + 20])
    l4 = off + ihl
    sport = dport = flags = seq = 0
    payload = 0
    if (frag & 0x1FFF) == 0:  # first fragment or unfragmented: L4 header is present
        if proto == 6 and len(buf) >= l4 + 14:
            sport, dport, seq = struct.unpack_from("!HHI", buf, l4)
            doff = (buf[l4 + 12] >> 4) * 4
            flags = buf[l4 + 13]
            payload = max(0, ip_len - ihl - doff)
        elif proto == 17 and len(buf) >= l4 + 8:
            sport, dport = struct.unpack_from("!HH", buf, l4)
        elif proto == 6 or proto == 17:
            bump("parse_errors")
            return None
    return Pkt(ts, src, dst, proto, sport, dport, ip_len, flags, seq, payload)


def read_pcap(path: str) -> Iterator[tuple[float, int, bytes]]:
    """Yield (timestamp, linktype, bytes) from a classic pcap file (either endianness, micro/nanosecond)."""
    with open(path, "rb") as fh:
        head = fh.read(24)
        if len(head) < 24:
            raise ValueError("not a pcap file (too short)")
        magic = head[:4]
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            end, nano = "<", magic == b"\x4d\x3c\xb2\xa1"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            end, nano = ">", magic == b"\xa1\xb2\x3c\x4d"
        else:
            raise ValueError("not a classic pcap file")
        linktype = struct.unpack(end + "I", head[20:24])[0]
        div = 1e9 if nano else 1e6
        while True:
            rh = fh.read(16)
            if len(rh) < 16:
                return
            sec, frac, incl, _orig = struct.unpack(end + "IIII", rh)
            data = fh.read(incl)
            if len(data) < incl:
                return
            yield sec + frac / div, linktype, data


def write_pcap(path: str, packets: Iterable[tuple[float, bytes]], linktype: int = LINK_ETHERNET) -> None:
    """Write a classic little-endian microsecond pcap (used by tests and by lab tooling for synthetic traffic)."""
    with open(path, "wb") as fh:
        fh.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, linktype))
        for ts, data in packets:
            sec = int(ts)
            fh.write(struct.pack("<IIII", sec, int(round((ts - sec) * 1e6)), len(data), len(data)))
            fh.write(data)


# ---------------------------------------------------------------------------------------------------- flows
class _Dir:
    __slots__ = ("pkts", "bytes", "first", "last", "iat_n", "iat_mean", "iat_m2", "flags", "nxt", "retrans")

    def __init__(self) -> None:
        self.pkts = 0
        self.bytes = 0
        self.first = 0.0
        self.last = 0.0
        self.iat_n = 0
        self.iat_mean = 0.0
        self.iat_m2 = 0.0
        self.flags = 0
        self.nxt: int | None = None
        self.retrans = 0

    def add(self, p: Pkt) -> None:
        if self.pkts == 0:
            self.first = p.ts
        else:
            d = (p.ts - self.last) * 1000.0  # ms
            self.iat_n += 1
            delta = d - self.iat_mean
            self.iat_mean += delta / self.iat_n
            self.iat_m2 += delta * (d - self.iat_mean)
        self.last = p.ts
        self.pkts += 1
        self.bytes += p.ip_len
        if p.proto == 6:
            self.flags |= p.flags
            seqlen = p.payload_len + (1 if p.flags & SYN else 0) + (1 if p.flags & FIN else 0)
            if seqlen > 0:
                end = (p.seq + seqlen) & 0xFFFFFFFF
                if self.nxt is not None:
                    diff = (end - self.nxt) & 0xFFFFFFFF
                    if diff == 0 or diff >= 0x80000000:
                        self.retrans += 1
                        return
                self.nxt = end

    def jitter_ms(self) -> float:
        return math.sqrt(self.iat_m2 / self.iat_n) if self.iat_n > 0 else 0.0


class Flow:
    __slots__ = ("key", "init", "resp", "proto", "isport", "d", "first", "last", "partial", "cont", "syn_ts",
                 "synack_ts", "ack_ts", "rst", "closed_at", "sport0", "dport0")

    def __init__(self, key: tuple, p: Pkt, cont: bool = False) -> None:
        self.key = key
        self.init, self.resp = p.src, p.dst
        self.sport0, self.dport0 = p.sport, p.dport
        self.proto = p.proto
        self.d = (_Dir(), _Dir())
        self.first: float | None = None
        self.last = p.ts
        self.cont = cont
        self.partial = p.proto == 6 and not cont and not (p.flags & SYN and not p.flags & ACK)
        self.syn_ts: float | None = None
        self.synack_ts: float | None = None
        self.ack_ts: float | None = None
        self.rst = False
        self.closed_at: float | None = None

    def reset_for_continuation(self) -> None:
        self.d = (_Dir(), _Dir())
        self.first = None
        self.cont = True
        self.partial = False
        self.syn_ts = self.synack_ts = self.ack_ts = None
        self.rst = False
        self.closed_at = None

    def add(self, p: Pkt) -> None:
        side = 0 if (p.src == self.init and p.sport == self.sport0) else 1
        if self.first is None:
            self.first = p.ts
        self.last = p.ts
        self.d[side].add(p)
        if p.proto == 6:
            f = p.flags
            if side == 0 and f & SYN and not f & ACK and self.syn_ts is None:
                self.syn_ts = p.ts
            elif side == 1 and f & SYN and f & ACK and self.synack_ts is None and self.syn_ts is not None:
                self.synack_ts = p.ts
            elif side == 0 and f & ACK and not f & SYN and self.ack_ts is None and self.synack_ts is not None:
                self.ack_ts = p.ts
            if f & RST:
                self.rst = True
            if self.closed_at is None and (self.rst or (self.d[0].flags & FIN and self.d[1].flags & FIN)):
                self.closed_at = p.ts

    # -------------------------------------------------------------------------------- derived values
    def state(self) -> str:
        s, r = self.d
        if self.proto == 6:
            if self.rst:
                return "RST"
            if s.flags & FIN and r.flags & FIN:
                return "FIN"
            if s.flags & FIN or r.flags & FIN:
                return "CLO"
            if r.pkts == 0:
                return "REQ"
            return "CON"
        return "CON" if r.pkts > 0 else "INT"

    def features(self, ct: dict) -> dict:
        s, r = self.d
        assert self.first is not None
        dur = min(max(self.last - self.first, 0.0), 60.0)
        spk, dpk = s.pkts, r.pkts
        synack = (self.synack_ts - self.syn_ts) if (self.synack_ts is not None and self.syn_ts is not None) else 0.0
        ackdat = (self.ack_ts - self.synack_ts) if (self.ack_ts is not None and self.synack_ts is not None) else 0.0
        return {
            "dur": dur,
            "proto": PROTO_NAMES.get(self.proto, str(self.proto)),
            "state": self.state(),
            "spkts": spk, "dpkts": dpk, "sbytes": s.bytes, "dbytes": r.bytes,
            "rate": (spk + dpk - 1) / dur if dur > 0 else 0.0,
            "sload": s.bytes * 8 / dur if dur > 0 else 0.0,
            "dload": r.bytes * 8 / dur if dur > 0 else 0.0,
            "sloss": s.retrans, "dloss": r.retrans,
            "sinpkt": (s.last - s.first) * 1000.0 / (spk - 1) if spk > 1 else 0.0,
            "dinpkt": (r.last - r.first) * 1000.0 / (dpk - 1) if dpk > 1 else 0.0,
            "sjit": s.jitter_ms(), "djit": r.jitter_ms(),
            "tcprtt": synack + ackdat, "synack": synack, "ackdat": ackdat,
            "smean": int(round(s.bytes / spk)) if spk else 0,
            "dmean": int(round(r.bytes / dpk)) if dpk else 0,
            "ct_dst_ltm": ct["ct_dst_ltm"], "ct_src_dport_ltm": ct["ct_src_dport_ltm"],
            "ct_dst_sport_ltm": ct["ct_dst_sport_ltm"], "ct_dst_src_ltm": ct["ct_dst_src_ltm"],
            "ct_src_ltm": ct["ct_src_ltm"],
            "is_sm_ips_ports": int(self.init == self.resp and self.sport0 == self.dport0),
        }


def canonical_key(p: Pkt) -> tuple:
    a, b = (p.src, p.sport), (p.dst, p.dport)
    return (p.proto,) + ((a, b) if a <= b else (b, a))


def is_self_traffic(p: Pkt) -> bool:
    """Loopback packets of Flowwatch's own services (gateway, control API, Flask, UI) are never measured."""
    return (p.src.startswith("127.") and p.dst.startswith("127.")) and (p.sport in SELF_PORTS or p.dport in SELF_PORTS)


class FlowTable:
    """Flow table with Argus-like status records. Feed packets with `process`, call `sweep(now)` periodically,
    `flush()` at the end. Finished records are returned as lists of dicts (the `flowwatch.flows/1` flow shape)."""

    def __init__(self, params: dict | None = None, local_addrs: Iterable[str] = ()) -> None:
        self.params = {**DEFAULT_PARAMS, **(params or {})}
        self.local = set(local_addrs)
        self.flows: "collections.OrderedDict[tuple, Flow]" = collections.OrderedDict()
        self.ct: collections.deque = collections.deque(maxlen=int(self.params["ct_window"]))
        self.stats = {"pkts_seen": 0, "self_skipped": 0, "partial_flows": 0, "flows_evicted": 0,
                      "ipv6_pkts_skipped": 0, "non_ip_skipped": 0, "parse_errors": 0}
        self._next_id = 1

    # ------------------------------------------------------------------------------------ ingest
    def process_raw(self, buf: bytes, ts: float, linktype: int = LINK_ETHERNET) -> list[dict]:
        self.stats["pkts_seen"] += 1
        p = parse_packet(buf, ts, linktype, self.stats)
        return self.process(p) if p is not None else []

    def process(self, p: Pkt) -> list[dict]:
        out: list[dict] = []
        if is_self_traffic(p):
            self.stats["self_skipped"] += 1
            return out
        key = canonical_key(p)
        fl = self.flows.get(key)
        P = self.params
        if fl is not None:
            if fl.closed_at is not None and p.proto == 6 and p.flags & SYN and not p.flags & ACK:
                out += self._emit(fl, "rst" if fl.rst else "fin")  # port reuse: finish the old flow first
                fl = None
            elif fl.first is not None and p.ts - fl.first >= P["active_timeout_s"]:
                out += self._emit(fl, "active", keep=True)
        if fl is None:
            fl = Flow(key, p)
            self.flows[key] = fl
            if fl.partial:
                self.stats["partial_flows"] += 1
            while len(self.flows) > P["max_flows"]:
                _, victim = self.flows.popitem(last=False)
                self.stats["flows_evicted"] += 1
                out += self._emit(victim, "flush", keep=False, registered=False)
        fl.add(p)
        self.flows.move_to_end(key)
        return out

    # ------------------------------------------------------------------------------------ timers
    def sweep(self, now: float) -> list[dict]:
        out: list[dict] = []
        P = self.params
        for key, fl in list(self.flows.items()):
            if fl.first is None:  # continuation shell with no packets since the last record
                if now - fl.last >= P["idle_timeout_s"]:
                    del self.flows[key]
                continue
            if fl.closed_at is not None and now - fl.closed_at >= P["closed_grace_s"]:
                out += self._emit(fl, "rst" if fl.rst else "fin", keep=False)
            elif fl.proto == 6 and fl.syn_ts is not None and fl.d[1].pkts == 0 and now - fl.first >= P["halfopen_timeout_s"]:
                out += self._emit(fl, "halfopen", keep=False)
            elif now - fl.last >= P["idle_timeout_s"]:
                out += self._emit(fl, "idle", keep=False)
            elif now - fl.first >= P["active_timeout_s"]:
                out += self._emit(fl, "active", keep=True)
        return out

    def flush(self) -> list[dict]:
        out: list[dict] = []
        for key, fl in list(self.flows.items()):
            if fl.first is not None:
                out += self._emit(fl, "flush", keep=False)
        self.flows.clear()
        return out

    def stats_snapshot(self) -> dict:
        s = dict(self.stats)
        s["flows_active"] = len(self.flows)
        return s

    # ------------------------------------------------------------------------------------ records
    def _direction(self, a: str, b: str) -> str:
        la, lb = a in self.local or a.startswith("127."), b in self.local or b.startswith("127.")
        if la and lb:
            return "local"
        if lb and not la:
            return "in"
        return "out"

    def _emit(self, fl: Flow, reason: str, keep: bool = False, registered: bool = True) -> list[dict]:
        """Turn a flow into a record. keep=True: active-timeout split, the flow lives on as a continuation."""
        if registered and not keep:
            self.flows.pop(fl.key, None)
        if fl.partial or fl.first is None:
            if keep:
                fl.reset_for_continuation()
            return []
        entry = (fl.init, fl.resp, fl.sport0, fl.dport0)
        self.ct.append(entry)
        c = {"ct_dst_ltm": 0, "ct_src_dport_ltm": 0, "ct_dst_sport_ltm": 0, "ct_dst_src_ltm": 0, "ct_src_ltm": 0}
        for s, d, sp, dp in self.ct:
            if d == fl.resp:
                c["ct_dst_ltm"] += 1
                if sp == fl.sport0:
                    c["ct_dst_sport_ltm"] += 1
            if s == fl.init:
                c["ct_src_ltm"] += 1
                if dp == fl.dport0:
                    c["ct_src_dport_ltm"] += 1
                if d == fl.resp:
                    c["ct_dst_src_ltm"] += 1
        rec = {
            "id": self._next_id,
            "start": fl.first, "end": fl.last, "end_reason": reason,
            "src": fl.init, "dst": fl.resp, "sport": fl.sport0, "dport": fl.dport0,
            "direction": self._direction(fl.init, fl.resp),
            "features": fl.features(c),
        }
        self._next_id += 1
        if keep:
            fl.reset_for_continuation()
        return [rec]


# ---------------------------------------------------------------------------------------------------- offline
def process_pcap(path: str, params: dict | None = None, local_addrs: Iterable[str] = ()) -> tuple[list[dict], dict]:
    """Run a classic pcap through a fresh flow table; returns (records ordered by end time, stats)."""
    table = FlowTable(params, local_addrs)
    recs: list[dict] = []
    last_sweep = None
    for ts, lt, data in read_pcap(path):
        if last_sweep is None or ts - last_sweep >= 1.0:  # housekeeper tick, as the live agent will run it
            recs += table.sweep(ts)
            last_sweep = ts
        recs += table.process_raw(data, ts, lt)
    recs += table.flush()
    recs.sort(key=lambda r: (r["end"], r["id"]))
    return recs, table.stats_snapshot()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Flowwatch capture agent (exporter core; offline mode only in this build)")
    ap.add_argument("--pcap", help="read a classic pcap file (no privileges needed)")
    ap.add_argument("--dry-run", action="store_true", help="print JSON lines, send nothing (the only offline output)")
    ap.add_argument("--local", default="", help="comma separated addresses of this host (direction label)")
    ap.add_argument("--iface", help="live capture: not implemented in this build (step S5)")
    a = ap.parse_args(argv)
    if a.iface:
        print("live capture is not implemented in this build (S5); use --pcap FILE --dry-run", file=sys.stderr)
        return 2
    if not a.pcap:
        ap.error("--pcap FILE is required")
    recs, stats = process_pcap(a.pcap, local_addrs=[x for x in a.local.split(",") if x])
    for r in recs:
        print(json.dumps(r, separators=(",", ":")))
    print(json.dumps({"stats": stats}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
