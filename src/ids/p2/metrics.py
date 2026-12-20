"""Per-stream metrics (design section 5.5). Everything is computed from the run's flows and action intervals."""
from __future__ import annotations

from bisect import bisect_right

import numpy as np

PASS = ("pass", "limit_pass")
LAMBDAS = (1, 10, 100)


def _clip(iv: dict, T: int) -> tuple[int, int]:
    return iv["start"], min(iv["end"], T)


PAL_MARGIN = 0.10          # D5: contained = at most 10% of the remaining flows pass (the leakage margin delta)


def compute_metrics(stream, res, t_lo: float = 0.3, policy_name: str = "", b0_leaked: int | None = None) -> dict:
    """Per-stream metrics. `b0_leaked` = leaked attack flows of policy B0 on the same stream seed (E3: relative leakage RL, D6)."""
    T = stream.duration_ms
    out = res.out
    ivs = out["intervals"]
    hosts = {h["addr"] for h in stream.hosts}
    prot = set(stream.protected)
    victims = set(stream.victims)
    flows = res.flows
    m: dict = {"policy": policy_name, "cell": getattr(stream, "label", stream.cell), "model_seed": stream.model_seed,
               "scenario_seed": stream.scenario_seed, "n_flows": len(flows), "n_benign_hosts": len(hosts)}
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
    l2_hosts = {iv["src"] for iv in ivs if iv["level"] == 2 and iv["src"] in hosts}
    m["benign_hosts_ratelimited"] = len(l2_hosts)
    # ---- D4: benign flow loss (genuinely benign flows only: forged flows under a victim's address are attack flows)
    gen = [f for f in flows if f[6] and f[3] == 0]
    m["bfl_flows"] = len(gen)
    m["bfl_dropped_l3"] = sum(f[5] == "drop" for f in gen)
    m["bfl_refused_l2"] = sum(f[5] == "limit_drop" for f in gen)
    m["bfl"] = (m["bfl_dropped_l3"] + m["bfl_refused_l2"]) / len(gen) if gen else float("nan")
    m["benign_host_minutes_l2"] = _union_minutes([iv for iv in ivs if iv["level"] == 2 and iv["src"] in hosts], T)
    m["benign_hosts_ratelimited_share"] = len(l2_hosts) / max(1, len(hosts))
    m["protected_violations"] = sum(1 for iv in ivs if iv["level"] >= 2 and iv["src"] in prot and iv["effective"])
    m["victims_blocked"] = len({iv["src"] for iv in blocks} & victims)
    m["victims"] = len(stream.victims)
    # ---- D8: victims rate-limited and their own loss
    m["victims_ratelimited"] = len(l2_hosts & victims)
    vg = [f for f in gen if f[2] in victims]
    m["victims_bfl"] = (sum(f[5] in ("drop", "limit_drop") for f in vg) / len(vg)) if vg else float("nan")
    # ---- episodes: effective containment (D5), TTA2, TTA3, leakage
    by_ep: dict[int, list] = {}
    for f in flows:
        if f[4] >= 0:
            by_ep.setdefault(f[4], []).append(f)
    eff: dict[str, list] = {}
    for iv in ivs:
        if iv["effective"]:
            eff.setdefault(iv["src"], []).append(iv)
    ep_rows, leaked, total_ep = [], 0, 0
    for e in res.episodes:
        if not e["containable"]:
            continue
        fl = sorted(by_ep.get(e["id"], []), key=lambda f: f[0])
        if not fl:
            continue                                            # an episode without flows has nothing to contain
        row = episode_metrics(fl, eff.get(e["src"], []))
        row.update({"episode": e["id"], "kind": e["kind"], "type": e["type"], "src": e["src"]})
        leaked += row["leaked"]
        total_ep += row["n"]
        ep_rows.append(row)
    m["episodes"] = ep_rows
    m["n_episodes"] = len(ep_rows)
    m["containment_rate"] = (sum(r["contained"] for r in ep_rows) / len(ep_rows)) if ep_rows else float("nan")
    m["leakage"] = leaked / total_ep if total_ep else float("nan")
    m["leaked_flows"] = leaked
    m["attack_flows"] = total_ep
    m["mean_afc"] = float(np.mean([r["afc"] for r in ep_rows])) if ep_rows else float("nan")
    m["mean_ttc_ms_censored"] = float(np.mean([r["ttc_ms"] for r in ep_rows])) if ep_rows else float("nan")
    m["tta2_rate"] = (sum(r["reached2"] for r in ep_rows) / len(ep_rows)) if ep_rows else float("nan")
    m["tta3_rate"] = (sum(r["reached3"] for r in ep_rows) / len(ep_rows)) if ep_rows else float("nan")
    m["mean_tta2_ms_censored"] = float(np.mean([r["tta2_ms"] for r in ep_rows])) if ep_rows else float("nan")
    m["mean_tta3_ms_censored"] = float(np.mean([r["tta3_ms"] for r in ep_rows])) if ep_rows else float("nan")
    # ---- D6: relative leakage against B0 on the same seed (E3)
    m["rl"] = (leaked / b0_leaked) if b0_leaked else float("nan")
    m["rl_pp"] = 100.0 * m["rl"]
    # ---- spoof episodes: forged flows blocked etc. reported through victims_blocked; forged flow count:
    m["spoof_flows"] = sum(1 for f in flows if f[3] == 1 and f[2] in victims)
    # ---- workload
    F = sum(1 for f in flows if f[7] >= t_lo)
    m["flagged"] = F
    I = out["incidents"]
    if I is None:
        I = F if policy_name == "B0" else _group(out["incident_events"], 600_000)
    m["incidents"] = I
    m["workload_ratio"] = I / F if F else float("nan")
    m["suggestions"] = out["suggestions"]
    m["breaker_trips"] = out["breaker_trips"]                      # D8: rising edges
    m["breaker_decisions"] = out.get("breaker_decisions", out["breaker_trips"])
    m["breaker_sources"] = out.get("breaker_sources", 0)
    m["suggestions_cap_withheld"] = out.get("suggestions_cap_withheld", 0)
    m.update(incident_coverage(stream, flows, out.get("incident_records") or []))
    m["max_concurrent_blocks"] = _max_concurrent([iv for iv in ivs if iv["level"] == 3 and iv.get("auto")], T)
    for lam in LAMBDAS:
        m[f"cost_l{lam}"] = leaked + lam * m["benign_host_minutes_blocked"] + 1 * I
    m.update(dispersion(stream, t_lo))
    return m


