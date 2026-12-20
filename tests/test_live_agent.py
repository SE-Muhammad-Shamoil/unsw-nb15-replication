"""Exporter core tests: synthetic packets only. No network, no root, no sockets."""
import io
import json
import socket
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "capture-agent"))
sys.path.insert(0, str(ROOT / "src"))
import flowagent as fa  # noqa: E402
from flowagent import ACK, FIN, PSH, RST, SYN, FlowTable  # noqa: E402

A, B = "10.77.0.2", "10.77.0.1"


# --------------------------------------------------------------------------------------- builders
def ip_bytes(a: str) -> bytes:
    return bytes(int(x) for x in a.split("."))


def eth_ip(proto: int, src: str, dst: str, l4: bytes, payload_len: int = 0) -> bytes:
    """Ethernet + IPv4 header + l4 header. Captured bytes are snap-truncated like the real agent (96)."""
    total = 20 + len(l4) + payload_len
    ip = struct.pack("!BBHHHBBH", 0x45, 0, total, 1, 0x4000, 64, proto, 0) + ip_bytes(src) + ip_bytes(dst)
    return (b"\xaa" * 6 + b"\xbb" * 6 + b"\x08\x00" + ip + l4 + b"\x00" * payload_len)[:fa.SNAPLEN]


def tcp(src, sport, dst, dport, flags, seq=1000, payload=0):
    hdr = struct.pack("!HHIIBBHHH", sport, dport, seq, 0, 5 << 4, flags, 65535, 0, 0)
    return eth_ip(6, src, dst, hdr, payload)


def udp(src, sport, dst, dport, payload=0):
    return eth_ip(17, src, dst, struct.pack("!HHHH", sport, dport, 8 + payload, 0), payload)


def icmp(src, dst, typ=8):
    return eth_ip(1, src, dst, struct.pack("!BBHI", typ, 0, 0, 0), 0)


def feed(table, pkts):
    out = []
    for ts, buf in pkts:
        out += table.process_raw(buf, ts)
    return out


def handshake(t0, sport=40000, dport=80, src=A, dst=B, rtt=0.01):
    return [
        (t0, tcp(src, sport, dst, dport, SYN, 100)),
        (t0 + rtt, tcp(dst, dport, src, sport, SYN | ACK, 500)),
        (t0 + rtt * 1.5, tcp(src, sport, dst, dport, ACK, 101)),
    ]


def check_identities(rec):
    f = rec["features"]
    assert list(f) == fa.FEATURE_NAMES
    for k, v in f.items():
        if k not in ("proto", "state"):
            assert math.isfinite(v) and v >= 0, k
    n = f["spkts"] + f["dpkts"]
    if f["dur"] > 0:
        assert f["rate"] == pytest.approx((n - 1) / f["dur"])
        assert f["sload"] == pytest.approx(f["sbytes"] * 8 / f["dur"])
    else:
        assert f["rate"] == 0
    if f["spkts"]:
        assert f["smean"] == int(round(f["sbytes"] / f["spkts"]))
    if f["dpkts"]:
        assert f["dmean"] == int(round(f["dbytes"] / f["dpkts"]))
    assert f["tcprtt"] == pytest.approx(f["synack"] + f["ackdat"])
    assert f["dur"] <= 60.0
    assert f["ct_src_ltm"] >= 1 and f["ct_dst_src_ltm"] >= 1


import math  # noqa: E402


# --------------------------------------------------------------------------------------- parser
def test_parse_tcp_and_snaplen_truncation():
    buf = tcp(A, 1234, B, 80, SYN | ACK, seq=7, payload=1400)
    assert len(buf) == fa.SNAPLEN
    p = fa.parse_packet(buf, 1.0)
    assert (p.src, p.dst, p.sport, p.dport, p.proto) == (A, B, 1234, 80, 6)
    assert p.ip_len == 20 + 20 + 1400 and p.payload_len == 1400 and p.flags == SYN | ACK and p.seq == 7


