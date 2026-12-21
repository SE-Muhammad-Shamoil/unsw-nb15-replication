"""The ONE place where the simulator touches the prevention engine (ml-service/prevention).

Everything that depends on the engine's public interface lives here: building the engine and its simulate executor, turning decisions
into action intervals, the ablation arms as configuration overrides, and the extra counters of Deviation D8 (breaker rising edges,
suggestions withheld by the hourly cap, incidents with and without a suggestion). If the engine's signature or config keys change,
this file is the only one to adapt.

Arms (design section 5.7 with D1, D4, D6, D9):
  A1 ratio rules off | A2w weak grade ignored | A2s weak = strong | A3 validation off | A3v1 the v1 gate (absolute validated count)
  A6 repeat memory and probation off | A7 long window off (L2b, L3b) | A6A7 both | A9 max_auto_level 2
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ml-service"))
from prevention import Engine, load_config  # noqa: E402
from prevention.executors import SimExecutor  # noqa: E402

BIG = 10 ** 9
BREAKER_GAP_MS = 600_000          # D8: a breaker trip = a withheld decision with none in the preceding 600,000 ms


def default_config() -> dict:
    return load_config(None, {})


def engine_generation(cfg: dict | None = None) -> str:
    """'v1' while level-3 rules still carry an absolute validated count (`valid_min`), 'v1.1' after Deviation D1."""
    cfg = cfg or default_config()
    return "v1" if "valid_min" in cfg["l3a"] else "v1.1"


def arm_overrides(arm: str, cfg: dict | None = None, band: tuple | None = None) -> dict:
    """Configuration overrides of an ablation arm. B4 = no overrides."""
    cfg = cfg or default_config()
    gen = engine_generation(cfg)
    arm = arm.replace("-", "").replace("+", "")             # "A3-v1" = A3v1, "A6+A7" = A6A7
    if arm in ("B4", ""):
        return {}
    if arm == "A1":
        return {"l2a": {"ratio_pct": 0}, "l2b": {"ratio_pct": 0}, "l3a": {"ratio_pct": 0}, "l3b": {"ratio_pct": 0}}
    lo, hi = band if band is not None else (cfg["band"]["t_lo"], cfg["band"]["t_hi"])     # the stream's own band when given (Paper 1's frozen band)
    if arm == "A2w":
        return {"band": {"t_lo": hi, "t_hi": hi}}                           # no weak grade: everything below t_hi is ignored
    if arm == "A2s":
        return {"band": {"t_lo": lo, "t_hi": lo}}                           # weak = strong: everything at or above t_lo is strong
    if arm == "A3":                                                         # validation gate off
        if gen == "v1":
            return {"l3a": {"valid_min": 0}, "l3b": {"valid_min": 0}}
        return _v11_gate(cfg, "off")
    if arm == "A3v1":                                                       # the v1 gate on all-flow counts
        if gen == "v1":
            return {}
        return _v11_gate(cfg, "v1")
    if arm == "A6":
        return {"memory": {"offence_ms": 0, "probation_ms": 0}}
    if arm == "A7":
        return {"l2b": {"dst_min": BIG}, "l3b": {"strong_min": BIG}}
    if arm == "A6A7":
        return {**arm_overrides("A6", cfg, band), **arm_overrides("A7", cfg, band)}
    if arm == "A9":
        return {"max_auto_level": 2}
    raise ValueError(f"unknown arm {arm}")


def _v11_gate(cfg: dict, mode: str) -> dict:
    """Engine v1.1 gate switch: `l3_gate` = "validated" (B4) | "off" (A3: all flows, no validated condition) | "v1" (A3-v1: v1 gate)."""
    if mode == "v1":                                   # v1 also had l3b.strong_min = 8 on all flows (v1.1 carries 4 validated strong)
        return {"l3_gate": "v1", "l3b": {"strong_min": 8}}
    return {"l3_gate": mode}


def breaker_trips(times: list[int]) -> int:
    """Rising edges of the (global) breaker-withheld decisions: a decision starts a trip when no other withheld decision lies in the
    preceding BREAKER_GAP_MS (Deviation D8)."""
    n, last = 0, None
    for t in sorted(times):
        if last is None or t - last > BREAKER_GAP_MS:
            n += 1
        last = t
    return n


class _Eng(Engine):
    """Engine with an exact-enough counter of suggestions withheld by the hourly cap (D8). Reads engine state only after `step`."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cap_withheld = 0

    def step(self, ev):
        dec = super().step(ev)
        S = self._src(ev["src"])
        inc = getattr(S, "inc", None)
        rec = inc.get("rec") if inc else None
        if rec and rec.get("t") == ev["t"] and rec.get("ranked"):
            mx = self.cfg["suggestions"]["max_new_per_hour"]
            if len(self.sug_times) >= mx:
                emitted = [s["step"] for s in dec["suggestions"]]
                steps = [r["step"] for r in rec["ranked"]]
                pos = (max(steps.index(x) for x in emitted if x in steps) + 1) if emitted else 0
                open_steps = {s["step"] for s in self.suggestions.values() if s["src"] == ev["src"] and s["status"] == "suggested"}
                self.cap_withheld += sum(1 for x in steps[pos:] if x not in open_steps)
        return dec


class EngineSession:
    """One engine run over a stream: configuration, executor, engine, and the bookkeeping the simulator needs."""

    def __init__(self, stream, band, overrides: dict | None = None):
        ov = {"band": {"t_lo": band[0], "t_hi": band[1]}}
        ov.update(stream.engine_overrides())
        for k, v in (overrides or {}).items():
            if isinstance(v, dict) and isinstance(ov.get(k), dict) and k != "criticality":
                ov[k] = {**ov[k], **v}
            else:
                ov[k] = v
        self.cfg = load_config(None, ov)
        self.sim = SimExecutor(self.cfg["rate_limit"]["interval_ms"])
        self.engine = _Eng(self.cfg, executor=self.sim)
        self.open: dict[str, dict] = {}
        self.intervals: list[dict] = []

    def flow(self, t, src, dst, p, validated, typ, seq) -> str:
        disp = self.sim.disposition(src, dst, t)
        d = self.engine.step({"t": t, "src": src, "dst": dst, "p": p, "validated": validated, "type": typ})
        for a in d["actions"]:
            st = a["status"]
            if st == "would_apply":
                iv = self.open.get(a["id"])
                if iv is None:
                    iv = {"src": a["target"], "level": a["level"], "start": t, "end": a["expires_at"], "auto": True, "kind": a["kind"],
                          "effective": a["level"] >= 2, "seq": seq, "id": a["id"]}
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

    def output(self) -> dict:
        eng = self.engine
        recs = [{"id": i["id"], "src": i["src"], "start": i["start"], "last": i["last"], "max_level": i["max_level"],
                 "n_flagged": i["n_flagged"], "rec": i["rec"]} for i in eng.incidents]
        with_sugg = {s["incident"] for s in eng.suggestions.values()}
        brk = [(d["t"], d["src"]) for d in eng.log if d["breaker"]]
        for r in recs:
            r["has_suggestion"] = r["id"] in with_sugg
        return {"intervals": self.intervals, "incident_events": [], "incidents": len(eng.incidents), "suggestions": len(eng.suggestions),
                "breaker_trips": breaker_trips([t for t, _ in brk]), "breaker_decisions": len(brk), "breaker_sources": len({s for _, s in brk}),
                "suggestions_cap_withheld": eng.cap_withheld, "incident_records": recs}
