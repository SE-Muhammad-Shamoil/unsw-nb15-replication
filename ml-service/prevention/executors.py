"""Executors: what happens to a decision. The decision function is the same in every mode; only the executor differs.

NullExecutor   dry-run: nothing is applied anywhere (default at every start).
SimExecutor    simulate: an in-memory network model (drop / rate-limit by the active action). No operating-system call exists here.
LabNftExecutor enforce: the lab-only executor. In this build (P2-7 not done) it only checks its refusals and never executes.
"""
from __future__ import annotations

import os

from .validate import in_cidr, parse_addr, parse_cidr, prefix_of


class NullExecutor:
    mode = "dry-run"

    def apply(self, decision: dict) -> None:
        return None

    def disposition(self, src: str, dst: str, t: int) -> str:
        return "pass"


class SimExecutor:
    mode = "simulate"

    def __init__(self, rate_interval_ms: int = 5000):
        self.interval = rate_interval_ms
        self.acts: dict[str, dict] = {}
        self.status: dict[str, str] = {}
        self.last_pass: dict[str, int] = {}

    def apply(self, decision: dict) -> None:
        for a in decision["actions"]:
            if a["status"] == "would_apply":
                self.acts[a["id"]] = dict(a)
                self.status[a["id"]] = "applied_simulated"
            elif a["status"] in ("expired", "superseded", "undone"):
                self.acts.pop(a["id"], None)
                self.status[a["id"]] = a["status"]

    def disposition(self, src: str, dst: str, t: int) -> str:
        """'pass', 'drop' or 'limit_pass'/'limit_drop' (token bucket: one flow per interval) for a flow arriving at t."""
        limited = False
        pref = None
        for a in self.acts.values():
            if a["expires_at"] <= t:
                continue
            lv, tg = a["level"], a["target"]
            if lv in (3, 4) and tg == src:
                return "drop"
            if lv == 5:
                if a["kind"] == "isolate_host" and tg == dst:
                    return "drop"
                if a["kind"] == "block_subnet":
                    if pref is None:
                        pref = prefix_of(src)
                    if in_cidr(parse_addr(src), parse_cidr(tg)):
                        return "drop"
            if lv == 2 and tg == src:
                limited = True
        if limited:
            lp = self.last_pass.get(src)
            if lp is None or t - lp >= self.interval:
                self.last_pass[src] = t
                return "limit_pass"
            return "limit_drop"
        return "pass"


class EnforceRefused(Exception):
    """The lab executor refused: a pre-condition or target check failed."""


class LabNftExecutor:
    """Enforcement stub. Real nftables calls arrive with the lab step (P2-7); every refusal below already applies.

    Pre-conditions: env FLOWWATCH_ENFORCE_LAB=1, lab profile running (lab_target set), source kind not live capture,
    and every target inside `lab_prefixes` (documentation ranges by default).
    """
    mode = "enforce"

    def __init__(self, lab_prefixes=("198.51.100.0/24", "203.0.113.0/24"), source_kind: str = "mock", lab_target: str | None = None, env=None):
        self.nets = [parse_cidr(p) for p in lab_prefixes]
        self.source_kind = source_kind
        self.lab_target = lab_target
        self.env = os.environ if env is None else env
        self.refusals: list[str] = []

    def check(self, target: str) -> None:
        def refuse(why: str):
            self.refusals.append(why)
            raise EnforceRefused(why)
        if self.source_kind in ("agent", "pc"):
            refuse("LIVE_CAPTURE_FORCES_DRY_RUN")
        if self.env.get("FLOWWATCH_ENFORCE_LAB") != "1":
            refuse("ENV_FLAG_ABSENT")
        if not self.lab_target:
            refuse("LAB_PROFILE_NOT_RUNNING")
        a = parse_addr(target.split("/")[0])
        net = parse_cidr(target)
        if a is None or net is None or not any(n and n[0] == net[0] and net[2] >= n[2] and in_cidr(a, n) for n in self.nets):
            refuse("TARGET_OUTSIDE_LAB_PREFIXES")

    def apply(self, decision: dict) -> None:
        for a in decision["actions"]:
            if a["status"] == "would_apply":
                self.check(a["target"])
                raise NotImplementedError("nft execution is implemented in P2-7 (lab step)")

    def disposition(self, src: str, dst: str, t: int) -> str:
        return "pass"
