"""S4: live service endpoints (ml-service/live.py). No sockets, no files written, no capture."""
import builtins
import copy
import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "ml-service"
sys.path.insert(0, str(BACKEND))
pytest.importorskip("flask")
pytest.importorskip("flask_cors")

from flask import Flask  # noqa: E402

import live  # noqa: E402

MODEL_DIR = BACKEND / "model"
SPEC = json.loads((MODEL_DIR / "live_model.json").read_text())


def make(enabled=True, gate=False):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

    @app.errorhandler(413)
    def _413(_):
        return {"error": "payload too large"}, 413

    svc = live.register(app, MODEL_DIR, enabled=enabled, gate_l1=gate)
    return app.test_client(), svc


def feats(**over):
    f = {"dur": 1.2, "proto": "tcp", "state": "FIN", "spkts": 10, "dpkts": 12, "sbytes": 1500, "dbytes": 9000,
         "rate": 18.0, "sinpkt": 100.0, "dinpkt": 90.0, "tcprtt": 0.02, "synack": 0.01, "ackdat": 0.01,
         "smean": 150, "dmean": 750, "ct_dst_ltm": 2, "ct_src_dport_ltm": 1, "ct_dst_sport_ltm": 1,
         "ct_dst_src_ltm": 2, "ct_src_ltm": 5, "is_sm_ips_ports": 0}
    assert set(f) == set(SPEC["features"])
    f.update(over)
    return f


def flow(i=1, **over):
    f = {"id": i, "start": 1766250001.0, "end": 1766250002.2, "end_reason": "fin", "src": "192.168.1.23",
         "dst": "142.250.180.14", "sport": 51514, "dport": 443, "direction": "out", "features": feats()}
    f.update(over)
    return f


def payload(flows=None, **over):
    b = {"schema": "flowwatch.flows/1", "agent": {"version": "0.1.0", "session": "s", "ifaces": ["wlan0"],
         "started": 1766250000.0, "mode": "live", "params": {"snaplen": 96}}, "seq": 1,
         "stats": {"pkts_seen": 10, "pkts_dropped": 0, "cpu_pct": 0.5}, "flows": flows if flows is not None else [flow()]}
    b.update(over)
    return b


def post(c, body, **kw):
    return c.post("/ingest/live", json=body, **kw)


def test_valid_payload_is_scored_and_listed():
    c, _ = make()
    r = post(c, payload([flow(1), flow(2)]))
    assert r.status_code == 200
    j = r.get_json()
    assert j["accepted"] == 2 and j["rejected"] == [] and j["live"] is True and "live-proto" in j["model_version"]
    out = c.get("/live/flows?since=0").get_json()["flows"]
    assert [x["seq_id"] for x in out] == [1, 2]
    x = out[0]
    assert 0.0 <= x["p_attack"] <= 1.0 and x["verdict"] in ("normal", "review", "attack")
    assert x["level"] == "observe"  # gate G-L1 not passed
    assert x["type"] is None and x["reliability"] in ("ok", "low")
    assert all(t["tier"] in ("measured", "approx") for t in x["top"])
    assert set(x["approx_used"]) <= set(SPEC["approx_features"])
    assert c.get("/live/flows?since=1").get_json()["flows"][0]["seq_id"] == 2


def test_level_follows_policy_only_when_gate_passed():
    c, _ = make(gate=True)
    post(c, payload())
    assert c.get("/live/flows").get_json()["flows"][0]["level"] in ("normal", "watch", "alert", "critical")


def bad(c, body, status=400):
    r = post(c, body)
    assert r.status_code == status, r.get_json()
    return r.get_json()


def test_wrong_or_missing_schema_is_400():
    c, _ = make()
    bad(c, payload(schema="flowwatch.flows/2"))
    b = payload()
    del b["schema"]
    bad(c, b)


def test_unknown_top_level_key_rejected():
    c, _ = make()
    assert "payload" in bad(c, payload(payload="abc"))["error"]


def test_non_json_body_and_wrong_content_type():
    c, _ = make()
    assert c.post("/ingest/live", data="x", content_type="text/plain").status_code == 400
    assert c.post("/ingest/live", data="not json", content_type="application/json").status_code == 400
    bad(c, [1, 2])


@pytest.mark.parametrize("mutate,reason", [
    (lambda f: f["features"].update(extra_field=1), "unexpected features"),
    (lambda f: f["features"].pop("dur"), "missing features"),
    (lambda f: f["features"].update(spkts=-1), "spkts"),
    (lambda f: f["features"].update(dur=float("nan")), "dur"),
    (lambda f: f["features"].update(dur=float("inf")), "dur"),
    (lambda f: f["features"].update(dur=True), "dur"),
    (lambda f: f["features"].update(dur="1.0"), "dur"),
    (lambda f: f["features"].update(proto="x" * 17), "proto"),
    (lambda f: f["features"].update(state=""), "state"),
    (lambda f: f["features"].update(proto="tcp\u00e9"), "proto"),
    (lambda f: f.update(src="not-an-ip"), "IPv4"),
    (lambda f: f.update(dst="::1"), "IPv4"),
    (lambda f: f.update(sport=70000), "ports"),
    (lambda f: f.update(extra=1), "unknown keys"),
    (lambda f: f.update(end_reason="boom"), "end_reason"),
    (lambda f: f.update(direction="up"), "direction"),
    (lambda f: f.update(end=1.0), "end >= start"),
])
def test_invalid_flows_are_rejected_with_reason(mutate, reason):
    c, svc = make()
    f = flow(7)
    mutate(f)
    j = bad(c, payload([f]))
    assert j["accepted"] == 0 and reason in j["rejected"][0]["reason"]
    assert svc.status()["flows"] == 0


