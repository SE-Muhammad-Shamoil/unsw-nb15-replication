"""Policies compared (design section 5.3). Every policy sees the same flows in the same order and answers with a disposition.

B0 no prevention | B1 Phase 1 policy as shipped (ml-service/monitor.py, only `block` has effect) | B1b block after second alert
B2 plain threshold block | B3 fail2ban-style ban | B4 ours (ml-service/prevention engine + SimExecutor).
An interval is {src, level, start, end, auto, kind, effective, seq}: `effective` marks actions that really restrict traffic
(rate-limit and block for B4, block for the others), `seq` is the processing index of the flow that triggered it.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ml-service"))
from monitor import Monitor, Policy as MonPolicy  # noqa: E402
from prevention import Engine, load_config  # noqa: E402
from prevention.executors import SimExecutor  # noqa: E402

PASS = ("pass", "limit_pass")


class PolicyBase:
    name = "?"
    block_ms = 0

    def start(self, stream, band: tuple[float, float]) -> None:
        self.stream, self.band, self.seq = stream, band, -1   # seq = index of the flow being processed (matches sim.py)
        self.intervals: list[dict] = []
        self.incident_events: list[tuple[int, str]] = []

    def flow(self, t, src, dst, p, validated, typ) -> str:
        raise NotImplementedError

    def blocked_until(self, src, t):
        return None

    def finish(self, T: int) -> dict:
        return {"intervals": self.intervals, "incident_events": self.incident_events, "incidents": None, "suggestions": 0,
                "breaker_trips": 0, "incident_records": []}


class B0(PolicyBase):
    name = "B0"

    def flow(self, t, src, dst, p, validated, typ):
        self.seq += 1
        return "pass"


class _BlockTracker(PolicyBase):
    """Shared bookkeeping for policies whose only effect is a time-limited block of a source."""

    def start(self, stream, band):
        super().start(stream, band)
        self.until: dict[str, int] = {}
        self.cur: dict[str, dict] = {}

    def _blocked(self, src, t) -> bool:
        return self.until.get(src, -1) > t

    def _block(self, src, t, ms, extend=False):
        c = self.cur.get(src)
        if c is not None and c["end"] > t:
            if extend:
                c["end"] = t + ms
                self.until[src] = t + ms
            return
        if c is not None:
            self.intervals.append(c)
        self.cur[src] = {"src": src, "level": 3, "start": t, "end": t + ms, "auto": True, "kind": "block", "effective": True, "seq": self.seq}
        self.until[src] = t + ms

    def blocked_until(self, src, t):
        u = self.until.get(src)
        return u if u is not None and u > t else None

    def finish(self, T):
        for c in self.cur.values():
            self.intervals.append(c)
        self.cur = {}
        return super().finish(T)


class B1(_BlockTracker):
    """Phase 1 policy exactly as shipped. variant: shipped | no_escalation | corroborate (block after a second alert)."""

    def __init__(self, variant: str = "shipped"):
        self.variant = variant
        self.name = {"shipped": "B1", "no_escalation": "B1_noesc", "corroborate": "B1b"}[variant]
        spec = json.loads((ROOT / "ml-service/model/policy.json").read_text())
        if variant == "no_escalation":
            spec = {**copy.deepcopy(spec), "burst": {"window_s": 10, "min_alerts": 10**6}}
        self.spec = spec
        self.block_ms = int(spec["block_minutes"] * 60 * 1000)

    def start(self, stream, band):
        super().start(stream, band)
        self.mon = Monitor(MonPolicy(self.spec))
        self.block_events: list[tuple[int, str, int]] = []

    def flow(self, t, src, dst, p, validated, typ):
        self.seq += 1
        disp = "drop" if self._blocked(src, t) else "pass"
        ev = self.mon.ingest(src, p, t / 1000)
        if ev["level"] in ("alert", "critical"):
            self.incident_events.append((t, src))
        has_block = any(a["id"] == "block" for a in ev["actions"])
        if self.variant == "corroborate" and has_block:
            has_block = ev["escalated"] or len(self.mon._alerts.get(src, [])) >= 2
        if has_block:
            self.block_events.append((t, src, self.seq))
            self._block(src, t, self.block_ms, extend=True)
        return disp


class B2(_BlockTracker):
    name = "B2"

    def __init__(self, tau: float, block_ms: int = 900_000):
        self.tau, self.block_ms = tau, block_ms

    def flow(self, t, src, dst, p, validated, typ):
        self.seq += 1
        disp = "drop" if self._blocked(src, t) else "pass"
        if p >= self.tau:
            self.incident_events.append((t, src))
            if not self._blocked(src, t):
                self._block(src, t, self.block_ms)
        return disp


class B3(_BlockTracker):
    """fail2ban-style: ban for ban_ms after maxretry flows with p >= tau within findtime."""
    name = "B3"

    def __init__(self, tau: float, maxretry: int = 5, findtime_ms: int = 600_000, ban_ms: int = 600_000):
        self.tau, self.maxretry, self.findtime, self.block_ms = tau, maxretry, findtime_ms, ban_ms

    def start(self, stream, band):
        super().start(stream, band)
        self.hits: dict[str, list[int]] = {}

    def flow(self, t, src, dst, p, validated, typ):
        self.seq += 1
        disp = "drop" if self._blocked(src, t) else "pass"
        if p >= self.tau:
            self.incident_events.append((t, src))
            h = self.hits.setdefault(src, [])
            h.append(t)
            while h and h[0] <= t - self.findtime:
                h.pop(0)
            if len(h) >= self.maxretry and not self._blocked(src, t):
                self._block(src, t, self.block_ms)
                h.clear()
        return disp


class B4(PolicyBase):
    """Ours: the prevention engine with the simulate executor (decisions are identical in every mode)."""

    def __init__(self, overrides: dict | None = None, name: str = "B4"):
        self.overrides, self.name = overrides or {}, name

    def start(self, stream, band):
        super().start(stream, band)
        ov = {"band": {"t_lo": band[0], "t_hi": band[1]}}
        so = stream.engine_overrides()
        ov.update(so)
        for k, v in self.overrides.items():
            if isinstance(v, dict) and isinstance(ov.get(k), dict) and k != "criticality":
                ov[k] = {**ov[k], **v}
            else:
                ov[k] = v
        self.cfg = load_config(None, ov)
        self.sim = SimExecutor(self.cfg["rate_limit"]["interval_ms"])
        self.engine = Engine(self.cfg, executor=self.sim)
        self.open: dict[str, dict] = {}

    def flow(self, t, src, dst, p, validated, typ):
        self.seq += 1
        disp = self.sim.disposition(src, dst, t)
        d = self.engine.step({"t": t, "src": src, "dst": dst, "p": p, "validated": validated, "type": typ})
        for a in d["actions"]:
            st = a["status"]
            if st == "would_apply":
                iv = self.open.get(a["id"])
                if iv is None:
                    iv = {"src": a["target"], "level": a["level"], "start": t, "end": a["expires_at"], "auto": True, "kind": a["kind"],
                          "effective": a["level"] >= 2, "seq": self.seq, "id": a["id"]}
                    self.open[a["id"]] = iv
                    self.intervals.append(iv)
                else:
                    iv["end"] = a["expires_at"]
            elif st in ("superseded", "undone"):
                iv = self.open.pop(a["id"], None)
                if iv is not None:
                    iv["end"] = min(iv["end"], t)
            elif st == "expired":
                self.open.pop(a["id"], None)
        return disp

    def blocked_until(self, src, t):
        e = self.engine.block_expiry(src)
        return e if e is not None and e > t else None

    def finish(self, T):
        eng = self.engine
        recs = [{"id": i["id"], "src": i["src"], "start": i["start"], "last": i["last"], "max_level": i["max_level"],
                 "n_flagged": i["n_flagged"], "rec": i["rec"]} for i in eng.incidents]
        return {"intervals": self.intervals, "incident_events": [], "incidents": len(eng.incidents), "suggestions": len(eng.suggestions),
                "breaker_trips": sum(1 for d in eng.log if d["breaker"]), "incident_records": recs}
