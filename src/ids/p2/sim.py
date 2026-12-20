"""Simulator (design section 5.4): replay a stream through a policy and return per-flow dispositions and action intervals.

L3 drops everything from the source, L2 passes at most one flow per 5 000 ms (deterministic token bucket), otherwise all pass.
The detector (the policy) always sees every flow (monitoring tap). E3 is closed loop: a scripted adversary reads block state.
E3 (Deviation D6) runs to a fixed horizon with no cycle cap; `without_forged` and `i9_check` implement the I9 counterfactual (D1).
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
    """E3 (D6): bursts of `flows` flows over `burst_ms`; if a flow is dropped the adversary stops, waits until the block expires plus
    `wait_extra_ms` and resumes with the next cycle; if a burst completes unblocked it rests `rest_ms` and continues. It runs until the
    stream's horizon; there is no cycle cap (the pre-drawn rows are never exhausted: a cycle lasts at least `wait_extra_ms`)."""

    def __init__(self, stream: Stream, res: RunResult):
        c = stream.closed_loop
        self.c, self.res, self.dur = c, res, stream.duration_ms
        self.cycle, self.k = 0, 0
        self.t_next = c["start"] if c["cycles"] else None
        self.ep = None                                   # episodes are opened at the first emitted flow (no empty episodes)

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
        if self.ep is None:
            self.ep = self._new_episode(t)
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
            self.ep = None
            if self.cycle >= c["cycles"]:
                self.t_next = None
                return
            self.t_next = (until + c["wait_extra_ms"]) if until is not None else (t + c["rest_ms"])
        else:
            self.t_next = t + c["burst_ms"] // max(1, c["flows"] - 1)


def without_forged(stream: Stream) -> Stream:
    """Copy of the stream with every flow of every spoof episode removed (the I9 counterfactual). Episode records are kept."""
    import copy
    keep = [i for i in range(len(stream.t)) if not (stream.ep[i] >= 0 and stream.episodes[stream.ep[i]]["kind"] == "spoof")]
    c = copy.copy(stream)
    for f in ("t", "src", "dst", "p", "validated", "typ", "y", "ep"):
        src = getattr(stream, f)
        setattr(c, f, [src[i] for i in keep])
    c.episodes = [dict(e, n=0) for e in stream.episodes]
    return c


def l3_actions(res: RunResult) -> list:
    """The set of automatic level-3 actions of a run: (source, start, expiry), sorted. Expiry = the interval end before any truncation by
    the horizon; for policies that report `expiry` it is used, otherwise the interval end."""
    return sorted((iv["src"], iv["start"], iv.get("expiry", iv["end"])) for iv in res.out["intervals"] if iv["level"] == 3 and iv.get("auto", True))


def i9_check(stream: Stream, make_policy, band=(0.3, 0.7)) -> dict:
    """Invariant I9 (spoof non-interference): the L3 action set equals that of the same stream with the forged flows removed.
    `make_policy` is a zero-argument factory (a fresh policy per run). Also returns the victims blocked with and without the forged
    flows: their difference is the number of spoof-attributable victim blocks (0 when I9 holds)."""
    a = run_stream(stream, make_policy(), band)
    b = run_stream(without_forged(stream), make_policy(), band)
    la, lb = l3_actions(a), l3_actions(b)
    vic = set(stream.victims)
    va = {x[0] for x in la} & vic
    vb = {x[0] for x in lb} & vic
    return {"i9_pass": la == lb, "n_l3": len(la), "n_l3_cf": len(lb), "n_only_with": len([x for x in la if x not in lb]),
            "n_only_without": len([x for x in lb if x not in la]), "victims_blocked": len(va), "victims_blocked_cf": len(vb),
            "spoof_attributable_victim_blocks": len(va - vb)}