def test_parse_udp_icmp_and_skips():
    assert fa.parse_packet(udp(A, 5, B, 53, 30), 0).ip_len == 20 + 8 + 30
    p = fa.parse_packet(icmp(A, B), 0)
    assert p.proto == 1 and p.sport == p.dport == 0
    st = {}
    v6 = b"\xaa" * 12 + b"\x86\xdd" + b"\x60" + b"\x00" * 60
    arp = b"\xaa" * 12 + b"\x08\x06" + b"\x00" * 40
    assert fa.parse_packet(v6, 0, stats=st) is None and fa.parse_packet(arp, 0, stats=st) is None
    assert fa.parse_packet(b"\x00" * 5, 0, stats=st) is None
    assert st == {"ipv6_pkts_skipped": 1, "non_ip_skipped": 1, "parse_errors": 1}


def test_vlan_and_raw_linktype():
    inner = tcp(A, 1, B, 2, SYN)[14:]
    vl = b"\xaa" * 12 + b"\x81\x00\x00\x05\x08\x00" + inner
    assert fa.parse_packet(vl, 0).dport == 2
    assert fa.parse_packet(inner, 0, fa.LINK_RAW).sport == 1


def test_canonical_key_both_directions():
    p1 = fa.parse_packet(tcp(A, 1, B, 2, SYN), 0)
    p2 = fa.parse_packet(tcp(B, 2, A, 1, SYN | ACK), 0)
    assert fa.canonical_key(p1) == fa.canonical_key(p2)


# --------------------------------------------------------------------------------------- flows
def test_tcp_handshake_data_fin():
    t = FlowTable()
    pk = handshake(10.0, rtt=0.02)
    pk += [(10.05, tcp(A, 40000, B, 80, PSH | ACK, 101, 300)), (10.06, tcp(B, 80, A, 40000, PSH | ACK, 501, 1200)),
           (10.07, tcp(B, 80, A, 40000, FIN | ACK, 1701)), (10.08, tcp(A, 40000, B, 80, FIN | ACK, 401)),
           (10.09, tcp(B, 80, A, 40000, ACK, 1702))]
    assert feed(t, pk) == []
    recs = t.sweep(13.0)
    assert len(recs) == 1
    r = recs[0]
    f = r["features"]
    assert r["end_reason"] == "fin" and f["state"] == "FIN" and (r["src"], r["dst"], r["sport"], r["dport"]) == (A, B, 40000, 80)
    assert f["spkts"] == 4 and f["dpkts"] == 4
    assert f["sbytes"] == 4 * 40 + 300 and f["dbytes"] == 4 * 40 + 1200
    assert f["synack"] == pytest.approx(0.02) and f["ackdat"] == pytest.approx(0.01) and f["tcprtt"] == pytest.approx(0.03)
    assert f["dur"] == pytest.approx(0.09)
    check_identities(r)
    assert f["sinpkt"] == pytest.approx((10.08 - 10.0) * 1000 / 3)
    assert f["sloss"] == 0 and f["is_sm_ips_ports"] == 0


def test_retransmission_counted():
    t = FlowTable()
    pk = handshake(0.0) + [(0.1, tcp(A, 40000, B, 80, ACK, 101, 100)), (0.2, tcp(A, 40000, B, 80, ACK, 101, 100)),
                           (0.3, tcp(A, 40000, B, 80, ACK, 201, 100))]
    feed(t, pk)
    r = t.flush()[0]
    assert r["features"]["sloss"] == 1 and r["features"]["dloss"] == 0


def test_udp_one_way_vs_two_way():
    t = FlowTable()
    feed(t, [(0, udp(A, 5000, B, 9999, 50)), (1, udp(A, 5000, B, 9999, 50))])
    feed(t, [(0, udp(A, 6000, B, 53, 30)), (0.1, udp(B, 53, A, 6000, 100))])
    recs = {r["sport"]: r for r in t.flush()}
    assert recs[5000]["features"]["state"] == "INT" and recs[5000]["features"]["dpkts"] == 0
    assert recs[5000]["features"]["dmean"] == 0 and recs[5000]["features"]["tcprtt"] == 0
    assert recs[6000]["features"]["state"] == "CON" and recs[6000]["features"]["dpkts"] == 1
    for r in recs.values():
        check_identities(r)


