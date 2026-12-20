"""Live capture service endpoints (build step S4). Registered by app.py; off unless LIVE_ENABLED=1.

POST /ingest/live    batch of flow records from the local capture agent (schema flowwatch.flows/1)
GET  /live/flows     scored records with seq_id > ?since= (newest last)
GET  /live/status    service state (only {"enabled": false} when disabled)
POST /live/reset     clear the in-memory buffer

SAFETY: records are kept in a bounded in-memory ring buffer only. This module never opens a file for writing, never
opens a socket and never talks to the network. Disabled (the default, and always on the public deployment) every
endpoint except /live/status answers 403 {"error": "live_disabled"}.
The accepted payload is a closed schema: the `features` object must carry exactly the model's feature names, so no
free-text or payload-derived field can be smuggled in.
Design: docs/handoff/03_live_capture_DECISION.md sections 4.5 and 5.3.
"""
from __future__ import annotations

import ipaddress
import math
import os
import threading
import time
from collections import deque
from pathlib import Path

from flask import jsonify, request

from monitor import Policy
from scoring import LiveModel

SCHEMA = "flowwatch.flows/1"
MAX_FLOWS = 500
BUFFER_SIZE = 2000
MAX_NUM = 1e12
MAX_REQ_PER_SECOND = 20
TOP_LEVEL_KEYS = {"schema", "agent", "seq", "stats", "flows"}
FLOW_KEYS = {"id", "start", "end", "end_reason", "src", "dst", "sport", "dport", "direction", "features"}
END_REASONS = {"fin", "rst", "idle", "active", "halfopen", "flush"}
DIRECTIONS = {"out", "in", "local"}
STAT_KEYS = {"pkts_seen", "pkts_dropped", "flows_active", "flows_evicted", "partial_flows", "ipv6_pkts_skipped",
             "non_ip_skipped", "queue_dropped", "cpu_pct", "rss_mb", "self_skipped", "parse_errors"}
AGENT_KEYS = {"version", "session", "ifaces", "started", "mode", "params"}
OOD_LOW_RELIABILITY = 3  # features outside the training 1st-99th percentile range


def _num(v, lo: float = 0.0, hi: float = MAX_NUM) -> bool:
    return (not isinstance(v, bool)) and isinstance(v, (int, float)) and math.isfinite(v) and lo <= v <= hi


def _int(v, lo: int = 0, hi: int = 2**53) -> bool:
    return (not isinstance(v, bool)) and isinstance(v, int) and lo <= v <= hi


def _ipv4(v) -> bool:
    if not isinstance(v, str) or len(v) > 15:
        return False
    try:
        ipaddress.IPv4Address(v)
        return True
    except ValueError:
        return False


