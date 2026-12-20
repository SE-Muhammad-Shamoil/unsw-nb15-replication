"""Reproduce results/monitor/summary.csv (Phase 1) with the Paper 2 generator and simulator (done-criterion (c))."""
from __future__ import annotations

import pandas as pd

from ids.stats import mean_ci
from .baselines import B1
from .scenarios import legacy_stream
from .sim import run_stream

VARIANTS = (("shipped policy", "shipped"), ("no burst escalation", "no_escalation"), ("block after 2nd alert (exploratory)", "corroborate"))


def legacy_run(variant: str, seed: int, golden) -> dict:
    s = legacy_stream(seed, golden)
    pol = B1(variant)
    res = run_stream(s, pol)
    alerts = {(t, src) for t, src in res.out["incident_events"]}
    atk = [f for f in res.flows if f[3] == 1]
    nor = [f for f in res.flows if f[3] == 0]
    first_block: dict[int, int] = {}
    ep_first_seq = {e["id"]: min(f[0] for f in res.flows if f[4] == e["id"]) for e in res.episodes}
    ep_of_seq = {f[0]: f[4] for f in res.flows}
    for t, src, seq in pol.block_events:
        e = ep_of_seq.get(seq, -1)
        if e >= 0 and e not in first_block:
            first_block[e] = seq - ep_first_seq[e] + 1
    benign_blocked = {src for t, src, seq in pol.block_events if ep_of_seq.get(seq, -1) < 0}
    alerted = {e["id"] for e in res.episodes if any((f[1], f[2]) in alerts for f in res.flows if f[4] == e["id"])}
    return dict(seed=seed, bursts=len(res.episodes), bursts_alerted=len(alerted), bursts_blocked=len(first_block),
                mean_flows_to_block=(sum(first_block.values()) / len(first_block)) if first_block else float("nan"),
                attack_flow_alert_rate=sum((f[1], f[2]) in alerts for f in atk) / max(len(atk), 1),
                normal_flow_alert_rate=sum((f[1], f[2]) in alerts for f in nor) / max(len(nor), 1),
                normal_sources_blocked=len(benign_blocked))


def legacy_summary(n_seeds: int = 20) -> pd.DataFrame:
    from .pool import golden_pool
    golden = golden_pool()
    rows = []
    for name, v in VARIANTS:
        g = pd.DataFrame([legacy_run(v, s, golden) for s in range(n_seeds)])
        row = {"variant": name}
        for c in ("bursts", "bursts_alerted", "bursts_blocked", "mean_flows_to_block", "attack_flow_alert_rate", "normal_flow_alert_rate", "normal_sources_blocked"):
            m, lo, hi = mean_ci(g[c].dropna())
            row[c], row[c + "_lo"], row[c + "_hi"] = m, lo, hi
        rows.append(row)
    return pd.DataFrame(rows)
