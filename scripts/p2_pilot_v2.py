"""P2-4e pilot v2 (design v1.1). *** NON-CONFIRMATORY ***  Same light pool as pilot v1.
Reads only: invariant results (protected-source violations, I9 on SP cells), realised false-positive dispersion of generator v2
against BG-v1, timing. No parameter may be changed after reading it except to fix a bug (dated deviation).
Usage: python scripts/p2_pilot_v2.py [--model-seeds 5] [--scenario-seeds 5]"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service"))
sys.path.insert(0, str(ROOT / "src"))
from ids.p2.baselines import B0, B1, B2, B3, B4  # noqa: E402
from ids.p2.metrics import compute_metrics, dispersion  # noqa: E402
from ids.p2.pool import build_light_pool, golden_pool  # noqa: E402
from ids.p2.scenarios import ALL_CELLS, make_stream  # noqa: E402
from ids.p2.sim import run_stream, i9_check  # noqa: E402

OUT = ROOT / "results/paper2/pilot_v2"
BAND = (0.3, 0.7)
KEYS = ["bhb", "bhbr", "bfl", "protected_violations", "victims_blocked", "victims", "containment_rate", "leakage", "flagged", "incidents",
        "workload_ratio", "suggestions", "breaker_trips", "max_concurrent_blocks", "n_flows", "attack_incidents", "attack_incidents_no_suggestion",
        "mean_tta2_ms_censored", "mean_tta3_ms_censored"]
ARMS = {"BG": ["A1", "A2w", "A2s", "A9"], "NZ": ["A1", "A9"], "B30": ["A1"], "MIX": ["A1", "A9"], "SP_V5_R10": ["A3", "A3-v1", "A9"],
        "SPV_V20_R10": ["A9"], "E3": ["A6", "A7", "A6+A7"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-seeds", type=int, default=5)
    ap.add_argument("--scenario-seeds", type=int, default=5)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    base = build_light_pool(ROOT / "results/paper2/pilot/pool_light.npz")
    tau = base.r95_threshold()
    golden = golden_pool()
    rows, disp, i9s, timing = [], [], [], []
    for ms in range(a.model_seeds):
        pool = base.subsample(np.random.default_rng([ms, 99]), 0.5)
        for cell in ALL_CELLS:
            if cell == "LEG" and ms > 0:
                continue
            for ss in range(a.scenario_seeds):
                tg = time.time()
                s = make_stream(cell, pool, ms, ss, BAND[0], golden=golden)
                tg = time.time() - tg
                if cell in ("BG", "BG-v1", "NZ", "B30", "MIX"):
                    dd = dispersion(s, BAND[0])
                    disp.append({"cell": cell, "model_seed": ms, "scenario_seed": ss, **{k: v for k, v in dd.items() if np.isscalar(v)}})
                pols = [B0(), B1(), B1("corroborate"), B2(tau), B3(tau), B4()] + [B4(arm=x) for x in ARMS.get(cell, [])]
                b0_leaked = None
                for pol in pols:
                    t1 = time.time()
                    res = run_stream(s, pol, BAND)
                    tr = time.time() - t1
                    m = compute_metrics(s, res, BAND[0], pol.name, b0_leaked=b0_leaked)
                    if pol.name == "B0":
                        b0_leaked = m.get("leaked_flows")
                    rows.append({"policy": pol.name, "cell": cell, "model_seed": ms, "scenario_seed": ss, **{k: m.get(k) for k in KEYS + ["rl_pp"]}})
                    timing.append({"cell": cell, "policy": pol.name, "events": len(s), "gen_s": tg, "run_s": tr})
                if cell.startswith("SP_"):
                    r = i9_check(s, lambda: B4(), BAND)
                    i9s.append({"cell": cell, "model_seed": ms, "scenario_seed": ss, **r})
        print("model seed", ms, "done", round(time.time() - t0), "s", flush=True)
        pd.DataFrame(rows).to_csv(OUT / "runs.csv", index=False)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "runs.csv", index=False)
    d = pd.DataFrame(disp)
    d.to_csv(OUT / "dispersion_runs.csv", index=False)
    ds = d.groupby("cell").mean(numeric_only=True).drop(columns=["model_seed", "scenario_seed"])
    ds.to_csv(OUT / "dispersion_summary.csv")
    i = pd.DataFrame(i9s)
    i.to_csv(OUT / "i9_runs.csv", index=False)
    summ = {"n_i9_streams": int(len(i)), "i9_pass": int(i.i9_pass.sum()) if len(i) else 0,
            "spoof_attributable_victim_blocks": int(i.spoof_attributable_victim_blocks.sum()) if len(i) else 0}
    summ["protected_violations_B4_total"] = int(df[df.policy.str.startswith("B4")].protected_violations.fillna(0).sum())
    df.groupby(["cell", "policy"]).mean(numeric_only=True).drop(columns=["model_seed", "scenario_seed"]).to_csv(OUT / "summary.csv")
    t = pd.DataFrame(timing)
    summ["run_seconds_mean_by_policy"] = t.groupby("policy").run_s.mean().to_dict()
    summ["gen_seconds_mean"] = float(t.gen_s.mean())
    summ["wall_seconds"] = time.time() - t0
    (OUT / "invariants_timing.json").write_text(json.dumps(summ, indent=1))
    (OUT / "README.md").write_text("# PILOT v2: NON-CONFIRMATORY (design v1.1, light-model pool, band 0.3/0.7). Reads only invariants, dispersion and timing.\n")
    print(json.dumps(summ, indent=1))
    print(ds.round(3).to_string())


if __name__ == "__main__":
    main()