class LiveService:
    def __init__(self, model_dir: Path, enabled: bool, gate_l1: bool = False, clock=time.time):
        self.enabled = enabled
        self.gate_l1 = gate_l1
        self.clock = clock
        self.model: LiveModel | None = None
        self.policy: Policy | None = None
        self.buffer: deque = deque(maxlen=BUFFER_SIZE)
        self.lock = threading.Lock()
        self.seq_id = 0
        self.last_seq = None
        self.last_seen: float | None = None
        self.stats: dict = {}
        self.agent: dict = {}
        self.accepted_total = 0
        self.rejected_total = 0
        self._recent: deque = deque(maxlen=MAX_REQ_PER_SECOND)
        if enabled:  # the model is only loaded when the feature is on
            self.model = LiveModel.load(model_dir / "live_model.json", model_dir / "live_reference.json")
            self.policy = Policy.load(model_dir / "policy.json")

    # ------------------------------------------------------------------ validation
    def validate_flow(self, f) -> str | None:
        """Return the reason a flow is rejected, or None."""
        m = self.model
        if not isinstance(f, dict):
            return "flow must be an object"
        keys = set(f)
        if keys != FLOW_KEYS:
            extra, missing = sorted(keys - FLOW_KEYS), sorted(FLOW_KEYS - keys)
            return "unknown keys: " + ",".join(extra) if extra else "missing keys: " + ",".join(missing)
        if not _int(f["id"]):
            return "id must be a non-negative integer"
        if not (_num(f["start"], 0, 4e9) and _num(f["end"], 0, 4e9)) or f["end"] < f["start"]:
            return "start/end must be finite times with end >= start"
        if f["end_reason"] not in END_REASONS:
            return "unknown end_reason"
        if f["direction"] not in DIRECTIONS:
            return "unknown direction"
        if not _ipv4(f["src"]) or not _ipv4(f["dst"]):
            return "src/dst must be IPv4 addresses"
        if not _int(f["sport"], 0, 65535) or not _int(f["dport"], 0, 65535):
            return "ports must be integers 0-65535"
        feats = f["features"]
        if not isinstance(feats, dict):
            return "features must be an object"
        want = set(m.features)
        got = set(feats)
        if got != want:
            extra, missing = sorted(got - want), sorted(want - got)
            return ("unexpected features: " + ",".join(extra[:5])) if extra else ("missing features: " + ",".join(missing[:5]))
        for name in m.numeric:
            if not _num(feats[name]):
                return f"{name}: must be a finite number >= 0"
        for name in m.categorical:
            v = feats[name]
            if not isinstance(v, str) or not v or len(v) > 16 or not v.isascii() or not v.isprintable():
                return f"{name}: must be a non-empty printable ASCII string of at most 16 characters"
        return None

    def validate_envelope(self, body):
        """Return (error_message, status) for a request-level problem, else None."""
        if not isinstance(body, dict):
            return "body must be a JSON object", 400
        if body.get("schema") != SCHEMA:
            return f"unknown schema (expected {SCHEMA})", 400
        extra = sorted(set(body) - TOP_LEVEL_KEYS)
        if extra:
            return "unknown top-level keys: " + ",".join(extra), 400
        flows = body.get("flows")
        if not isinstance(flows, list):
            return "flows must be a list", 400
        if len(flows) > MAX_FLOWS:
            return f"at most {MAX_FLOWS} flows per request", 413
        if "seq" in body and not _int(body["seq"]):
            return "seq must be a non-negative integer", 400
        agent = body.get("agent", {})
        if not isinstance(agent, dict) or set(agent) - AGENT_KEYS:
            return "invalid agent block", 400
        stats = body.get("stats", {})
        if not isinstance(stats, dict) or set(stats) - STAT_KEYS or not all(_num(v) for v in stats.values()):
            return "invalid stats block", 400
        return None

    # ------------------------------------------------------------------ scoring
    def score(self, f: dict) -> dict:
        m = self.model
        feats = f["features"]
        p_raw = m.predict(feats)
        p = m.calibrate(p_raw)
        _, contrib = m.contributions(feats)
        ranked = sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:5]
        top = [{"feature": n, "contribution": round(c, 6), "tier": "approx" if n in m.approx_features else "measured"}
               for n, c in ranked]
        ood = m.out_of_range(feats)
        ood += [c for c in m.categorical if str(feats[c]) not in m.categories[c]]
        why = [f"ood:{n}" for n in ood[:6]]
        low = len(ood) >= OOD_LOW_RELIABILITY
        if top and top[0]["tier"] == "approx":
            low = True
            why.append("approx_top")
        verdict = m.verdict(p)
        level = self.policy.level_for(p) if self.gate_l1 else "observe"
        return {
            "id": f["id"], "time": f["end"], "start": f["start"], "src": f["src"], "dst": f["dst"],
            "sport": f["sport"], "dport": f["dport"], "proto": feats["proto"], "direction": f["direction"],
            "end_reason": f["end_reason"], "dur": feats["dur"], "sbytes": feats["sbytes"], "dbytes": feats["dbytes"],
            "p_attack": p, "p_raw": p_raw, "verdict": verdict, "band": {"lo": m.band["lo"], "hi": m.band["hi"]},
            "type": None, "type_p": 0.0, "types": {},
            "top": top,
            "reliability": "low" if low else "ok", "reliability_why": why,
            "approx_used": [n for n in m.features if n in m.approx_features],
            "level": level,
            "features": feats,
        }

    # ------------------------------------------------------------------ operations
    def rate_limited(self) -> bool:
        now = self.clock()
        if len(self._recent) == self._recent.maxlen and now - self._recent[0] < 1.0:
            return True
        self._recent.append(now)
        return False

    def ingest(self, body: dict) -> dict:
        accepted, rejected, scored = 0, [], []
        for f in body["flows"]:
            why = self.validate_flow(f)
            if why:
                rejected.append({"id": f.get("id") if isinstance(f, dict) and _int(f.get("id")) else None, "reason": why})
            else:
                scored.append(self.score(f))
                accepted += 1
        with self.lock:
            for rec in scored:
                self.seq_id += 1
                rec["seq_id"] = self.seq_id
                self.buffer.append(rec)
            self.accepted_total += accepted
            self.rejected_total += len(rejected)
            self.last_seen = self.clock()
            if "seq" in body:
                self.last_seq = body["seq"]
            if body.get("stats"):
                self.stats = dict(body["stats"])
            if body.get("agent"):
                self.agent = {k: v for k, v in body["agent"].items() if k != "params"}
        return {"accepted": accepted, "rejected": rejected, "model_version": self.model.version, "live": True}

    def since(self, since: int, limit: int = 1000) -> list[dict]:
        with self.lock:
            return [r for r in self.buffer if r["seq_id"] > since][:limit]

    def reset(self) -> None:
        with self.lock:
            self.buffer.clear()
            self.stats = {}
            self.agent = {}
            self.last_seen = None
            self.last_seq = None
            # seq_id keeps counting so a client polling with an old `since` never misses or repeats records

    def status(self) -> dict:
        if not self.enabled:
            return {"enabled": False}
        m = self.model
        with self.lock:
            return {
                "enabled": True, "model_version": m.version, "prototype": m.prototype, "gate_l1": self.gate_l1,
                "flows": len(self.buffer), "last_seq": self.last_seq, "last_seq_id": self.seq_id,
                "agent_last_seen": self.last_seen, "server_time": self.clock(),
                "stats": dict(self.stats), "agent": dict(self.agent),
                "features": list(m.features), "approx_features": sorted(m.approx_features),
                "band": {"lo": m.band["lo"], "hi": m.band["hi"], "placeholder": bool(m.band.get("placeholder"))},
                "accepted_total": self.accepted_total, "rejected_total": self.rejected_total,
            }


