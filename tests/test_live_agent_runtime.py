"""S5: agent runtime with mocks only. No raw socket, no capture, no privileges, no sudo.
Fake clocks, socketpairs standing in for AF_PACKET sockets, and a local fake HTTP server standing in for the gateway."""
import http.client
import json
import os
import socket
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "capture-agent"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "ml-service"))

import flowagent as fa  # noqa: E402
from test_live_agent import A, B, SYN, ACK, FIN, handshake, tcp, udp, eth_ip  # noqa: E402

UI = "http://localhost:4200"


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeSock:
    """Stands in for an AF_PACKET socket: a datagram socketpair (works with select and recvfrom)."""

    def __init__(self):
        self.rx, self.tx = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.rx.setblocking(False)

    def __getattr__(self, n):
        return getattr(self.rx, n)

    def fileno(self):
        return self.rx.fileno()

    def recvfrom(self, n):
        return self.rx.recvfrom(n)

    def setblocking(self, f):
        self.rx.setblocking(f)

    def close(self):
        self.rx.close()
        self.tx.close()


def make_agent(**kw):
    socks = []
    calls = []

    def opener(name):
        calls.append(name)
        s = FakeSock()
        socks.append(s)
        return s

    posted = []
    kw.setdefault("post", lambda body: posted.append(json.loads(body)) or "ok")
    kw.setdefault("log", lambda m: None)
    kw.setdefault("local_addrs_fn", lambda n: [B])
    kw.setdefault("hatype_fn", lambda n: 1)
    ag = fa.Agent(["wlan0"], opener=opener, **kw)
    ag.calls, ag.fsocks, ag.posted = calls, socks, posted
    return ag