def test_icmp_flow():
    t = FlowTable()
    feed(t, [(0, icmp(A, B, 8)), (0.001, icmp(B, A, 0)), (1, icmp(A, B, 8)), (1.001, icmp(B, A, 0))])
    r = t.flush()[0]
    assert r["features"]["proto"] == "icmp" and r["features"]["spkts"] == 2 and r["features"]["dpkts"] == 2
    assert r["features"]["state"] == "CON"
    check_identities(r)


def test_syn_scan_100_ports():
    t = FlowTable()
    recs = []
    for i in range(100):
        port = 1 + i
        recs += feed(t, [(i * 0.01, tcp(A, 50000 + i, B, port, SYN, 1)),
                         (i * 0.01 + 0.001, tcp(B, port, A, 50000 + i, RST | ACK, 0))])
    recs += t.sweep(5.0)
    assert len(recs) == 100
    for r in recs:
        assert r["features"]["state"] == "RST" and r["end_reason"] == "rst" and r["features"]["spkts"] == 1
        check_identities(r)
    assert max(r["features"]["ct_dst_src_ltm"] for r in recs) == 100  # window of 100 fills with one pair
    assert recs[-1]["features"]["ct_src_ltm"] == 100
    assert recs[-1]["features"]["ct_src_dport_ltm"] == 1


def test_half_open_timeout():
    t = FlowTable()
    feed(t, [(0.0, tcp(A, 4000, B, 22, SYN, 1))])
    assert t.sweep(9.0) == []
    r = t.sweep(10.5)
    assert len(r) == 1 and r[0]["end_reason"] == "halfopen" and r[0]["features"]["state"] == "REQ"
    assert t.flows == {} or len(t.flows) == 0


def test_idle_timeout_udp():
    t = FlowTable()
    feed(t, [(0.0, udp(A, 1, B, 2, 10))])
    assert t.sweep(29.0) == []
    r = t.sweep(31.0)
    assert r[0]["end_reason"] == "idle"


def test_active_timeout_split_at_60s():
    t = FlowTable()
    feed(t, handshake(0.0))
    out = []
    for i in range(1, 130):  # a packet every second, from the initiator
        out += feed(t, [(float(i), tcp(A, 40000, B, 80, ACK, 101, 10))])
    out += t.flush()
    assert len(out) >= 2
    first = out[0]
    assert first["end_reason"] == "active" and first["features"]["dur"] <= 60.0
    assert out[1]["features"]["state"] in ("CON", "REQ")  # continuation is not a partial flow
    assert sum(r["features"]["spkts"] + r["features"]["dpkts"] for r in out) == 3 + 129  # nothing lost at the split
    for r in out:
        check_identities(r)


def test_active_split_via_sweep_and_continuation_scored():
    t = FlowTable()
    feed(t, handshake(0.0))
    feed(t, [(float(i), tcp(A, 40000, B, 80, ACK, 101, 10)) for i in range(1, 60)])
    r1 = t.sweep(60.5)
    assert len(r1) == 1 and r1[0]["end_reason"] == "active"
    feed(t, [(62.0, tcp(A, 40000, B, 80, ACK, 101, 10))])
    r2 = t.flush()
    assert len(r2) == 1 and r2[0]["features"]["spkts"] == 1 and r2[0]["start"] == 62.0
    assert t.stats["partial_flows"] == 0


def test_partial_flow_counted_not_scored():
    t = FlowTable()
    feed(t, [(0.0, tcp(A, 4000, B, 80, ACK, 5000, 100)), (0.1, tcp(B, 80, A, 4000, ACK, 9000, 100))])
    assert t.stats["partial_flows"] == 1
    assert t.flush() == []


def test_eviction_lru():
    t = FlowTable({"max_flows": 5})
    out = []
    for i in range(8):
        out += feed(t, [(i, udp(A, 1000 + i, B, 53, 10))])
    assert t.stats["flows_evicted"] == 3 and len(t.flows) == 5
    assert [r["sport"] for r in out] == [1000, 1001, 1002] and all(r["end_reason"] == "flush" for r in out)