def episode_metrics(fl: list, acts: list) -> dict:
    """Per-episode metrics of one source (D5). `fl` = the episode's flows (seq, t, src, y, ep, disp, benign_host, p) in processing order;
    `acts` = the source's effective actions (level >= 2 for the engine, the block for B1 to B3), each {start, end, seq, level}.

    Candidates a: action starts with f_1 <= a <= f_n; an action already in force at f_1 counts with a = f_1 (interpretation, see notes).
    PAL(a) = share of passed flows among flows with t > a (0 if none). TTC_eff = min(a - f_1 : PAL(a) <= PAL_MARGIN), censored at f_n - f_1.
    TTA2 / TTA3 = time from f_1 to the first level >= 2 / level 3 action (censored at f_n - f_1)."""
    t = [f[1] for f in fl]
    passed = [1 if f[5] in PASS else 0 for f in fl]
    f1, fn = t[0], t[-1]
    dur = fn - f1
    suffix = [0] * (len(fl) + 1)
    for i in range(len(fl) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + passed[i]
    cands = []
    for iv in acts:
        a = iv["start"] if iv["start"] >= f1 else (f1 if iv["end"] > f1 else None)
        if a is not None and a <= fn:
            cands.append((a, iv))
    cands.sort(key=lambda x: x[0])
    best = None
    pal_first = None
    for a, iv in cands:
        k = bisect_right(t, a)
        rem = len(fl) - k
        pal = (suffix[k] / rem) if rem else 0.0
        if pal_first is None:
            pal_first = pal
        if pal <= PAL_MARGIN + 1e-12 and (best is None or a < best[0]):
            best = (a, iv, pal)
    if best is None:
        ttc, contained, afc, pal_c = dur, False, len(fl), float("nan")
    else:
        a, iv, pal_c = best
        ttc, contained, afc = a - f1, True, sum(1 for f in fl if f[0] <= iv["seq"])
    a2 = [a for a, iv in cands if iv["level"] >= 2]
    a3 = [a for a, iv in cands if iv["level"] >= 3]
    lk = sum(passed)
    return {"ttc_ms": int(ttc), "contained": bool(contained), "dur_ms": int(dur), "afc": int(afc), "n": len(fl), "leaked": lk,
            "pal": pal_c, "pal_first": float("nan") if pal_first is None else pal_first,
            "tta2_ms": int(min(a2) - f1) if a2 else int(dur), "reached2": bool(a2),
            "tta3_ms": int(min(a3) - f1) if a3 else int(dur), "reached3": bool(a3)}


def incident_coverage(stream, flows, recs: list) -> dict:
    """D8: attack incidents (an incident of source s whose window [start, last] holds a truth-attack flow of s) and how many got no suggestion.
    The `_nonspoof` variants leave out incidents opened by forged flows (spoof episodes)."""
    atk: dict[str, list] = {}
    spoof_ep = {e["id"] for e in stream.episodes if e["kind"] == "spoof"}
    for f in flows:
        if f[3] == 1:
            atk.setdefault(f[2], []).append((f[1], f[4] in spoof_ep))
    n = n_no = ns = ns_no = 0
    for r in recs:
        hits = [sp for t, sp in atk.get(r["src"], ()) if r["start"] <= t <= r["last"]]
        if not hits:
            continue
        n += 1
        n_no += 0 if r.get("has_suggestion") else 1
        if not all(hits):
            ns += 1
            ns_no += 0 if r.get("has_suggestion") else 1
    return {"attack_incidents": n, "attack_incidents_no_suggestion": n_no, "attack_incidents_nonspoof": ns,
            "attack_incidents_nonspoof_no_suggestion": ns_no}


def dispersion(stream, t_lo: float) -> dict:
    """Realised false-positive dispersion of the benign hosts (D3): share of the benign flagged flows (y = 0, p >= t_lo) sent by the top 10%
    of hosts, the index of dispersion (variance / mean) of the hosts' flagged counts, and for the non-noisy hosts the SD of the flagged share
    next to the binomial SD that i.i.d. flows would give."""
    hosts = [h["addr"] for h in stream.hosts]
    n = {a: 0 for a in hosts}
    k = {a: 0 for a in hosts}
    for s, p, y in zip(stream.src, stream.p, stream.y):
        if s in n and y == 0:
            n[s] += 1
            k[s] += p >= t_lo
    cnt = np.array([k[a] for a in hosts], dtype=float)
    out = {"fp_flagged_benign": int(cnt.sum())}
    if cnt.sum() > 0:
        top = max(1, int(round(0.1 * len(hosts))))
        out["fp_top10_share"] = float(np.sort(cnt)[::-1][:top].sum() / cnt.sum())
        out["fp_dispersion_index"] = float(cnt.var(ddof=1) / cnt.mean()) if len(cnt) > 1 else float("nan")
    else:
        out["fp_top10_share"] = out["fp_dispersion_index"] = float("nan")
    nn = [h["addr"] for h in stream.hosts if not h["noisy"] and n[h["addr"]] > 0]
    if len(nn) > 1:
        shares = np.array([k[a] / n[a] for a in nn])
        pbar = sum(k[a] for a in nn) / sum(n[a] for a in nn)
        out["fp_share_sd_nonnoisy"] = float(shares.std(ddof=1))
        out["fp_share_sd_binomial"] = float(np.sqrt(np.mean([pbar * (1 - pbar) / n[a] for a in nn])))
    else:
        out["fp_share_sd_nonnoisy"] = out["fp_share_sd_binomial"] = float("nan")
    return out


def _union_minutes(ivs, T) -> float:
    """Minutes covered by the union of the intervals of each source (a host under two overlapping actions counts once)."""
    by: dict = {}
    for iv in ivs:
        s, e = _clip(iv, T)
        if e > s:
            by.setdefault(iv["src"], []).append((s, e))
    tot = 0
    for lst in by.values():
        lst.sort()
        cs, ce = lst[0]
        for s, e in lst[1:]:
            if s > ce:
                tot += ce - cs
                cs, ce = s, e
            else:
                ce = max(ce, e)
        tot += ce - cs
    return tot / 60000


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