def wait_for(cond, t=3.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


# ------------------------------------------------------------------------------------------ BPF and privileges
def test_bpf_program_accepts_ipv4_snaplen_96_and_truncates_the_rest_to_the_ethernet_header():
    prog = fa.bpf_program()
    assert prog == [(0x28, 0, 0, 12), (0x15, 0, 1, 0x0800), (0x06, 0, 0, 96), (0x06, 0, 0, 14)]

    def run(ethertype):  # a four-instruction interpreter, enough for this program
        acc, pc = ethertype, 0
        while True:
            code, jt, jf, k = prog[pc]
            if code == 0x28:
                pc += 1
            elif code == 0x15:
                pc += 1 + (jt if acc == k else jf)
            else:
                return k
    assert run(0x0800) == 96 and run(0x86DD) == 14 and run(0x0806) == 14


def test_attach_filter_builds_a_sock_fprog():
    seen = {}

    class S:
        def setsockopt(self, level, opt, val):
            seen.update(level=level, opt=opt, val=val)
    fa.attach_filter(S())
    assert seen["level"] == socket.SOL_SOCKET and seen["opt"] == fa.SO_ATTACH_FILTER == 26
    import struct
    assert struct.unpack_from("H", seen["val"])[0] == 4  # instruction count


def test_open_packet_socket_attaches_filter_before_bind(monkeypatch):
    order = []

    class S:
        def __init__(self, *a):
            order.append(("socket", a))

        def setsockopt(self, *a):
            order.append("filter")

        def bind(self, a):
            order.append(("bind", a))

        def setblocking(self, f):
            pass
    monkeypatch.setattr(fa.socket, "socket", S)
    fa.open_packet_socket("wlan0")
    assert order[0][1][2] == 0 and order[1] == "filter" and order[2] == ("bind", ("wlan0", fa.ETH_P_ALL))


def test_default_route_and_capabilities_parsers(tmp_path):
    r = tmp_path / "route"
    r.write_text("Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
                 "docker0\t000011AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"
                 "eth0\t00000000\t0101A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0\n"
                 "wlan0\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n")
    assert fa.default_route_iface(str(r)) == "wlan0"
    st = tmp_path / "status"
    st.write_text("Name:\tx\nCapEff:\t0000000000002000\n")
    assert fa.has_cap_net_raw(str(st)) is True
    st.write_text("CapEff:\t0000000000000000\n")
    assert fa.has_cap_net_raw(str(st)) is False


# ------------------------------------------------------------------------------------------ standby / start / stop
def test_standby_opens_no_socket_and_no_capture():
    ag = make_agent()
    s = ag.status()
    assert s["state"] == "standby" and not s["capturing"] and ag.calls == [] and ag.fsocks == []
    ag.tick()
    assert ag.send_once() is None  # nothing to send while idle
    assert ag.posted == []


def test_start_opens_only_allowed_interfaces_and_stop_closes_them():
    ag = make_agent()
    with pytest.raises(fa.AgentError) as e:
        ag.start(["eth9"])
    assert e.value.code == "iface_not_allowed" and ag.calls == []
    st = ag.start(["wlan0"])
    assert st["capturing"] and ag.calls == ["wlan0"] and st["session"]
    with pytest.raises(fa.AgentError) as e:
        ag.start()
    assert e.value.status == 409
    assert ag.stop("user") is True and ag.stop("user") is False
    assert ag.fsocks[0].rx.fileno() == -1  # closed
    assert ag.status()["state"] == "standby" and ag.table is None and not ag.queue


def test_unsupported_link_and_permission_error():
    ag = make_agent(hatype_fn=lambda n: 65534)
    with pytest.raises(fa.AgentError) as e:
        ag.start()
    assert e.value.code == "unsupported_link"

    def denied(name):
        raise PermissionError(1, "Operation not permitted")
    ag2 = fa.Agent(["wlan0"], opener=denied, hatype_fn=lambda n: 1, log=lambda m: None)
    with pytest.raises(fa.AgentError) as e:
        ag2.start()
    assert e.value.status == 403 and e.value.code == "missing_cap_net_raw" and not ag2.capturing


def test_capture_thread_turns_frames_into_flows_and_sends_only_model_features():
    ag = make_agent()
    ag.start()
    fs = ag.fsocks[0]
    for _ts, buf in handshake(0.0):
        fs.tx.send(buf)
    fs.tx.send(tcp(A, 40000, B, 80, FIN | ACK, 101))
    fs.tx.send(tcp(B, 80, A, 40000, FIN | ACK, 501))
    assert wait_for(lambda: ag.table.stats["pkts_seen"] == 5)
    ag.stop("test")  # flushes the open flow into the queue and drains it
    flows = [f for body in ag.posted for f in body["flows"]]
    assert len(flows) == 1
    assert list(flows[0]["features"]) == fa.CORE_FEATURES and len(fa.CORE_FEATURES) == 21
    assert flows[0]["src"] == A and flows[0]["dst"] == B and flows[0]["direction"] in ("in", "out", "local")
    body = ag.posted[0]
    assert body["schema"] == "flowwatch.flows/1" and body["agent"]["mode"] == "live" and body["agent"]["params"]["snaplen"] == 96


def test_stop_clears_tables_and_drops_unsent_records_when_server_is_down():
    ag = make_agent(post=lambda b: "retry")
    ag.start()
    for _ts, buf in handshake(0.0):
        ag.on_frame(buf, None, "wlan0")
    ag.stop("test")
    assert ag.table is None and len(ag.queue) == 0 and ag.status()["stopped_reason"] == "test"


def test_loopback_outgoing_duplicates_are_ignored():
    ag = make_agent()
    ag.start()
    buf = tcp(A, 1, B, 2, SYN)
    ag.on_frame(buf, ("lo", 0x800, fa.PACKET_OUTGOING, 772, b""), "lo")
    ag.on_frame(buf, ("lo", 0x800, 0, 772, b""), "lo")
    assert ag.table.stats["pkts_seen"] == 1
    ag.stop()


def test_non_ipv4_is_counted_not_scored():
    ag = make_agent()
    ag.start()
    v6 = b"\xaa" * 6 + b"\xbb" * 6 + b"\x86\xdd"  # the BPF filter truncates non-IPv4 to the 14-byte Ethernet header
    for _ in range(3):
        ag.on_frame(v6, None, "wlan0")
    ag.on_frame(b"\xaa" * 12 + b"\x08\x06", None, "wlan0")
    st = ag.stats_block()
    assert st["ipv6_pkts_skipped"] == 3 and st["non_ip_skipped"] == 1 and not ag.queue
    ag.stop()


# ------------------------------------------------------------------------------------------ dead-man, overload, queue
def test_dead_man_switch_stops_capture_after_60_s_without_poll():
    mono = Clock(100.0)
    ag = make_agent(mono=mono, wall=Clock(5000.0))
    ag.start()
    mono.t += 59.0
    ag.tick()
    assert ag.capturing
    ag.poll()  # the UI polled: the timer restarts
    mono.t += 59.0
    ag.tick()
    assert ag.capturing
    mono.t += 2.0
    ag.tick()
    assert not ag.capturing and "deadman" in ag.status()["stopped_reason"]
    assert ag.fsocks[0].rx.fileno() == -1


def test_packet_ceiling_drops_and_counts():
    mono = Clock(0.0)
    ag = make_agent(mono=mono)
    ag.start()
    buf = udp(A, 1, B, 2)
    for _ in range(fa.PKT_CEILING + 40):
        ag.on_frame(buf, None, "wlan0")
    st = ag.stats_block()
    assert st["pkts_dropped"] == 40
    mono.t += 1.5  # a new second: processing resumes
    ag.on_frame(buf, None, "wlan0")
    assert ag.stats_block()["pkts_dropped"] == 40
    ag.stop()


def test_queue_overflow_drops_oldest_and_counts():
    ag = make_agent()
    ag.start()
    recs = [{"id": i, "features": {k: 0 for k in fa.FEATURE_NAMES}} for i in range(fa.QUEUE_MAX + 25)]
    with ag.lock:
        ag._enqueue(recs)
    assert len(ag.queue) == fa.QUEUE_MAX and ag.stats_block()["queue_dropped"] == 25
    assert ag.queue[0]["id"] == 25  # the oldest were dropped
    ag.stop()


def test_failed_post_keeps_records_and_backs_off_then_recovers():
    results = iter(["retry", "retry", "ok"])
    ag = make_agent(post=lambda b: next(results))
    ag.start()
    with ag.lock:
        ag._enqueue([{"id": 1, "features": {k: 0 for k in fa.FEATURE_NAMES}}])
    assert ag.send_once() is False and len(ag.queue) == 1 and ag.fail_streak == 1
    assert ag.send_once() is False and ag.fail_streak == 2
    assert ag.send_once() is True and len(ag.queue) == 0 and ag.fail_streak == 0 and ag.sent == 1
    ag.stop()


def test_rejected_batch_is_dropped_not_retried_forever():
    ag = make_agent(post=lambda b: "drop")
    ag.start()
    with ag.lock:
        ag._enqueue([{"id": 1, "features": {k: 0 for k in fa.FEATURE_NAMES}}])
    assert ag.send_once() is False and len(ag.queue) == 0 and ag.send_rejected == 1
    ag.stop()


def test_batches_are_capped_at_500_flows():
    ag = make_agent()
    ag.start()
    with ag.lock:
        ag._enqueue([{"id": i, "features": {k: 0 for k in fa.FEATURE_NAMES}} for i in range(1200)])
    ag.send_once()
    assert len(ag.posted[-1]["flows"]) == 500 and len(ag.queue) == 700
    ag.stop()


def test_heartbeat_batch_is_sent_while_capturing_even_without_flows():
    ag = make_agent()
    ag.start()
    ag.send_once()
    assert ag.posted[-1]["flows"] == [] and ag.posted[-1]["stats"]["pkts_seen"] == 0
    ag.stop()


def test_server_url_must_be_local():
    assert fa._loopback_url("http://127.0.0.1:8080/ingest/live") and fa._loopback_url("http://localhost:8080/x")
    assert not fa._loopback_url("http://192.168.1.5:8080/x") and not fa._loopback_url("https://example.com/x")
    assert fa.main(["--server", "http://example.com/ingest/live", "--pcap", "x"]) == 2


# ------------------------------------------------------------------------------------------ control API security
@pytest.fixture()
def api():
    ag = make_agent()
    srv = fa.ControlServer(("127.0.0.1", 0), ag)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    port = srv.server_address[1]

    def call(method, path, body=None, headers=None, host=True):
        h = {"Host": f"127.0.0.1:{port}"} if host is True else ({"Host": host} if host else {})
        h.update(headers or {})
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for k, v in h.items():
            c.putheader(k, v)
        data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            c.putheader("Content-Length", str(len(data)))
        c.endheaders(data)
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, (json.loads(raw) if raw else None), dict(r.getheaders())

    yield call, ag, port
    srv.shutdown()
    srv.server_close()
    ag.stop()


JSON = {"Content-Type": "application/json", "Origin": UI}


def test_control_server_binds_loopback_only():
    with pytest.raises(ValueError):
        fa.ControlServer(("0.0.0.0", 0), make_agent())
    with pytest.raises(ValueError):
        fa.ControlServer(("", 0), make_agent())


def test_status_ok_and_cors_for_the_ui_origin(api):
    call, ag, port = api
    s, j, h = call("GET", "/status", headers={"Origin": UI})
    assert s == 200 and j["state"] == "standby" and j["ifaces_available"] == ["wlan0"] and j["snaplen"] == 96
    assert h["Access-Control-Allow-Origin"] == UI and "Origin" in h["Vary"]
    s, j, h = call("GET", "/status")  # no Origin (curl): allowed for GET, no CORS header
    assert s == 200 and "Access-Control-Allow-Origin" not in h
    s, _, _ = call("GET", "/status", host=f"localhost:{port}")
    assert s == 200


@pytest.mark.parametrize("host", ["evil.example.com", "evil.example.com:5055", "127.0.0.1", "127.0.0.1:1", "localhost", "0.0.0.0:5055", ""])
def test_rebinding_hosts_are_refused_on_every_route(api, host):
    call, ag, port = api
    for method, path in (("GET", "/status"), ("POST", "/start"), ("POST", "/stop"), ("POST", "/quit"), ("GET", "/nope")):
        s, j, _ = call(method, path, {} if method == "POST" else None, JSON, host=host)
        assert s == 403 and j["error"] == "bad_host", (method, path, host)
    assert ag.calls == [] and not ag.quit_event.is_set()


@pytest.mark.parametrize("origin", ["https://evil.example.com", "http://localhost:4201", "null", "http://localhost:4200.evil.com", "http://localhost"])
def test_bad_origin_refused_for_get_and_post(api, origin):
    call, ag, _ = api
    assert call("GET", "/status", headers={"Origin": origin})[0] == 403
    s, j, h = call("POST", "/start", {}, {"Content-Type": "application/json", "Origin": origin})
    assert s == 403 and j["error"] == "bad_origin" and "Access-Control-Allow-Origin" not in h
    assert ag.calls == []


def test_post_requires_an_origin_and_json_content_type(api):
    call, ag, _ = api
    s, j, _ = call("POST", "/start", {}, {"Content-Type": "application/json"})  # curl without Origin
    assert s == 403 and j["error"] == "origin_required"
    for ctype in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data", ""):
        h = {"Origin": UI}
        if ctype:
            h["Content-Type"] = ctype
        s, j, _ = call("POST", "/start", b"{}", h)
        assert s == 415, ctype
    assert ag.calls == []
    s, _, _ = call("POST", "/start", {}, {"Content-Type": "application/json; charset=utf-8", "Origin": UI})
    assert s == 200


def test_preflight(api):
    call, ag, port = api
    s, _, h = call("OPTIONS", "/start", None, {"Origin": UI, "Access-Control-Request-Method": "POST"})
    assert s == 204 and h["Access-Control-Allow-Origin"] == UI and "POST" in h["Access-Control-Allow-Methods"]
    assert call("OPTIONS", "/start", None, {"Origin": "https://evil.example.com"})[0] == 403
    assert call("OPTIONS", "/start", None, {"Origin": UI}, host="evil.example.com")[0] == 403


def test_unknown_route_and_wrong_method(api):
    call, ag, _ = api
    assert call("GET", "/etc/passwd", None, {"Origin": UI})[0] == 404
    assert call("GET", "/start", None, {"Origin": UI})[0] == 405
    assert call("POST", "/status", {}, JSON)[0] == 405
    assert call("DELETE", "/status", None, {"Origin": UI})[0] == 405
    assert call("POST", "/live/flows", {}, JSON)[0] == 404


def test_bad_bodies(api):
    call, ag, _ = api
    assert call("POST", "/start", b"not json", JSON)[0] == 400
    assert call("POST", "/start", b"[1,2]", JSON)[0] == 400
    assert call("POST", "/start", {"ifaces": "wlan0"}, JSON)[0] == 400
    assert call("POST", "/start", {"ifaces": [1]}, JSON)[0] == 400
    assert call("POST", "/start", b"x" * 5000, JSON)[0] == 413
    s, j, _ = call("POST", "/start", {"ifaces": ["../../etc"]}, JSON)
    assert s == 400 and j["error"] == "iface_not_allowed"
    assert ag.calls == []


def test_start_stop_status_flow_and_poll_updates_deadman(api):
    call, ag, _ = api
    s, j, _ = call("POST", "/start", {"ifaces": ["wlan0"]}, JSON)
    assert s == 200 and j["capturing"] and ag.calls == ["wlan0"]
    assert call("POST", "/start", {}, JSON)[0] == 409
    t0 = ag.last_poll
    time.sleep(0.02)
    call("GET", "/status", None, {"Origin": UI})
    assert ag.last_poll > t0
    s, j, _ = call("POST", "/stop", {}, JSON)
    assert s == 200 and j["state"] == "standby"
    s, j, _ = call("POST", "/quit", {}, JSON)
    assert s == 200 and ag.quit_event.is_set()


def test_status_carries_the_safety_text_and_no_flow_data(api):
    call, ag, _ = api
    j = call("GET", "/status", None, {"Origin": UI})[1]
    assert "never reads" in j["safety"].lower() and "flows" not in j


# ------------------------------------------------------------------------------------------ end to end into a fake server
class Collect(BaseHTTPRequestHandler):
    bodies: list = []
    status = 200

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        type(self).bodies.append((self.path, self.headers.get("Content-Type"), json.loads(self.rfile.read(n))))
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"accepted": 1, "rejected": [], "live": true}')

    def log_message(self, *a):
        pass


