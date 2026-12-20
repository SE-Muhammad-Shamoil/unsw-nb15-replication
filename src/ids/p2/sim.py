"""Simulator (design section 5.4): replay a stream through a policy and return per-flow dispositions and action intervals.

L3 drops everything from the source, L2 passes at most one flow per 5 000 ms (deterministic token bucket), otherwise all pass.
The detector (the policy) always sees every flow (monitoring tap). E3 is closed loop: a scripted adversary reads block state.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .scenarios import Stream


@dataclass
class RunResult:
    flows: list = field(default_factory=list)       # (seq, t, src, y, ep, disp, benign_host, p)
    episodes: list = field(default_factory=list)    # dynamic copy (E3) or the stream's own
    out: dict = field(default_factory=dict)


def run_stream(stream: Stream, policy, band=(0.3, 0.7)) -> RunResult:
    policy.start(stream, band)
    res = RunResult(episodes=[dict(e) for e in stream.episodes])
    benign = {h["addr"] for h in stream.hosts}
    n = len(stream.t)
    i = 0
    adv = _Adversary(stream, res) if stream.closed_loop else None
    T, S, D, P, V, TY, Y, EP = stream.t, stream.src, stream.dst, stream.p, stream.validated, stream.typ, stream.y, stream.ep
    seq = 0
    while True:
        na = adv.next_time() if adv else None
        if i < n and (na is None or T[i] <= na):
            t, src, dst, p, v, ty, y, ep = T[i], S[i], D[i], P[i], V[i], TY[i], Y[i], EP[i]
            i += 1
            disp = policy.flow(t, src, dst, p, v, ty)
            res.flows.append((seq, t, src, y, ep, disp, src in benign, p))
        elif na is not None:
            t, src, dst, p, v, y, ep = adv.emit()
            disp = policy.flow(t, src, dst, p, v, None)
            res.flows.append((seq, t, src, y, ep, disp, False, p))
            adv.observe(disp, policy, t)
        else:
            break
        seq += 1
    res.out = policy.finish(stream.duration_ms)
    return res


class _Adversary:
    """E3: bursts of `flows` flows over `burst_ms`; if a flow is dropped the adversary stops, waits until the block expires plus
    `wait_extra_ms` and resumes with the next cycle; if a burst completes unblocked it rests `rest_ms` and continues."""

    def __init__(self, stream: Stream, res: RunResult):
        c = stream.closed_loop
        self.c, self.res, self.dur = c, res, stream.duration_ms
        self.cycle, self.k = 0, 0
        self.t_next = c["start"] if c["cycles"] else None
        self.ep = self._new_episode(self.t_next)

    def _new_episode(self, start):
        e = {"id": len(self.res.episodes), "src": self.c["src"], "kind": "wait_out", "type": self.c["type"], "start": start,
             "end": start, "n": 0, "containable": True}
        self.res.episodes.append(e)
        return e

    def next_time(self):
        return self.t_next if self.t_next is not None and self.t_next < self.dur else None

    def emit(self):
        c, k, cy = self.c, self.k, self.cycle
        t = self.t_next
        self.ep["end"] = t
        self.ep["n"] += 1
        return t, c["src"], c["dst"], c["p"][cy][k], c["validated"][cy][k], 1, self.ep["id"]

    def observe(self, disp, policy, t):
        c = self.c
        self.k += 1
        if disp == "drop" or self.k >= c["flows"]:
            blocked = disp == "drop"
            until = policy.blocked_until(c["src"], t) if blocked else None
            self.cycle += 1
            self.k = 0
            if self.cycle >= c["cycles"]:
                self.t_next = None
                return
            gap = (until + c["wait_extra_ms"]) if until is not None else (t + c["rest_ms"])
            self.t_next = gap
            self.ep = self._new_episode(gap)
        else:
            self.t_next = t + c["burst_ms"] // max(1, c["flows"] - 1)