def register(app, model_dir: Path, enabled: bool | None = None, gate_l1: bool | None = None) -> LiveService:
    """Attach the live endpoints to a Flask app. `enabled` defaults to the LIVE_ENABLED environment variable."""
    if enabled is None:
        enabled = os.environ.get("LIVE_ENABLED", "0") == "1"
    if gate_l1 is None:
        gate_l1 = os.environ.get("LIVE_GATE_L1", "0") == "1"
    svc = LiveService(Path(model_dir), enabled, gate_l1)

    def err(status: int, message: str, **extra):
        return jsonify({"error": message, **extra}), status

    def disabled():
        return err(403, "live_disabled")

    @app.post("/ingest/live")
    def ingest_live():
        if not svc.enabled:
            return disabled()
        if not request.is_json:
            return err(400, "Content-Type must be application/json")
        if svc.rate_limited():
            return err(429, "too many requests")
        body = request.get_json(silent=True)
        problem = svc.validate_envelope(body)
        if problem:
            return err(problem[1], problem[0])
        out = svc.ingest(body)
        if out["accepted"] == 0 and out["rejected"]:
            return jsonify({"error": "no valid flows", **out}), 400
        return jsonify(out)

    @app.get("/live/flows")
    def live_flows():
        if not svc.enabled:
            return disabled()
        try:
            since = int(request.args.get("since", 0))
        except ValueError:
            return err(400, "since must be an integer")
        return jsonify(flows=svc.since(since), last_seq_id=svc.seq_id)

    @app.get("/live/status")
    def live_status():
        return jsonify(svc.status())

    @app.post("/live/reset")
    def live_reset():
        if not svc.enabled:
            return disabled()
        svc.reset()
        return jsonify(status="reset")

    return svc