def pcap_for(tmp_path):
    pk = handshake(100.0) + [(100.05, tcp(A, 40000, B, 80, 0x18, 101, 200)),
                             (100.06, tcp(B, 80, A, 40000, FIN | ACK, 501)),
                             (100.07, tcp(A, 40000, B, 80, FIN | ACK, 301))]
    pk += [(101.0, udp(A, 5, B, 53, 20)), (101.1, udp(B, 53, A, 5, 60))]
    pk += [(110.0 + i * 0.01, tcp(A, 50000 + i, B, 1 + i, SYN)) for i in range(30)]  # a small SYN scan
    path = str(tmp_path / "t.pcap")
    fa.write_pcap(path, pk)
    return path


def test_pcap_replay_end_to_end_into_a_fake_server_validates_against_the_service(tmp_path):
    from flask import Flask
    import live
    Collect.bodies, Collect.status = [], 200
    srv = HTTPServer(("127.0.0.1", 0), Collect)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        rc = fa.main(["--pcap", pcap_for(tmp_path), "--server", f"http://127.0.0.1:{srv.server_address[1]}/ingest/live"])
    finally:
        srv.shutdown()
    assert rc == 0 and Collect.bodies
    path, ctype, body = Collect.bodies[0]
    assert path == "/ingest/live" and ctype == "application/json"
    svc = live.LiveService(ROOT / "ml-service" / "model", True)  # the real validator and model
    assert svc.validate_envelope(body) is None and body["agent"]["mode"] == "replay"
    flows = [f for _, _, b in Collect.bodies for f in b["flows"]]
    assert len(flows) == 32  # 1 tcp + 1 udp + 30 scan probes
    for f in flows:
        assert svc.validate_flow(f) is None, svc.validate_flow(f)
        assert set(f["features"]) == set(svc.model.features)


