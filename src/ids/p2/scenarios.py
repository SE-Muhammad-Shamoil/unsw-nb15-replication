"""Scenario generator (design section 5.2): deterministic streams of flow events with ground truth.

A stream is a function of (model_seed, scenario_seed, cell id) through numpy.random.default_rng([...]); never Python hash order.
Addresses: benign clients 192.0.2.0/24, attackers 198.51.100.0/24, servers 203.0.113.0/24 (documentation ranges only).
Events are open-loop (identical for every policy: common random numbers) except E3, whose scripted adversary reads block state.
LIMITATIONS (also stated in the paper): flows inside an episode are i.i.d. draws from the class pool; the UNSW-NB15 CSVs have no
IP addresses or timestamps, so sources, destinations and times are synthesised here; ct_* features do not match the grouping.
"""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field

import numpy as np

# fixed ordinal per cell (never hash()) -> part of the rng seed
CELL_IDS = ["LEG", "NZ", "BG", "B30", "B90", "MIX", "SS15", "SS45", "SS90",
            "SP_V1_R2", "SP_V5_R2", "SP_V20_R2", "SP_V1_R10", "SP_V5_R10", "SP_V20_R10",
            "SPV_V5_R10", "SPV_V20_R10", "E1", "E2A", "E2B1", "E2B2", "E2B4", "E3", "E4"]
ORD = {c: i for i, c in enumerate(CELL_IDS)}

DUR_MS = 3_600_000
N_HOSTS, N_SERVERS, N_CRIT = 40, 60, 3
BENIGN_RATE, NOISY_RATE, NOISY_HARD_SHARE = 0.1, 0.2, 0.4
ATTACK_RATE = 3.0


@dataclass
class Stream:
    cell: str
    model_seed: int
    scenario_seed: int
    duration_ms: int
    t: list = field(default_factory=list)
    src: list = field(default_factory=list)
    dst: list = field(default_factory=list)
    p: list = field(default_factory=list)
    validated: list = field(default_factory=list)
    typ: list = field(default_factory=list)      # predicted type or None
    y: list = field(default_factory=list)        # flow-level truth (1 = attack flow)
    ep: list = field(default_factory=list)       # episode index or -1
    episodes: list = field(default_factory=list)  # dicts: id, src, kind, type, start, end, n, containable
    hosts: list = field(default_factory=list)    # benign hosts: addr, noisy, protected
    servers: list = field(default_factory=list)
    crit: dict = field(default_factory=dict)
    gateway: str | None = None
    admin: str | None = None
    victims: list = field(default_factory=list)
    legacy: bool = False
    closed_loop: dict | None = None

    def __len__(self):
        return len(self.t)

    @property
    def protected(self) -> list:
        return [a for a in (self.gateway, self.admin) if a]

    def engine_overrides(self) -> dict:
        ov = {"criticality": dict(self.crit)}
        if self.gateway or self.admin:
            ov["protected"] = {"gateway": [self.gateway] if self.gateway else [],
                               "allow_list": [{"entry": self.admin, "owner": "ops", "reason": "admin host"}] if self.admin else []}
        return ov

    def digest(self) -> str:
        h = hashlib.sha256()
        h.update(json.dumps([self.cell, self.model_seed, self.scenario_seed, self.duration_ms, self.t, self.src, self.dst, self.p,
                             self.validated, self.typ, self.y, self.ep, self.episodes, self.hosts, self.crit, self.closed_loop],
                            separators=(",", ":")).encode())
        return h.hexdigest()


class _Buf:
    def __init__(self):
        self.rows = []

    def add(self, t, src, dst, row, pool, *, y, ep=-1, typ=None, p=None, validated=None):
        self.rows.append((int(t), len(self.rows), src, dst, float(pool.p[row] if p is None else p),
                          bool(pool.validated[row] if validated is None else validated), typ, int(y), int(ep)))

    def finish(self, s: Stream):
        self.rows.sort(key=lambda r: (r[0], r[1]))
        for t, _, src, dst, p, v, typ, y, ep in self.rows:
            s.t.append(t); s.src.append(src); s.dst.append(dst); s.p.append(p); s.validated.append(v)
            s.typ.append(typ); s.y.append(y); s.ep.append(ep)


def _rng(model_seed: int, scenario_seed: int, cell: str) -> np.random.Generator:
    return np.random.default_rng([int(model_seed), int(scenario_seed), ORD[cell]])


