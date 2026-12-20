#!/usr/bin/env python3
"""Flowwatch capture agent, exporter core (S2): header parser, pcap reader, flow table, features.

Stdlib only (Python 3.12+ and 3.14). Metadata only: only network- and transport-layer headers inside the first
96 bytes of a packet are read; payload bytes are never parsed, copied or stored.
Sections: parsing, pcap, flows (the exporter core, S2), then the runtime (S5): AF_PACKET reader with a kernel BPF filter,
housekeeper, sender, localhost control API, dead-man switch. Nothing runs at import time; no socket is opened until
the user accepts in the browser (standby mode opens only the control port on 127.0.0.1).
Offline use:  python3 capture-agent/flowagent.py --pcap FILE --dry-run     (prints JSON lines, sends nothing)
              python3 capture-agent/flowagent.py --pcap FILE --server URL  (replays a pcap to a local server, no privileges)
Live use:     scripts/live-agent.sh   (starts in standby; capture starts only on POST /start from the UI)

Feature semantics follow docs/handoff/03_live_capture_DECISION.md sections 1.2 and 4.3.
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import json
import math
import os
import re
import select
import signal
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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


# ---------------------------------------------------------------------------------------------------- runtime (S5)
# The 21 features the shipped Live model expects (ml-service/model/live_model.json "features"). The server rejects any
# other set, so the sender filters records to exactly these names. Change together with the model.
CORE_FEATURES = [
    "dur", "proto", "state", "spkts", "dpkts", "sbytes", "dbytes", "rate", "sinpkt", "dinpkt", "tcprtt", "synack",
    "ackdat", "smean", "dmean", "ct_dst_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm", "ct_dst_src_ltm", "ct_src_ltm",
    "is_sm_ips_ports",
]
SCHEMA = "flowwatch.flows/1"
CONTROL_PORT = 5055
DEFAULT_SERVER = "http://127.0.0.1:8080/ingest/live"
UI_ORIGINS = ("http://localhost:4200", "http://127.0.0.1:4200")
DEADMAN_S = 60.0
QUEUE_MAX = 5000
BATCH_MAX = 500
BATCH_BYTES = 900_000          # the service refuses bodies over 1 MB
PKT_CEILING = 5000             # packets per second processed; beyond it packets are dropped and counted
FORBIDDEN_IFACE = re.compile(r"^(docker|br-|virbr)")
SO_ATTACH_FILTER = 26
ETH_P_ALL = 3
PACKET_OUTGOING = 4
HATYPE_OK = (1, 772)           # Ethernet, loopback
SAFETY_TEXT = ("Reads only the first 96 bytes of IPv4 packets (headers). Never reads, stores or sends packet contents. "
               "Records go only to this computer. Nothing is written to disk.")


class AgentError(Exception):
    def __init__(self, status: int, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.status, self.code, self.detail = status, code, detail


def bpf_program(snaplen: int = SNAPLEN) -> list[tuple[int, int, int, int]]:
    """Classic BPF, run by the kernel before a packet is copied to user space:
       ldh [12]; jeq #0x0800 -> accept IPv4 truncated to `snaplen`; anything else truncated to 14 bytes (the Ethernet
       header only), which is enough to count IPv6 and non-IP frames without ever seeing their contents."""
    return [(0x28, 0, 0, 12), (0x15, 0, 1, 0x0800), (0x06, 0, 0, snaplen), (0x06, 0, 0, 14)]


class _SockFilter(ctypes.Structure):
    _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte), ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint)]


class _SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(_SockFilter))]


def attach_filter(sock: "socket.socket", snaplen: int = SNAPLEN) -> None:
    prog = bpf_program(snaplen)
    arr = (_SockFilter * len(prog))(*[_SockFilter(*ins) for ins in prog])
    fprog = _SockFprog(len(prog), arr)
    sock.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, ctypes.string_at(ctypes.addressof(fprog), ctypes.sizeof(fprog)))


def open_packet_socket(iface: str) -> "socket.socket":
    """The only place a raw socket is created. Needs CAP_NET_RAW. The BPF filter is attached BEFORE bind, so not a single
    unfiltered packet is ever queued for this socket."""
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, 0)  # protocol 0: receives nothing until bind
    try:
        attach_filter(s)
        s.bind((iface, ETH_P_ALL))
        s.setblocking(False)
    except BaseException:
        s.close()
        raise
    return s


def list_ifaces() -> list[str]:
    return [n for _, n in socket.if_nameindex()]


def default_route_iface(path: str = "/proc/net/route") -> str | None:
    best = None
    try:
        with open(path) as fh:
            next(fh, None)
            for line in fh:
                f = line.split()
                if len(f) >= 11 and f[1] == "00000000" and int(f[3], 16) & 2:
                    metric = int(f[6])
                    if best is None or metric < best[0]:
                        best = (metric, f[0])
    except OSError:
        return None
    return best[1] if best else None


def iface_hatype(name: str) -> int:
    try:
        with open(f"/sys/class/net/{name}/type") as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return -1


def iface_ipv4(name: str) -> list[str]:
    """Primary IPv4 address of an interface (SIOCGIFADDR on a throw-away datagram socket; sends nothing)."""
    import fcntl
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        r = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name.encode()[:15]))
        return [socket.inet_ntoa(r[20:24])]
    except OSError:
        return []
    finally:
        s.close()


def has_cap_net_raw(path: str = "/proc/self/status") -> bool:
    try:
        with open(path) as fh:
            for line in fh:
                if line.startswith("CapEff:"):
                    return bool(int(line.split()[1], 16) & (1 << 13))
    except (OSError, ValueError):
        pass
    return False


def rss_mb() -> float:
    try:
        with open("/proc/self/statm") as fh:
            return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576
    except (OSError, ValueError, IndexError):
        return 0.0


class Agent:
    """Capture runtime: standby until start(); then capture thread -> flow table -> bounded queue -> sender."""

    def __init__(self, allowed_ifaces: list[str], *, server_url: str = DEFAULT_SERVER, dry_run: bool = False,
                 opener=open_packet_socket, local_addrs_fn=iface_ipv4, hatype_fn=iface_hatype, mode: str = "live",
                 wall=time.time, mono=time.monotonic, params: dict | None = None, deadman_s: float = DEADMAN_S,
                 out=None, log=None, feature_names: list[str] | None = None, post=None) -> None:
        self.allowed = list(allowed_ifaces)
        self.server_url = server_url
        self.dry_run = dry_run
        self.opener, self.local_addrs_fn, self.hatype_fn = opener, local_addrs_fn, hatype_fn
        self.mode = mode
        self.wall, self.mono = wall, mono
        self.params = {**DEFAULT_PARAMS, **(params or {})}
        self.deadman_s = deadman_s
        self.out = out if out is not None else sys.stdout
        self.log = log or (lambda m: print(time.strftime("%H:%M:%S ") + m, file=sys.stderr, flush=True))
        self.feature_names = feature_names or CORE_FEATURES
        self._post_fn = post or self._http_post
        self.lock = threading.RLock()
        self.quit_event = threading.Event()
        self._url_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never use env proxies
        self._reset_state()
        self.cpu_pct = 0.0
        self._cpu_last = (time.process_time(), self.mono())
        self._local_refresh = 0.0

    # ------------------------------------------------------------------------------------------ state
    def _reset_state(self) -> None:
        self.capturing = False
        self.table: FlowTable | None = None
        self.socks: dict = {}
        self.thread: threading.Thread | None = None
        self.stop_evt: threading.Event | None = None
        self.active_ifaces: list[str] = []
        self.session: str | None = None
        self.started: float | None = None
        self.queue: collections.deque = collections.deque()
        self.queue_dropped = 0
        self.pkts_dropped = 0
        self.sent = 0
        self.send_errors = 0
        self.send_rejected = 0
        self.seq = 0
        self.fail_streak = 0
        self.server_ok: bool | None = None
        self.last_error = ""
        self.last_poll = self.mono()
        self.last_stop_reason = ""
        self._win_start = 0.0
        self._win_count = 0
        self._last_table_stats: dict = {}

    @property
    def default_iface(self) -> str | None:
        return self.allowed[0] if self.allowed else None

    def poll(self) -> None:
        """The UI asked for /status: it is alive (dead-man switch)."""
        self.last_poll = self.mono()

    def stats_block(self) -> dict:
        with self.lock:
            t = self.table.stats_snapshot() if self.table is not None else self._last_table_stats
            return {
                "pkts_seen": t.get("pkts_seen", 0) + self.pkts_dropped, "pkts_dropped": self.pkts_dropped,
                "flows_active": t.get("flows_active", 0), "flows_evicted": t.get("flows_evicted", 0),
                "partial_flows": t.get("partial_flows", 0), "ipv6_pkts_skipped": t.get("ipv6_pkts_skipped", 0),
                "non_ip_skipped": t.get("non_ip_skipped", 0), "queue_dropped": self.queue_dropped,
                "cpu_pct": round(self.cpu_pct, 2), "rss_mb": round(rss_mb(), 1),
                "self_skipped": t.get("self_skipped", 0), "parse_errors": t.get("parse_errors", 0),
            }

    def status(self) -> dict:
        with self.lock:
            return {
                "agent": "flowwatch-capture-agent", "version": VERSION,
                "state": "capturing" if self.capturing else "standby", "capturing": self.capturing,
                "ifaces": list(self.active_ifaces), "ifaces_available": list(self.allowed),
                "default_iface": self.default_iface, "session": self.session, "started": self.started,
                "mode": self.mode, "dry_run": self.dry_run, "server_url": self.server_url, "server_ok": self.server_ok,
                "last_error": self.last_error, "stopped_reason": self.last_stop_reason,
                "deadman_s": self.deadman_s, "poll_age_s": round(self.mono() - self.last_poll, 2),
                "privileges": {"cap_net_raw": has_cap_net_raw(), "euid": os.geteuid()},
                "snaplen": SNAPLEN, "sent": self.sent, "queue": len(self.queue),
                "stats": self.stats_block(), "features": list(self.feature_names), "safety": SAFETY_TEXT,
            }

    # ------------------------------------------------------------------------------------------ start / stop
    def start(self, ifaces: list[str] | None = None) -> dict:
        with self.lock:
            if self.capturing:
                raise AgentError(409, "already_capturing")
            names = list(ifaces) if ifaces else ([self.default_iface] if self.default_iface else [])
            if not names:
                raise AgentError(400, "no_interface", "no capture interface is configured")
            for n in names:
                if n not in self.allowed:
                    raise AgentError(400, "iface_not_allowed", f"{n} is not one of {self.allowed}")
                if self.hatype_fn(n) not in HATYPE_OK:
                    raise AgentError(400, "unsupported_link", f"{n} is not an Ethernet-like interface")
            socks: dict = {}
            try:
                for n in names:
                    socks[self.opener(n)] = n
            except PermissionError as e:
                self._close_all(socks)
                raise AgentError(403, "missing_cap_net_raw", "the agent was not started with CAP_NET_RAW (use scripts/live-agent.sh)") from e
            except OSError as e:
                self._close_all(socks)
                raise AgentError(500, "capture_failed", str(e)) from e
            local: list[str] = []
            for n in names:
                local += self.local_addrs_fn(n)
            self.table = FlowTable(self.params, local)
            self._last_table_stats = {}
            self.queue.clear()
            self.queue_dropped = self.pkts_dropped = self.sent = self.send_errors = self.send_rejected = 0
            self.seq = self.fail_streak = 0
            self.server_ok, self.last_error, self.last_stop_reason = None, "", ""
            self.socks, self.active_ifaces = socks, names
            self.session, self.started = str(uuid.uuid4()), self.wall()
            self.last_poll = self.mono()
            self._local_refresh = self.mono()
            self.capturing = True
            self.stop_evt = threading.Event()
            self.thread = threading.Thread(target=self._capture_loop, args=(dict(socks), self.stop_evt), name="capture", daemon=True)
            self.thread.start()
        self.log(f"capture STARTED on {', '.join(names)} (headers only, nothing is written to disk)")
        return self.status()

    @staticmethod
    def _close_all(socks) -> None:
        for s in list(socks):
            try:
                s.close()
            except OSError:
                pass

    def stop(self, reason: str = "user") -> bool:
        with self.lock:
            if not self.capturing:
                return False
            self.capturing = False
            evt, th, socks = self.stop_evt, self.thread, self.socks
        if evt is not None:
            evt.set()
        if th is not None and th is not threading.current_thread():
            th.join(2.0)
        self._close_all(socks)
        with self.lock:
            if self.table is not None:
                self._enqueue(self.table.flush())
        self.drain()  # best effort: send what is left once, then forget everything
        with self.lock:
            if self.table is not None:
                self._last_table_stats = self.table.stats_snapshot()
                self._last_table_stats["flows_active"] = 0
            self.table = None
            self.queue.clear()
            self.socks, self.active_ifaces, self.thread, self.stop_evt = {}, [], None, None
            self.last_stop_reason = reason
        self.log(f"capture STOPPED ({reason}); sockets closed, tables cleared")
        return True

    # ------------------------------------------------------------------------------------------ capture thread
    def _capture_loop(self, socks: dict, evt: threading.Event) -> None:
        while not evt.is_set():
            try:
                ready, _, _ = select.select(list(socks), [], [], 0.25)
            except (OSError, ValueError):
                break
            for s in ready:
                for _ in range(256):  # drain a burst before going back to select
                    try:
                        buf, addr = s.recvfrom(2048)
                    except (BlockingIOError, InterruptedError):
                        break
                    except OSError:
                        return
                    self.on_frame(buf, addr, socks[s])

    def on_frame(self, buf: bytes, addr, iface: str) -> None:
        pkttype = addr[2] if isinstance(addr, tuple) and len(addr) > 2 else 0
        if iface == "lo" and pkttype == PACKET_OUTGOING:  # loopback delivers every packet twice
            return
        now = self.mono()
        if now - self._win_start >= 1.0:
            self._win_start, self._win_count = now, 0
        self._win_count += 1
        if self._win_count > PKT_CEILING:
            with self.lock:
                self.pkts_dropped += 1
            return
        ts = self.wall()
        with self.lock:
            if not self.capturing or self.table is None:
                return
            self._enqueue(self.table.process_raw(buf, ts, LINK_ETHERNET))

    def _enqueue(self, recs: list[dict]) -> None:
        for r in recs:
            if len(self.queue) >= QUEUE_MAX:
                self.queue.popleft()
                self.queue_dropped += 1
            self.queue.append({**r, "features": {k: r["features"][k] for k in self.feature_names}})

    # ------------------------------------------------------------------------------------------ housekeeper
    def tick(self) -> None:
        """Called once a second: dead-man switch, expiry sweep, resource figures."""
        now = self.mono()
        wall_cpu, mono_prev = self._cpu_last
        cpu = time.process_time()
        if now - mono_prev >= 1.0:
            self.cpu_pct = 100.0 * (cpu - wall_cpu) / (now - mono_prev)
            self._cpu_last = (cpu, now)
        with self.lock:
            capturing = self.capturing
            overdue = capturing and now - self.last_poll > self.deadman_s
        if overdue:
            self.stop("deadman: no UI poll for %d s" % self.deadman_s)
            return
        if capturing:
            with self.lock:
                if self.table is not None:
                    self._enqueue(self.table.sweep(self.wall()))
                    if now - self._local_refresh >= 60.0:
                        self._local_refresh = now
                        local = [a for n in self.active_ifaces for a in self.local_addrs_fn(n)]
                        self.table.local = set(local)

    # ------------------------------------------------------------------------------------------ sender
    def _envelope(self, batch: list[dict]) -> bytes:
        p = {k: self.params[k] for k in ("active_timeout_s", "idle_timeout_s", "halfopen_timeout_s", "closed_grace_s", "ct_window", "snaplen")}
        body = {"schema": SCHEMA,
                "agent": {"version": VERSION, "session": self.session or "none", "ifaces": list(self.active_ifaces),
                          "started": self.started or 0.0, "mode": self.mode, "params": p},
                "seq": self.seq, "stats": self.stats_block(), "flows": batch}
        return json.dumps(body, separators=(",", ":")).encode()

    def _http_post(self, body: bytes) -> str:
        """Return 'ok', 'retry' or 'drop'."""
        req = urllib.request.Request(self.server_url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with self._url_opener.open(req, timeout=3) as resp:
                resp.read(65536)
            self.last_error = ""
            return "ok"
        except urllib.error.HTTPError as e:
            self.last_error = f"server answered {e.code}"
            return "drop" if e.code in (400, 403, 413) else "retry"
        except (urllib.error.URLError, OSError, ValueError) as e:
            self.last_error = f"server unreachable: {getattr(e, 'reason', e)}"
            return "retry"

    def _dry_post(self, body: bytes) -> str:
        print(body.decode(), file=self.out, flush=True)
        return "ok"

    def send_once(self) -> bool | None:
        """One batch (or a heartbeat with no flows while capturing). Returns True/False for success, None if idle."""
        with self.lock:
            if not self.capturing and not self.queue:
                return None
            batch = [self.queue.popleft() for _ in range(min(BATCH_MAX, len(self.queue)))]
        body = self._envelope(batch)
        while len(body) > BATCH_BYTES and len(batch) > 1:
            half = len(batch) // 2
            with self.lock:
                self.queue.extendleft(reversed(batch[half:]))
            batch = batch[:half]
            body = self._envelope(batch)
        result = self._dry_post(body) if self.dry_run else self._post_fn(body)
        with self.lock:
            if result == "ok":
                self.sent += len(batch)
                self.seq += 1
                self.fail_streak = 0
                self.server_ok = True
                return True
            self.send_errors += 1
            self.server_ok = False
            self.fail_streak += 1
            if result == "drop":  # the service refused this batch for good (400/403/413): retrying cannot help
                self.send_rejected += len(batch)
                return False
            self.queue.extendleft(reversed(batch))  # retry later; keep the newest if the cap is exceeded
            while len(self.queue) > QUEUE_MAX:
                self.queue.popleft()
                self.queue_dropped += 1
            return False

    def drain(self, max_batches: int = 20) -> None:
        for _ in range(max_batches):
            with self.lock:
                if not self.queue:
                    return
            if not self.send_once():
                return

    def sender_loop(self) -> None:
        while not self.quit_event.is_set():
            self.send_once()
            delay = 1.0 if self.fail_streak == 0 else min(30.0, float(2 ** min(self.fail_streak, 5)))
            self.quit_event.wait(delay)

    def housekeeper_loop(self) -> None:
        while not self.quit_event.is_set():
            self.tick()
            self.quit_event.wait(1.0)

    # ------------------------------------------------------------------------------------------ run
    def run(self, port: int = CONTROL_PORT, ui_origins: tuple = UI_ORIGINS, ready=None) -> int:
        srv = ControlServer(("127.0.0.1", port), self, ui_origins)
        threads = [threading.Thread(target=srv.serve_forever, name="control", daemon=True),
                   threading.Thread(target=self.housekeeper_loop, name="housekeeper", daemon=True),
                   threading.Thread(target=self.sender_loop, name="sender", daemon=True)]
        for t in threads:
            t.start()
        self.log(f"standby on http://127.0.0.1:{srv.server_address[1]} ; interfaces: {', '.join(self.allowed) or 'none'}; "
                 "capture starts only when you accept in the browser")
        if ready:
            ready(srv)
        try:
            while not self.quit_event.wait(0.5):
                pass
        finally:
            self.stop("agent quit")
            srv.shutdown()
            srv.server_close()
        return 0


# ---------------------------------------------------------------------------------------------------- control API
class ControlServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, agent: Agent, ui_origins: tuple = UI_ORIGINS) -> None:
        if addr[0] != "127.0.0.1":
            raise ValueError("the control API binds to 127.0.0.1 only")
        super().__init__(addr, ControlHandler)
        port = self.server_address[1]
        self.agent = agent
        self.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.allowed_origins = set(ui_origins)


class ControlHandler(BaseHTTPRequestHandler):
    server_version = "flowagent"
    sys_version = ""
    ROUTES = {"/status": "GET", "/start": "POST", "/stop": "POST", "/quit": "POST"}

    def log_message(self, *a) -> None:  # silent: the agent logs only capture start/stop
        pass

    # -- helpers
    def _send(self, status: int, obj, extra: dict | None = None) -> None:
        body = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(status)
        origin = self.headers.get("Origin")
        if origin in self.server.allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _guard(self, post: bool) -> bool:
        """Host and Origin checks; True when the request may proceed (otherwise the reply is already sent)."""
        if self.headers.get("Host", "") not in self.server.allowed_hosts:
            self._send(403, {"error": "bad_host"})
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin not in self.server.allowed_origins:
            self._send(403, {"error": "bad_origin"})
            return False
        if post:
            if origin is None:
                self._send(403, {"error": "origin_required"})
                return False
            ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if ctype != "application/json":
                self._send(415, {"error": "content_type_must_be_application_json"})
                return False
        return True

    def _body(self) -> dict | None:
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if n < 0 or n > 4096:
            self._send(413, {"error": "body_too_large"})
            return None
        raw = self.rfile.read(n) if n else b""
        if not raw.strip():
            return {}
        try:
            obj = json.loads(raw)
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            self._send(400, {"error": "body_must_be_a_json_object"})
            return None
        return obj

    def _known(self, method: str) -> bool:
        want = self.ROUTES.get(self.path.split("?", 1)[0])
        if want is None:
            self._send(404, {"error": "not_found"})
            return False
        if want != method:
            self._send(405, {"error": "method_not_allowed"}, {"Allow": want})
            return False
        return True

    # -- verbs
    def do_GET(self) -> None:
        if not self._guard(False) or not self._known("GET"):
            return
        self.server.agent.poll()
        self._send(200, self.server.agent.status())

    def do_POST(self) -> None:
        if not self._guard(True) or not self._known("POST"):
            return
        body = self._body()
        if body is None:
            return
        agent: Agent = self.server.agent
        agent.poll()
        path = self.path.split("?", 1)[0]
        try:
            if path == "/start":
                ifaces = body.get("ifaces")
                if ifaces is not None and not (isinstance(ifaces, list) and len(ifaces) <= 8 and all(isinstance(i, str) and len(i) <= 15 for i in ifaces)):
                    raise AgentError(400, "ifaces_must_be_a_list_of_names")
                self._send(200, agent.start(ifaces))
            elif path == "/stop":
                agent.stop("user")
                self._send(200, agent.status())
            else:  # /quit
                agent.quit_event.set()
                self._send(200, {"state": "quitting"})
        except AgentError as e:
            self._send(e.status, {"error": e.code, "detail": e.detail})

    def do_OPTIONS(self) -> None:
        if self.headers.get("Host", "") not in self.server.allowed_hosts or self.headers.get("Origin") not in self.server.allowed_origins:
            self._send(403, {"error": "bad_origin_or_host"})
            return
        self._send(204, None, {"Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type",
                               "Access-Control-Max-Age": "600"})

    do_PUT = do_DELETE = do_PATCH = lambda self: (self._send(405, {"error": "method_not_allowed"}) if self._guard(False) else None)


# ---------------------------------------------------------------------------------------------------- CLI
def _loopback_url(url: str) -> bool:
    u = urllib.parse.urlparse(url)
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1")


def replay_pcap(path: str, server_url: str, dry_run: bool = False, out=None, log=None) -> int:
    """Send the flows of a pcap to a local service, no privileges, no live capture (mode 'replay')."""
    recs, stats = process_pcap(path)
    ag = Agent([], server_url=server_url, dry_run=dry_run, mode="replay", out=out, log=log or (lambda m: None))
    ag.session, ag.started = str(uuid.uuid4()), time.time()
    ag._last_table_stats = stats
    with ag.lock:
        ag._enqueue(recs)
    ok = True
    while ag.queue:
        if not ag.send_once():
            ok = False
            break
    if not ok:
        print(f"replay failed: {ag.last_error}", file=sys.stderr)
        return 1
    ag.log(f"replayed {ag.sent} flows")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Flowwatch capture agent: metadata-only flow exporter (standby until the UI starts it)")
    ap.add_argument("--pcap", help="read a classic pcap file (no privileges needed)")
    ap.add_argument("--dry-run", action="store_true", help="print JSON, send nothing")
    ap.add_argument("--server", default=DEFAULT_SERVER, help="ingest URL; must be on this computer (127.0.0.1/localhost)")
    ap.add_argument("--local", default="", help="comma separated addresses of this host (direction label), offline mode")
    ap.add_argument("--iface", default="auto", help="auto (default-route interface) or NAME[,NAME]: the interfaces the UI may choose from")
    ap.add_argument("--port", type=int, default=CONTROL_PORT, help="control API port on 127.0.0.1")
    ap.add_argument("--ui-origin", action="append", default=[], help="extra browser origin allowed to call the control API")
    ap.add_argument("--allow-root", action="store_true", help="refuse-to-run override for tests; do not use")
    a = ap.parse_args(argv)
    explicit_server = "--server" in (argv if argv is not None else sys.argv)
    if not _loopback_url(a.server):
        print("refusing: --server must be an http URL on this computer (127.0.0.1 or localhost)", file=sys.stderr)
        return 2
    if a.pcap:
        if explicit_server and not a.dry_run:
            return replay_pcap(a.pcap, a.server)
        if a.dry_run and explicit_server:
            return replay_pcap(a.pcap, a.server, dry_run=True)
        recs, stats = process_pcap(a.pcap, local_addrs=[x for x in a.local.split(",") if x])
        for r in recs:
            print(json.dumps(r, separators=(",", ":")))
        print(json.dumps({"stats": stats}), file=sys.stderr)
        return 0
    if os.geteuid() == 0 and not a.allow_root:
        print("refusing to run as root: start it with scripts/live-agent.sh (CAP_NET_RAW only)", file=sys.stderr)
        return 2
    names = [default_route_iface()] if a.iface == "auto" else [x for x in a.iface.split(",") if x]
    names = [n for n in names if n]
    known = set(list_ifaces())
    for n in names:
        if n not in known or FORBIDDEN_IFACE.match(n):
            print(f"refusing interface {n!r}: unknown, or a docker/bridge interface", file=sys.stderr)
            return 2
    if not names:
        print("no default-route interface found; name one with --iface", file=sys.stderr)
        return 2
    agent = Agent(names, server_url=a.server, dry_run=a.dry_run)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: agent.quit_event.set())
    return agent.run(a.port, UI_ORIGINS + tuple(a.ui_origin))


if __name__ == "__main__":
    sys.exit(main())