def test_dry_run_with_server_prints_envelopes_and_sends_nothing(tmp_path, capsys):
    rc = fa.main(["--pcap", pcap_for(tmp_path), "--dry-run", "--server", "http://127.0.0.1:9/ingest/live"])
    out = capsys.readouterr().out.strip().splitlines()
    assert rc == 0 and json.loads(out[0])["schema"] == "flowwatch.flows/1"


def test_replay_reports_failure_when_server_is_down(tmp_path, capsys):
    rc = fa.main(["--pcap", pcap_for(tmp_path), "--server", "http://127.0.0.1:9/ingest/live"])
    assert rc == 1 and "replay failed" in capsys.readouterr().err


def test_http_post_ignores_proxy_environment(monkeypatch):
    monkeypatch.setenv("http_proxy", "http://203.0.113.9:3128")
    monkeypatch.setenv("HTTP_PROXY", "http://203.0.113.9:3128")
    Collect.bodies, Collect.status = [], 200
    srv = HTTPServer(("127.0.0.1", 0), Collect)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        ag = fa.Agent([], server_url=f"http://127.0.0.1:{srv.server_address[1]}/ingest/live", log=lambda m: None)
        assert ag._http_post(b"{}") == "ok"
        Collect.status = 403
        assert ag._http_post(b"{}") == "drop" and "403" in ag.last_error
        Collect.status = 500
        assert ag._http_post(b"{}") == "retry"
    finally:
        srv.shutdown()


