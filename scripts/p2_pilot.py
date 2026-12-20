"""P2-4 pilot: all scenario cells x policies B0-B4 on the CURRENT LIGHT-MODEL pool. *** NON-CONFIRMATORY ***

Purpose (design section 15, step 4): check that the scenario generator produces realistic streams, size the number of seeds, time the engine.
Pilot numbers never go into a paper and no parameter chosen here is carried into development (development re-selects on Paper 1 VAL predictions).
The light model is binary, uncalibrated, has no band and no types (band 0.3/0.7 is the UI constant), was fitted on Protocol B pooled data
(so scoring the official TEST CSV is optimistic), and the pilot has ONE fitted model: a "pilot model seed" only draws a seeded 50% subsample of the pool rows.
Usage: python scripts/p2_pilot.py [--workers 2] [--model-seeds 5] [--scenario-seeds 5]
"""
import argparse, json, os, subprocess, sys, time
from multiprocessing import Pool as MPool
from pathlib import Path

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from ids.p2.baselines import B0, B1, B2, B3, B4  # noqa: E402
from ids.p2.metrics import compute_metrics  # noqa: E402
from ids.p2.pool import build_light_pool, golden_pool  # noqa: E402
from ids.p2.scenarios import CELL_IDS, make_stream  # noqa: E402
from ids.p2.sim import run_stream  # noqa: E402
from ids.p2 import stats_p2 as S  # noqa: E402
from ids.stats import mean_ci  # noqa: E402

OUT = ROOT / "results/paper2/pilot"
BAND = (0.3, 0.7)
KEYS = ["bhb", "bhbr", "benign_host_minutes_blocked", "benign_dropped_share", "benign_limited_share", "benign_hosts_ratelimited", "protected_violations",
        "victims_blocked", "victims", "n_episodes", "containment_rate", "leakage", "leaked_flows", "attack_flows", "mean_afc", "mean_ttc_ms_censored",
        "flagged", "incidents", "workload_ratio", "suggestions", "breaker_trips", "max_concurrent_blocks", "cost_l1", "cost_l10", "cost_l100", "n_flows"]


def policies(tau):
    return [B0(), B1(), B1("corroborate"), B2(tau), B3(tau), B4()]


def work(args):
    model_seed, scen_seeds = args
    base = build_light_pool(OUT / "pool_light.npz")
    tau = base.r95_threshold()
    pool = base.subsample(np.random.default_rng([model_seed, 99]), 0.5)
    golden = golden_pool()
    rows, eps, timing = [], [], []
    for cell in CELL_IDS:
        for ss in scen_seeds:
            if cell == "LEG" and model_seed > 0:
                continue                                    # the legacy generator has no model seed
            t0 = time.time()
            s = make_stream(cell, pool, model_seed, ss, BAND[0], golden=golden)
            tg = time.time() - t0
            for pol in policies(tau):
                t1 = time.time()
                res = run_stream(s, pol, BAND)
                tr = time.time() - t1
                m = compute_metrics(s, res, BAND[0], pol.name)
                row = {k: m.get(k) for k in ("policy", "cell", "model_seed", "scenario_seed")}
                row.update({k: m[k] for k in KEYS})
                ivs = res.out["intervals"]
                hosts = {h["addr"] for h in s.hosts}
                for lv in (2, 3):
                    row[f"hosts_level{lv}"] = len({iv["src"] for iv in ivs if iv["level"] >= lv and iv["effective"] and iv["src"] in hosts})
                row["hosts_level1"] = len({i["src"] for i in res.out["incident_records"] if i["src"] in hosts}) if pol.name == "B4" else None
                row["stream_digest"] = s.digest()[:12]
                rows.append(row)
                for e in m["episodes"]:
                    eps.append({"policy": pol.name, "cell": cell, "model_seed": model_seed, "scenario_seed": ss, **e})
                timing.append({"cell": cell, "policy": pol.name, "model_seed": model_seed, "events": len(s), "gen_s": tg, "run_s": tr})
    return rows, eps, timing