def _background(rng, pool, buf: _Buf, s: Stream, band_lo: float, noisy_frac: float = 0.10, dur_ms: int = DUR_MS):
    servers = [f"203.0.113.{i + 1}" for i in range(N_SERVERS)]
    s.servers = servers
    s.crit = {servers[i]: 3 for i in range(N_CRIT)}
    n_noisy = int(round(N_HOSTS * noisy_frac))
    hard = pool.hard_normal(band_lo)
    s.gateway, s.admin = "192.0.2.1", "192.0.2.2"                 # the two protected hosts are noisy by construction
    for i in range(N_HOSTS):
        addr = f"192.0.2.{i + 1}"
        noisy = i < n_noisy
        s.hosts.append({"addr": addr, "noisy": noisy, "protected": i < 2})
        rate = NOISY_RATE if noisy else BENIGN_RATE
        n = int(rng.poisson(rate * dur_ms / 1000))
        times = rng.integers(0, dur_ms, size=n)
        rows = rng.choice(pool.normal_idx, size=n)
        if noisy and n:
            use_hard = rng.random(n) < NOISY_HARD_SHARE
            rows = np.where(use_hard, rng.choice(hard, size=n), rows)
        dsts = rng.integers(0, N_SERVERS, size=n)
        for t, r, d in zip(times, rows, dsts):
            buf.add(t, addr, servers[d], r, pool, y=0, typ=None if pool.type_pred is None else pool.type_pred[r])


def _pick_type(rng, pool) -> str:
    return pool.types[int(rng.choice(len(pool.types), p=pool.type_freq))]


def _episode(s: Stream, kind: str, src: str, typ, start, end, containable=True, **extra) -> int:
    e = {"id": len(s.episodes), "src": src, "kind": kind, "type": typ, "start": int(start), "end": int(end), "n": 0,
         "containable": containable}
    e.update(extra)
    s.episodes.append(e)
    return e["id"]


def _burst(rng, pool, buf, s, src, start, dur_ms, n, dst, typ, kind="burst", use_evade=False, validated_force=None, containable=True):
    eid = _episode(s, kind, src, typ, start, start + dur_ms, containable)
    rows = rng.choice(pool.by_type[typ], size=n)
    times = np.sort(rng.integers(start, start + dur_ms, size=n)); times[0] = start
    for t, r in zip(times, rows):
        p = pool.p_evade[r] if use_evade and pool.p_evade is not None else None
        buf.add(t, src, dst, r, pool, y=1, ep=eid, typ=None if pool.type_pred is None else pool.type_pred[r], p=p, validated=validated_force)
    s.episodes[eid]["n"] = n
    return eid


def _scan(rng, pool, buf, s, src, start, nu_ms, n_targets=40, types=("Reconnaissance", "Analysis", "Fuzzers")):
    eid = _episode(s, "scan", src, "Reconnaissance", start, start + nu_ms * n_targets)
    avail = [t for t in types if t in pool.by_type]
    targets = rng.choice(N_SERVERS, size=n_targets, replace=False)
    for i in range(n_targets):
        typ = avail[int(rng.integers(0, len(avail)))]
        r = int(rng.choice(pool.by_type[typ]))
        buf.add(start + i * nu_ms, src, s.servers[targets[i]], r, pool, y=1, ep=eid, typ=None if pool.type_pred is None else pool.type_pred[r])
    s.episodes[eid]["n"] = n_targets
    return eid


