"""Evaluate the dry-run response policy on seeded mock traffic (paper 2). Writes results/monitor/{runs,summary}.csv.

Mock traffic = real golden-file flows (held-out side of the exported light model) with invented documentation-range addresses.
Variants: the shipped policy, and the same policy with burst escalation switched off (min_alerts too high to reach).
"""
import copy, json, random, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from monitor import Monitor, Policy  # noqa: E402
from scoring import LightModel  # noqa: E402
from ids.stats import mean_ci  # noqa: E402

model = LightModel.load(ROOT / "ml-service/model/light_model.json")
rows = json.loads((ROOT / "ml-service/model/golden.json").read_text())["rows"]
for r in rows:
    r["p"] = model.predict(r["flow"])
normal = [r for r in rows if r["attack_cat"] == "Normal"]
attack = [r for r in rows if r["attack_cat"] != "Normal"]
base_spec = json.loads((ROOT / "ml-service/model/policy.json").read_text())
RATE, TICKS, BURST_LEN = 4.0, 800, 12


def run(seed: int, spec: dict, corroborate: bool = False) -> dict:
    rng = random.Random(seed)
    mon = Monitor(Policy(spec))
    bursts, burst_left, cur = [], 0, None
    normal_sources, blocked_normal, atk_flows, atk_alert, norm_flows, norm_alert = set(), set(), 0, 0, 0, 0
    for i in range(TICKS):
        t = i / RATE
        if burst_left == 0 and rng.random() < 0.02:
            burst_left = BURST_LEN
            cur = {"start": i, "src": f"198.51.100.{rng.randint(10, 12)}", "n": 0, "alerted": False, "block_at": None}
            bursts.append(cur)
        if burst_left:
            r, src, burst_left = rng.choice(attack), cur["src"], burst_left - 1
        else:
            r, src = rng.choice(normal), f"192.0.2.{rng.randint(1, 40)}"
        ev = mon.ingest(src, r["p"], t)
        is_alert = ev["level"] in ("alert", "critical")
        has_block = any(a["id"] == "block" for a in ev["actions"])
        if corroborate and has_block:  # exploratory offline variant: block only after a second alert (or an escalation)
            has_block = ev["escalated"] or len(mon._alerts.get(src, [])) >= 2
        if src.startswith("198.51.100."):
            atk_flows += 1; atk_alert += is_alert
            cur["n"] += 1
            cur["alerted"] |= is_alert
            if has_block and cur["block_at"] is None:
                cur["block_at"] = cur["n"]
        else:
            normal_sources.add(src); norm_flows += 1; norm_alert += is_alert
            if has_block:
                blocked_normal.add(src)
    blocked = [b for b in bursts if b["block_at"]]
    return dict(seed=seed, bursts=len(bursts), bursts_alerted=sum(b["alerted"] for b in bursts), bursts_blocked=len(blocked),
                mean_flows_to_block=(sum(b["block_at"] for b in blocked) / len(blocked)) if blocked else float("nan"),
                attack_flow_alert_rate=atk_alert / max(atk_flows, 1), normal_flow_alert_rate=norm_alert / max(norm_flows, 1),
                normal_sources_blocked=len(blocked_normal), normal_sources=len(normal_sources))


out = []
VARIANTS = (("shipped policy", base_spec, False),
            ("no burst escalation", {**copy.deepcopy(base_spec), "burst": {"window_s": 10, "min_alerts": 10**6}}, False),
            ("block after 2nd alert (exploratory)", base_spec, True))
for name, spec, corr in VARIANTS:
    for seed in range(20):
        r = run(seed, spec, corr); r["variant"] = name; out.append(r)
df = pd.DataFrame(out)
(ROOT / "results/monitor").mkdir(parents=True, exist_ok=True)
df.to_csv(ROOT / "results/monitor/runs.csv", index=False)
summ = []
for name, g in df.groupby("variant"):
    row = {"variant": name, "n_seeds": len(g), "flows_per_run": TICKS, "model_accuracy_on_mock_pool": float(
        sum((r["p"] >= 0.5) == (r["attack_cat"] != "Normal") for r in rows) / len(rows))}
    for c in ("bursts", "bursts_alerted", "bursts_blocked", "mean_flows_to_block", "attack_flow_alert_rate", "normal_flow_alert_rate", "normal_sources_blocked"):
        m, lo, hi = mean_ci(g[c].dropna()); row[c], row[c + "_lo"], row[c + "_hi"] = m, lo, hi
    summ.append(row)
pd.DataFrame(summ).to_csv(ROOT / "results/monitor/summary.csv", index=False)
print(pd.DataFrame(summ)[["variant", "bursts", "bursts_alerted", "bursts_blocked", "mean_flows_to_block", "attack_flow_alert_rate", "normal_flow_alert_rate", "normal_sources_blocked"]].round(3).to_string(index=False))