def test_mixed_batch_accepts_valid_and_reports_rejected():
    c, _ = make()
    f = flow(2)
    f["features"]["spkts"] = -5
    j = post(c, payload([flow(1), f])).get_json()
    assert j["accepted"] == 1 and j["rejected"][0]["id"] == 2


def test_too_many_flows_is_413():
    c, _ = make()
    assert bad(c, payload([flow(i) for i in range(501)]), 413)["error"]
    assert post(c, payload([flow(i) for i in range(500)])).status_code == 200


def test_body_over_one_megabyte_is_413():
    c, _ = make()
    r = c.post("/ingest/live", data=b"x" * (1024 * 1024 + 5), content_type="application/json")
    assert r.status_code == 413


def test_rate_limit_is_429():
    t = [1000.0]
    app = Flask(__name__)
    svc = live.register(app, MODEL_DIR, enabled=True)
    svc.clock = lambda: t[0]
    c = app.test_client()
    codes = [post(c, payload()).status_code for _ in range(live.MAX_REQ_PER_SECOND + 3)]
    assert codes[: live.MAX_REQ_PER_SECOND] == [200] * live.MAX_REQ_PER_SECOND and codes[-1] == 429
    t[0] += 2
    assert post(c, payload()).status_code == 200


def test_disabled_answers_403_everywhere_but_status():
    c, svc = make(enabled=False)
    assert svc.model is None
    for method, path in (("post", "/ingest/live"), ("get", "/live/flows"), ("post", "/live/reset")):
        r = getattr(c, method)(path, json=payload()) if method == "post" else c.get(path)
        assert r.status_code == 403 and r.get_json() == {"error": "live_disabled"}
    r = c.get("/live/status")
    assert r.status_code == 200 and r.get_json() == {"enabled": False}


def test_default_is_disabled_without_environment(monkeypatch):
    monkeypatch.delenv("LIVE_ENABLED", raising=False)
    app = Flask(__name__)
    live.register(app, MODEL_DIR)
    assert app.test_client().post("/ingest/live", json=payload()).status_code == 403


def test_real_app_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("LIVE_ENABLED", raising=False)
    sys.modules.pop("app", None)
    import app as real
    c = real.app.test_client()
    assert c.post("/ingest/live", json=payload()).status_code == 403
    assert c.get("/live/status").get_json() == {"enabled": False}
    sys.modules.pop("app", None)


def test_no_disk_writes_and_no_sockets(monkeypatch):
    c, _ = make()
    real_open = builtins.open

    def guarded(file, mode="r", *a, **k):
        assert not any(ch in mode for ch in "wax+"), f"write attempt: {file} {mode}"
        return real_open(file, mode, *a, **k)

    import socket

    def no_socket(*a, **k):
        raise AssertionError("socket opened")

    monkeypatch.setattr(builtins, "open", guarded)
    monkeypatch.setattr(socket, "socket", no_socket)
    assert post(c, payload([flow(i) for i in range(20)])).status_code == 200
    c.get("/live/flows")
    c.post("/live/reset")


def test_reset_clears_buffer_but_seq_id_keeps_counting():
    c, _ = make()
    post(c, payload([flow(1), flow(2)]))
    assert c.post("/live/reset").status_code == 200
    assert c.get("/live/flows").get_json()["flows"] == []
    assert c.get("/live/status").get_json()["flows"] == 0
    post(c, payload([flow(3)]))
    assert c.get("/live/flows?since=0").get_json()["flows"][0]["seq_id"] == 3


def test_ring_buffer_is_bounded():
    c, svc = make()
    svc.clock = lambda: 0.0 + len(svc.buffer)  # irrelevant, avoid the rate limit by calling the service directly
    for k in range(5):
        svc.ingest(payload([flow(i) for i in range(500)]))
    assert len(svc.buffer) == live.BUFFER_SIZE
    assert svc.buffer[-1]["seq_id"] == 2500


def test_status_reports_agent_and_features():
    c, _ = make()
    post(c, payload())
    s = c.get("/live/status").get_json()
    assert s["enabled"] and s["prototype"] and s["gate_l1"] is False and s["flows"] == 1
    assert s["features"] == SPEC["features"] and s["stats"]["pkts_seen"] == 10 and s["agent"]["session"] == "s"
    assert s["agent_last_seen"] is not None and s["last_seq"] == 1


def test_out_of_range_traffic_is_low_reliability():
    c, _ = make()
    f = flow(1)
    f["features"].update(dur=59.0, sbytes=10**9, dbytes=10**9, spkts=10**6, dpkts=10**6, rate=1e6)
    post(c, payload([f]))
    x = c.get("/live/flows").get_json()["flows"][0]
    assert x["reliability"] == "low" and any(w.startswith("ood:") for w in x["reliability_why"])


def test_frontend_reference_copy_matches_the_service_copy():
    """The shift gauge reads frontend/public/model/live_reference.json; it must be the file the model was built with."""
    a = (BACKEND / "model" / "live_reference.json").read_bytes()
    b = (BACKEND.parent / "frontend" / "public" / "model" / "live_reference.json").read_bytes()
    assert a == b