def engine_probe(pool) -> dict:
    """Pure engine.step cost (Python) on a BG stream: events/s and microseconds per event, best of 3."""
    from prevention import Engine, load_config
    s = make_stream("BG", pool, 0, 0, BAND[0])
    ev = [{"t": s.t[i], "src": s.src[i], "dst": s.dst[i], "p": s.p[i], "validated": s.validated[i], "type": None} for i in range(len(s))]
    best = 1e9
    for _ in range(3):
        e = Engine(load_config(None, {**s.engine_overrides(), "band": {"t_lo": BAND[0], "t_hi": BAND[1]}}))
        t0 = time.perf_counter()
        for x in ev:
            e.step(x)
        best = min(best, time.perf_counter() - t0)
    return {"events": len(ev), "seconds": best, "us_per_event": best / len(ev) * 1e6, "events_per_s": len(ev) / best}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--model-seeds", type=int, default=5)
    ap.add_argument("--scenario-seeds", type=int, default=5)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    pool = build_light_pool(OUT / "pool_light.npz")
    probe = engine_probe(pool)
    tasks = [(m, list(range(a.scenario_seeds))) for m in range(a.model_seeds)]
    with MPool(a.workers) as mp:
        parts = mp.map(work, tasks, chunksize=1)
    rows = [r for p in parts for r in p[0]]; eps = [r for p in parts for r in p[1]]; timing = [r for p in parts for r in p[2]]
    df = pd.DataFrame(rows); df.to_csv(OUT / "runs.csv", index=False)
    pd.DataFrame(eps).to_csv(OUT / "episodes.csv", index=False)
    tdf = pd.DataFrame(timing); tdf.to_csv(OUT / "timing_runs.csv", index=False)
    # ---- summary: mean over scenario seeds per model seed, then mean and t interval over model seeds
    summ = []
    for (cell, pol), g in df.groupby(["cell", "policy"]):
        row = {"cell": cell, "policy": pol, "n_streams": len(g)}
        for k in ("bhb", "bhbr", "benign_host_minutes_blocked", "containment_rate", "leakage", "mean_afc", "mean_ttc_ms_censored", "flagged", "incidents",
                  "workload_ratio", "victims_blocked", "protected_violations", "breaker_trips", "max_concurrent_blocks", "cost_l10", "hosts_level2", "hosts_level3"):
            per = g.groupby("model_seed")[k].mean().dropna()
            m, lo, hi = (float(per.mean()), *(mean_ci(per)[1:] if len(per) > 1 else (float("nan"), float("nan")))) if len(per) else (float("nan"),) * 3
            row[k], row[k + "_lo"], row[k + "_hi"] = m, lo, hi
        summ.append(row)
    sm = pd.DataFrame(summ); sm.to_csv(OUT / "summary.csv", index=False)
    # ---- per-flow false-positive structure of the pool and of the hosts
    p = pool
    tau = p.r95_threshold()
    fp = []
    for cls in ["Normal"] + p.types:
        idx = np.flatnonzero(p.cat == cls)
        fp.append({"class": cls, "n": len(idx), "share_ge_0.3": float((p.p[idx] >= 0.3).mean()), "share_ge_0.7": float((p.p[idx] >= 0.7).mean()),
                   f"share_ge_tau_R95_{tau:.3f}": float((p.p[idx] >= tau).mean()), "validated_share": float(p.validated[idx].mean())})
    pd.DataFrame(fp).to_csv(OUT / "fp_structure.csv", index=False)
    # ---- sample-size rule on BHBr (B4 - B1) for BG and NZ
    rule = {}
    for cell in ("BG", "NZ"):
        for ref in ("B1", "B2", "B3"):
            A = df[(df.policy == "B4") & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])["bhbr"]
            B = df[(df.policy == ref) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])["bhbr"]
            d = (A - B).dropna()
            ns = d.groupby(level=0).size().iloc[0]
            means = d.groupby(level=0).mean()
            sw2 = float(d.groupby(level=0).var(ddof=1).mean())
            sb2 = max(0.0, float(means.var(ddof=1)) - sw2 / ns)
            from scipy import stats
            proj = {n: float(stats.t.ppf(0.975, 9) * np.sqrt((sb2 + sw2 / n) / 10)) for n in (20, 50, 200)}
            rule[f"{cell}_B4_minus_{ref}"] = {"mean_diff": float(means.mean()), "sd_model_seed_means": float(means.std(ddof=1)), "sigma_within2": sw2, "sigma_between2": sb2,
                                              "n_scenario_seeds_pilot": int(ns), "projected_half_width_by_n_scenario_seeds": proj, "target_half_width": 0.0125,
                                              "caveat": "between-seed variance reflects pool resampling only; the pilot has one fitted model"}
    (OUT / "sample_size_rule.json").write_text(json.dumps(rule, indent=2))
    wall = time.time() - t0
    gen = tdf.groupby("policy")["run_s"].agg(["mean", "median", "max"]).to_dict("index")
    timing_summary = {"engine_probe_python": probe, "stream_run_seconds_by_policy": gen, "stream_gen_seconds_mean": float(tdf.drop_duplicates(["cell", "model_seed", "events"])["gen_s"].mean()),
                      "mean_events_per_stream": float(tdf.drop_duplicates(["cell", "model_seed", "events"])["events"].mean()), "pilot_wall_seconds": wall,
                      "workers": a.workers, "note": "measured while another session used the same CPU; at most 2 cores used here"}
    (OUT / "timing.json").write_text(json.dumps(timing_summary, indent=2))
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = "unknown"
    (OUT / "MANIFEST.json").write_text(json.dumps({"status": "NON-CONFIRMATORY PILOT", "git_commit_at_run": commit, "model_seeds": a.model_seeds,
                                                   "scenario_seeds": a.scenario_seeds, "band": BAND, "tau_R95_pool": tau, "cells": CELL_IDS,
                                                   "policies": ["B0", "B1", "B1b", "B2", "B3", "B4"], "n_rows": len(df), "wall_seconds": wall}, indent=2))
    (OUT / "README.md").write_text("# PILOT: NON-CONFIRMATORY\n\nLight-model pool (binary, uncalibrated, fitted on Protocol B pooled data), band 0.3/0.7, one fitted model; "
                                   "a 'pilot model seed' only subsamples 50% of the pool rows. These numbers check generator realism, size the seeds and time the engine. "
                                   "They never go into a paper, and no parameter chosen here is carried into development.\n")
    print(sm[sm.cell.isin(["BG", "NZ", "B30", "MIX", "SP_V5_R10", "E3"])][["cell", "policy", "bhb", "bhbr", "leakage", "containment_rate", "incidents", "flagged", "workload_ratio"]].round(3).to_string(index=False))
    print(json.dumps(timing_summary, indent=1))


if __name__ == "__main__":
    main()
