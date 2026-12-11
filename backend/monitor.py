"""Live monitor: scores incoming flows, applies the response policy, keeps an event log.

SAFETY: the policy runs in dry-run mode. "Applied" actions are only recorded (simulated); nothing here changes a
firewall or any host. Actions that need a human are marked "suggested".
The same policy file (model/policy.json) is interpreted by the TypeScript engine in the website.
"""
from __future__ import annotations

import itertools
import json
import threading
from collections import deque
from pathlib import Path

LEVELS = ["normal", "watch", "alert", "critical"]


class Policy:
    def __init__(self, spec: dict):
        self.spec = spec
        self.version = spec["version"]
        self.dry_run = spec.get("dry_run", True)

    @classmethod
    def load(cls, path: str | Path) -> "Policy":
        return cls(json.loads(Path(path).read_text()))

    def level_for(self, p: float) -> str:
        t = self.spec["thresholds"]
        if p >= t["critical"]:
            return "critical"
        if p >= t["alert"]:
            return "alert"
        if p >= t["watch"]:
            return "watch"
        return "normal"


class Monitor:
    def __init__(self, policy: Policy, max_events: int = 500):
        self.policy = policy
        self.events: deque[dict] = deque(maxlen=max_events)
        self._alerts: dict[str, list[float]] = {}   # source -> times of alert-or-worse flows
        self._blocked: dict[str, float] = {}         # source -> unblock time (simulated)
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self.counts = {lv: 0 for lv in LEVELS}

    def evaluate(self, source: str, probability: float, now: float) -> tuple[str, list[dict], bool]:
        """Pure policy decision (also used by the shared test cases). Returns (level, actions, escalated)."""
        level = self.policy.level_for(probability)
        escalated = False
        with self._lock:
            if LEVELS.index(level) >= LEVELS.index("alert"):
                w = self.policy.spec["burst"]["window_s"]
                recent = [t for t in self._alerts.get(source, []) if now - t <= w] + [now]
                self._alerts[source] = recent
                if level == "alert" and len(recent) >= self.policy.spec["burst"]["min_alerts"]:
                    level, escalated = "critical", True
        actions = [
            {"id": a["id"], "text": a["text"], "status": ("applied (simulated)" if a["auto"] else "suggested")}
            for a in self.policy.spec["actions"][level]
        ]
        return level, actions, escalated

    def ingest(self, source: str, probability: float, now: float, top: list[dict] | None = None, truth: str = "") -> dict:
        level, actions, escalated = self.evaluate(source, probability, now)
        with self._lock:
            if any(a["id"] == "block" for a in actions):
                self._blocked[source] = now + self.policy.spec["block_minutes"] * 60
            ev = {"id": next(self._ids), "time": now, "source": source, "probability": probability, "level": level,
                  "escalated": escalated, "actions": actions, "top": top or [], "truth": truth}
            self.counts[level] += 1
            self.events.append(ev)
        return ev

    def since(self, last_id: int, limit: int = 200) -> list[dict]:
        with self._lock:
            return [e for e in self.events if e["id"] > last_id][-limit:]

    def state(self, now: float) -> dict:
        with self._lock:
            self._blocked = {s: t for s, t in self._blocked.items() if t > now}
            return {"counts": dict(self.counts), "blocked": [{"source": s, "until": t} for s, t in self._blocked.items()],
                    "dry_run": self.policy.dry_run, "policy_version": self.policy.version}

    def reset(self) -> None:
        with self._lock:
            self.events.clear()
            self._alerts.clear()
            self._blocked.clear()
            self.counts = {lv: 0 for lv in LEVELS}
