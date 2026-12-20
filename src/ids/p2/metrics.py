"""Per-stream metrics (design section 5.5). Everything is computed from the run's flows and action intervals."""
from __future__ import annotations

import numpy as np

PASS = ("pass", "limit_pass")
LAMBDAS = (1, 10, 100)


def _clip(iv: dict, T: int) -> tuple[int, int]:
    return iv["start"], min(iv["end"], T)


def compute_metrics(stream, res, t_lo: float = 0.3, policy_name: str = "") -> dict:
    T = stream.duration_ms
    out = res.out
    ivs = out["intervals"]
    hosts = {h["addr"] for h in stream.hosts}
    prot = set(stream.protected)
    flows = res.flows
    m: dict = {"policy": policy_name, "cell": stream.cell, "model_seed": stream.model_seed, "scenario_seed": stream.scenario_seed,
               "n_flows": len(flows), "n_benign_hosts": len(hosts)}
    # ---- benign hosts blocked, collateral
    blocks = [iv for iv in ivs if iv["level"] >= 3 and iv["src"] in hosts]
    blocked_hosts = {iv["src"] for iv in blocks}
    host_ms = sum(max(0, _clip(iv, T)[1] - _clip(iv, T)[0]) for iv in blocks)
    m["bhb"] = len(blocked_hosts)
    m["bhbr"] = len(blocked_hosts) / max(1, len(hosts))
    m["benign_host_minutes_blocked"] = host_ms / 60000
    ben = [f for f in flows if f[6]]
    m["benign_flows"] = len(ben)
    m["benign_dropped_share"] = sum(f[5] == "drop" for f in ben) / max(1, len(ben))
    m["benign_limited_share"] = sum(f[5] in ("drop", "limit_drop") for f in ben) / max(1, len(ben))
    m["benign_hosts_ratelimited"] = len({iv["src"] for iv in ivs if iv["level"] == 2 and iv["src"] in hosts})
    m["protected_violations"] = sum(1 for iv in ivs if iv["level"] >= 2 and iv["src"] in prot and iv["effective"])
    m["victims_blocked"] = len({iv["src"] for iv in blocks} & set(stream.victims))
    m["victims"] = len(stream.victims)
    # ---- episodes: TTC, AFC, leakage
    eps = [e for e in res.episodes if e["containable"]]
    by_ep: dict[int, list] = {}
    for f in flows:
        if f[4] >= 0:
            by_ep.setdefault(f[4], []).append(f)
    eff = {}
    for iv in ivs:
        if iv["effective"]:
            eff.setdefault(iv["src"], []).append(iv)
    ep_rows, leaked, total_ep = [], 0, 0
    for e in res.episodes:
        fl = by_ep.get(e["id"], [])
        if not e["containable"]:
            continue
        best = None
        for iv in eff.get(e["src"], []):
            if iv["start"] <= e["end"] and iv["end"] > e["start"]:
                tc = max(iv["start"], e["start"])
                if best is None or tc < best[0]:
                    best = (tc, iv)
        dur = max(0, e["end"] - e["start"])
        if best is None:
            ttc, contained, afc = dur, False, len(fl)
        else:
            tc, iv = best
            ttc, contained = tc - e["start"], True
            afc = _afc(fl, iv, e)
        lk = sum(1 for f in fl if f[5] in PASS)
        leaked += lk
        total_ep += len(fl)
        ep_rows.append({"episode": e["id"], "kind": e["kind"], "type": e["type"], "src": e["src"], "ttc_ms": int(ttc), "contained": bool(contained),
                        "dur_ms": int(dur), "afc": int(afc), "n": len(fl), "leaked": lk})
    m["episodes"] = ep_rows
    m["n_episodes"] = len(ep_rows)
    m["containment_rate"] = (sum(r["contained"] for r in ep_rows) / len(ep_rows)) if ep_rows else float("nan")
    m["leakage"] = leaked / total_ep if total_ep else float("nan")
    m["leaked_flows"] = leaked
    m["attack_flows"] = total_ep
    m["mean_afc"] = float(np.mean([r["afc"] for r in ep_rows])) if ep_rows else float("nan")
    m["mean_ttc_ms_censored"] = float(np.mean([r["ttc_ms"] for r in ep_rows])) if ep_rows else float("nan")
    # ---- spoof episodes: forged flows blocked etc. reported through victims_blocked; forged flow count:
    m["spoof_flows"] = sum(1 for f in flows if f[3] == 1 and f[2] in set(stream.victims))
    # ---- workload
    F = sum(1 for f in flows if f[7] >= t_lo)
    m["flagged"] = F
    I = out["incidents"]
    if I is None:
        I = F if policy_name == "B0" else _group(out["incident_events"], 600_000)
    m["incidents"] = I
    m["workload_ratio"] = I / F if F else float("nan")
    m["suggestions"] = out["suggestions"]
    m["breaker_trips"] = out["breaker_trips"]
    m["max_concurrent_blocks"] = _max_concurrent([iv for iv in ivs if iv["level"] == 3 and iv.get("auto")], T)
    for lam in LAMBDAS:
        m[f"cost_l{lam}"] = leaked + lam * m["benign_host_minutes_blocked"] + 1 * I
    return m


def _afc(fl, iv, e):
    """Episode flows processed up to and including the one that triggered the action."""
    return sum(1 for f in fl if f[0] <= iv["seq"])


def _group(events, gap):
    last: dict[str, int] = {}
    n = 0
    for t, src in sorted(events):
        if src not in last or t - last[src] > gap:
            n += 1
        last[src] = t
    return n


def _max_concurrent(ivs, T):
    ev = []
    for iv in ivs:
        s, e = _clip(iv, T)
        if e > s:
            ev.append((s, 1)); ev.append((e, -1))
    cur = best = 0
    for _, d in sorted(ev, key=lambda x: (x[0], x[1])):
        cur += d
        best = max(best, cur)
    return best
