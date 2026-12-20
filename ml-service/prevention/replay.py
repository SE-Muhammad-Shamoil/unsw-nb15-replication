"""Replay helper shared by the case generator and the tests: run a list of ops through an Engine."""
from __future__ import annotations

from .engine import ClockError, Engine


def run_ops(engine: Engine, ops: list[dict]) -> list[dict]:
    out = []
    for o in ops:
        try:
            k = o["op"]
            if k == "step":
                out.append(engine.step(o["event"]))
            elif k == "approve":
                out.append(engine.approve(o["id"], o["analyst"], o["ttl_ms"], o["t"]))
            elif k == "undo":
                out.append(engine.undo(o["id"], o["analyst"], o["t"]))
            elif k == "dismiss":
                out.append(engine.dismiss(o["id"], o["t"]))
            elif k == "advance":
                out.append(engine.advance(o["t"]))
            else:
                raise ValueError(k)
        except ClockError:
            out.append({"error": "ClockError"})
    return out