def test_self_traffic_excluded():
    t = FlowTable()
    lo = "127.0.0.1"
    feed(t, [(0, tcp(lo, 50000, lo, 8080, SYN)), (0, tcp(lo, 50001, lo, 5055, SYN)), (0, udp(lo, 4200, lo, 6000))])
    assert t.stats["self_skipped"] == 3 and len(t.flows) == 0
    feed(t, [(0, tcp(lo, 50000, lo, 9000, SYN))])  # other loopback traffic is measured
    assert len(t.flows) == 1


def test_same_ips_and_ports_flag_and_direction():
    t = FlowTable(local_addrs=[A])
    feed(t, [(0, tcp(A, 7777, A, 7777, SYN))])
    feed(t, [(0, udp(A, 1, "93.184.216.34", 2, 10)), (0, udp("93.184.216.34", 3, A, 4, 10)),
             (0, udp("10.0.0.5", 3, "10.0.0.6", 4, 10))])
    d = {(r["src"], r["dst"]): r for r in t.flush()}
    assert d[(A, A)]["features"]["is_sm_ips_ports"] == 1
    assert d[(A, "93.184.216.34")]["direction"] == "out" and d[("93.184.216.34", A)]["direction"] == "in"
    assert d[("10.0.0.5", "10.0.0.6")]["direction"] == "out"  # unknown hosts default to out


def test_ct_counters_over_window():
    t = FlowTable({"ct_window": 4})
    recs = []
    for i, (src, dst, sp, dp) in enumerate([("1.1.1.1", "2.2.2.2", 1, 80), ("1.1.1.1", "2.2.2.3", 2, 80),
                                           ("1.1.1.9", "2.2.2.2", 1, 81), ("1.1.1.1", "2.2.2.2", 3, 80)]):
        recs += feed(t, [(i, udp(src, sp, dst, dp, 5))])
    recs += t.flush()
    last = sorted(recs, key=lambda r: r["id"])[-1]["features"]
    assert last["ct_src_ltm"] == 3 and last["ct_dst_ltm"] == 3 and last["ct_dst_src_ltm"] == 2
    assert last["ct_src_dport_ltm"] == 3 and last["ct_dst_sport_ltm"] == 1


# --------------------------------------------------------------------------------------- pcap
def test_pcap_roundtrip_and_cli(tmp_path, capsys):
    pk = handshake(100.0) + [(100.05, tcp(A, 40000, B, 80, PSH | ACK, 101, 200)),
                             (100.06, tcp(B, 80, A, 40000, FIN | ACK, 501)),
                             (100.07, tcp(A, 40000, B, 80, FIN | ACK, 301))]
    pk += [(101.0, udp(A, 5, B, 53, 20)), (101.1, udp(B, 53, A, 5, 60)), (102.0, icmp(A, B))]
    path = str(tmp_path / "t.pcap")
    fa.write_pcap(path, pk)
    assert [round(ts, 3) for ts, *_ in fa.read_pcap(path)][:2] == [100.0, 100.01]
    recs, stats = fa.process_pcap(path)
    assert len(recs) == 3 and stats["pkts_seen"] == len(pk)
    for r in recs:
        check_identities(r)
    assert fa.main(["--pcap", path, "--dry-run"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 3 and json.loads(out[0])["features"]["proto"] in ("tcp", "udp", "icmp")


def test_cli_refuses_unknown_iface_and_pcap_must_be_pcap(tmp_path, capsys):
    assert fa.main(["--iface", "no-such-iface0"]) == 2  # refused before anything is opened
    bad = tmp_path / "x.pcap"
    bad.write_bytes(b"\x00" * 40)
    with pytest.raises(ValueError):
        list(fa.read_pcap(str(bad)))


def test_module_opens_no_sockets(monkeypatch):
    """The exporter core must not need any socket: forbid them and run a full flow."""
    def boom(*a, **k):
        raise AssertionError("socket used")
    monkeypatch.setattr(socket, "socket", boom)
    t = FlowTable()
    feed(t, handshake(0.0))
    assert len(t.flush()) == 1