def test_agent_module_never_writes_files(monkeypatch):
    import builtins
    real = builtins.open

    def guard(f, mode="r", *a, **k):
        assert not any(c in mode for c in "wax+"), (f, mode)
        return real(f, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", guard)
    ag = make_agent()
    ag.start()
    for _ts, buf in handshake(0.0):
        ag.on_frame(buf, None, "wlan0")
    ag.send_once()
    ag.stop()


# ------------------------------------------------------------------------------------------ launcher
def shim(tmp_path, uid):
    d = tmp_path / "bin"
    d.mkdir()
    (d / "id").write_text(f'#!/bin/sh\ncase "$1" in -u) echo {uid};; -g) echo {uid};; *) echo uid={uid};; esac\n')
    (d / "sudo").write_text('#!/bin/sh\necho "sudo must not be called in tests" >&2; exit 99\n')
    for f in d.iterdir():
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return d


def run_sh(tmp_path, uid, env_extra, *args):
    env = {"PATH": f"{shim(tmp_path, uid)}:{os.environ['PATH']}", "HOME": str(tmp_path), **env_extra}
    return subprocess.run(["bash", str(ROOT / "scripts" / "live-agent.sh"), *args], capture_output=True, text=True, env=env, timeout=20)


def test_launcher_refuses_root_without_sudo_uid(tmp_path):
    r = run_sh(tmp_path, 0, {}, "--print-command")
    assert r.returncode == 1 and "SUDO_UID" in r.stderr and "setpriv" not in r.stdout


def test_launcher_refuses_root_when_sudo_uid_is_zero(tmp_path):
    assert run_sh(tmp_path, 0, {"SUDO_UID": "0"}, "--print-command").returncode == 1


def test_launcher_command_drops_to_user_with_only_net_raw(tmp_path):
    r = run_sh(tmp_path, 0, {"SUDO_UID": "1234", "SUDO_GID": "5678"}, "--print-command", "--iface", "wlan0")
    assert r.returncode == 0
    out = r.stdout
    for part in ("--reuid=1234", "--regid=5678", "--init-groups", "--inh-caps=+net_raw", "--ambient-caps=+net_raw",
                 "--no-new-privs", "flowagent.py", "wlan0"):
        assert part in out, part
    assert "bounding-set=-all" in out and "net_raw" in out
    assert out.count("net_raw") == 3 and "sys_admin" not in out and "net_admin" not in out


def test_launcher_as_normal_user_would_call_sudo_not_run_as_root(tmp_path):
    r = run_sh(tmp_path, 1000, {}, "--iface", "wlan0")  # shimmed sudo exits 99 instead of escalating
    assert r.returncode == 99 and "sudo is needed once" in r.stderr