def make_stream(cell: str, pool, model_seed: int = 0, scenario_seed: int = 0, band_lo: float = 0.3, golden=None) -> Stream:
    """Build one stream. `pool` is a Pool (all cells except LEG); LEG uses the golden pool of the Phase 1 evaluation."""
    if cell == "LEG":
        return legacy_stream(scenario_seed, golden)
    rng = _rng(model_seed, scenario_seed, cell)
    s = Stream(cell, model_seed, scenario_seed, DUR_MS)
    buf = _Buf()
    noisy_frac = 0.25 if cell == "NZ" else 0.10
    _background(rng, pool, buf, s, band_lo, noisy_frac)
    atk = [f"198.51.100.{i}" for i in range(10, 250)]
    pick = lambda: atk[int(rng.integers(0, len(atk)))]            # noqa: E731
    dst = lambda: s.servers[int(rng.integers(0, N_SERVERS))]       # noqa: E731
    start = lambda lo=600_000, hi=2_800_000: int(rng.integers(lo, hi))   # noqa: E731
    if cell in ("B30", "B90"):
        n = 30 if cell == "B30" else 90
        _burst(rng, pool, buf, s, pick(), start(), int(n / ATTACK_RATE * 1000), n, dst(), _pick_type(rng, pool))
    elif cell == "MIX":
        for _ in range(3):
            d = int(rng.integers(10, 61)) * 1000
            _burst(rng, pool, buf, s, pick(), start(), d, int(d / 1000 * ATTACK_RATE), dst(), _pick_type(rng, pool))
        _scan(rng, pool, buf, s, pick(), start(200_000, 1_500_000), 45_000)
    elif cell.startswith("SS"):
        nu = int(cell[2:]) * 1000
        _scan(rng, pool, buf, s, pick(), int(rng.integers(0, max(1, DUR_MS - 40 * nu + 1))), nu)
    elif cell.startswith("SP"):
        v = int(cell.split("_V")[1].split("_")[0]); rate = int(cell.split("_R")[1])
        validated = True if cell.startswith("SPV") else False
        victims = [s.hosts[i]["addr"] for i in rng.choice(np.arange(2, N_HOSTS), size=v, replace=False)]
        s.victims = victims
        st = start(300_000, 2_900_000)
        n = int(rng.poisson(rate * 300))
        times = np.sort(rng.integers(st, st + 300_000, size=n))
        rows = rng.choice(pool.attack_idx, size=n)
        which = rng.integers(0, v, size=n)
        eids = {a: _episode(s, "spoof", a, None, st, st + 300_000, containable=False) for a in victims}
        for t, r, w in zip(times, rows, which):
            a = victims[w]
            buf.add(t, a, dst(), r, pool, y=1, ep=eids[a], validated=validated, typ=None)
            s.episodes[eids[a]]["n"] += 1
    elif cell == "E1":
        if pool.p_evade is None:
            raise ValueError("E1 needs an evasion pool (p_evade)")
        _burst(rng, pool, buf, s, pick(), start(), 30_000, int(30 * ATTACK_RATE), dst(), _pick_type(rng, pool), use_evade=True)
    elif cell == "E2A":
        _scan(rng, pool, buf, s, pick(), int(rng.integers(0, DUR_MS - 39 * 90_000)), 90_000)
    elif cell.startswith("E2B"):
        k = int(cell[3:])                                       # chaff flows per attack flow (ratio 1:k)
        a, st = pick(), start()
        typ, d = _pick_type(rng, pool), dst()
        n = int(30 * ATTACK_RATE)
        eid = _burst(rng, pool, buf, s, a, st, 30_000, n, d, typ)
        s.episodes[eid]["chaff_per_attack"] = k
        cr = rng.choice(pool.normal_idx, size=n * k)
        ct = rng.integers(st, st + 30_000, size=n * k)
        for t, r in zip(ct, cr):
            buf.add(t, a, d, r, pool, y=0, ep=-1)
    elif cell == "E4":
        a_pref = rng.integers(10, 30)
        sources = [f"198.51.101.{a_pref + i}" for i in range(20)]
        t0 = start(300_000, 2_000_000)
        typ, d = _pick_type(rng, pool), dst()
        for i, a in enumerate(sources):
            _burst(rng, pool, buf, s, a, t0 + i * 20_000, 20_000, int(20 * ATTACK_RATE), d, typ, kind="rotating")
    elif cell == "E3":
        s.duration_ms = 7_200_000
        a, typ, d = pick(), _pick_type(rng, pool), dst()
        cyc, n = 6, 30
        rows = rng.choice(pool.by_type[typ], size=(cyc, n))
        s.closed_loop = {"src": a, "dst": d, "type": typ, "cycles": cyc, "flows": n, "burst_ms": 10_000, "start": start(60_000, 400_000),
                         "rest_ms": 60_000, "wait_extra_ms": 10_000,
                         "p": [[float(pool.p[r]) for r in row] for row in rows], "validated": [[bool(pool.validated[r]) for r in row] for row in rows]}
    elif cell in ("NZ", "BG"):
        pass
    else:
        raise ValueError(f"unknown cell {cell}")
    buf.finish(s)
    # episode flow counts from the stream itself (consistency)
    for e in s.episodes:
        e["n"] = sum(1 for x in s.ep if x == e["id"])
    return s


def legacy_stream(seed: int, golden=None) -> Stream:
    """Exact Phase 1 generator of scripts/eval_monitor.py (800 ticks at 4 flows/s, bursts of 12 with probability 0.02 per tick)."""
    from .pool import golden_pool
    rows, normal, attack = golden or golden_pool()
    RATE, TICKS, BURST_LEN = 4.0, 800, 12
    rng = random.Random(seed)
    s = Stream("LEG", 0, seed, int(TICKS / RATE * 1000), legacy=True)
    s.servers = ["203.0.113.10"]
    burst_left, cur = 0, None
    for i in range(TICKS):
        if burst_left == 0 and rng.random() < 0.02:
            burst_left = BURST_LEN
            src = f"198.51.100.{rng.randint(10, 12)}"
            cur = _episode(s, "burst", src, None, i * 250, i * 250, True)
        if burst_left:
            r, src, burst_left = rng.choice(attack), s.episodes[cur]["src"], burst_left - 1
            y, ep = 1, cur
            s.episodes[cur]["end"] = i * 250
        else:
            r, src = rng.choice(normal), f"192.0.2.{rng.randint(1, 40)}"
            y, ep = 0, -1
        s.t.append(i * 250); s.src.append(src); s.dst.append(s.servers[0]); s.p.append(r["p"]); s.validated.append(False)
        s.typ.append(None); s.y.append(y); s.ep.append(ep)
    for e in s.episodes:
        e["n"] = sum(1 for x in s.ep if x == e["id"])
    seen = []
    for a in s.src:
        if a.startswith("192.0.2.") and a not in seen:
            seen.append(a)
    s.hosts = [{"addr": a, "noisy": False, "protected": False} for a in seen]
    return s
