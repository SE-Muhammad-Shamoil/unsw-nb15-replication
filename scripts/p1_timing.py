"""Step-0 timing probe for Paper 1: fit time and peak RAM of every model/config the design uses.

Each config runs in its own child process on ONE representative FIT split (Protocol A, dev seed 100,
full data, FIT = 60% of the official train), so ru_maxrss of the child is that config's peak RAM
(data preparation included; the prepare-only child gives the floor). Output: results/paper1/timing_probe.json.

    python scripts/p1_timing.py            # run all probes (about 15-30 min), then write the estimate
    python scripts/p1_timing.py --estimate # recompute the estimate from the existing json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "results" / "paper1" / "timing_probe.json"
N_JOBS = 6

# (label, model, variant). tune configs chosen after inspecting ids.pipeline.tune_params (see main()).
BASE = [
    ("prepare_only", None, None),
    ("gaussian_nb/multi", "gaussian_nb", "multi"),
    ("decision_tree/multi", "decision_tree", "multi"),
    ("mlp/multi", "mlp", "multi"),
    ("xgboost/bin", "xgboost", "bin"),
    ("xgboost/multi", "xgboost", "multi"),
    ("xgboost/multi-sqrt", "xgboost", "multi-sqrt"),
    ("xgboost/multi-smote", "xgboost", "multi-smote"),
    ("xgboost/hier", "xgboost", "hier"),
    ("catboost/multi", "catboost", "multi"),
]


def child(model: str | None, variant: str | None, shap_rows: int = 0) -> None:
    from ids import pipeline

    t0 = time.perf_counter()
    prep = pipeline.prepare("A", 100)
    out = {"prepare_seconds": time.perf_counter() - t0, "n_fit": len(prep.X["fit"]), "n_features": prep.X["fit"].shape[1]}
    if model:
        _, info, mods = pipeline.fit_predict(prep, model, variant, 100, n_jobs=N_JOBS, root=ROOT)
        out.update(fit_predict_seconds=info["fit_seconds"], n_fit_rows=info["n_fit_rows"])
        if shap_rows and model == "xgboost":
            from ids import explain

            t1 = time.perf_counter()
            c = explain.contribs(mods["main"], prep.X["val"][:shap_rows])
            out["shap_seconds"] = time.perf_counter() - t1
            out["shap_rows"] = int(shap_rows)
            out["shap_shape"] = list(c.shape)
    import resource

    out["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # this child only
    print("RESULT " + json.dumps(out), flush=True)


def probe(label: str, model, variant, shap_rows: int = 0) -> dict:
    cmd = [sys.executable, __file__, "--child", model or "-", variant or "-", "--shap-rows", str(shap_rows)]
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = p.communicate()
    res = {"label": label, "returncode": p.returncode, "wall_seconds": time.perf_counter() - t0}
    for line in out.splitlines():
        if line.startswith("RESULT "):
            res.update(json.loads(line[7:]))
    if p.returncode != 0:
        res["stderr_tail"] = err[-600:]
    return res


def estimate(r: dict) -> dict:
    """Compute the §7 block estimates from measured seconds (explicit assumptions in the output)."""
    t = {k: v["fit_predict_seconds"] for k, v in r["configs"].items() if "fit_predict_seconds" in v}
    prep = r["configs"]["prepare_only"]["prepare_seconds"]
    xm, xb = t["xgboost/multi"], t["xgboost/bin"]
    tune_x = [r["tune_configs"][k]["fit_predict_seconds"] for k in r["tune_configs"] if k.startswith("xgboost")]
    tune_c = [r["tune_configs"][k]["fit_predict_seconds"] for k in r["tune_configs"] if k.startswith("catboost")]
    mean = lambda v: sum(v) / len(v)
    sum_frac = 0.05 + 0.10 + 0.25 + 0.50 + 0.75 + 1.0
    lc = 8 * (sum_frac * xm + 6 * prep)
    i1_split = (t["decision_tree/multi"] + t["gaussian_nb/multi"] + t["mlp/multi"] + xm + t["xgboost/multi-sqrt"]
                + t["xgboost/multi-smote"] + t["xgboost/multi-sqrt"] + t["xgboost/hier"] + t["catboost/multi"])
    # note: "balanced" weights cost the same as "sqrt"; the I1 list is none, sqrt, balanced, SMOTE-NC, hier, DT, GNB, MLP, CatBoost
    i1 = 6 * (i1_split + prep) + 12 * mean(tune_x) + 8 * mean(tune_c)
    i23 = 6 * (xm + prep)
    shap = r["configs"].get("xgboost/multi+shap", {}).get("shap_seconds", 0.0)
    i4 = 6 * (13 * (xm + prep * 0) + shap + prep)  # 13 fits per split; compact fits are narrower, so this is an upper bound
    conf_split = 2 * xb + 7 * xm + t["decision_tree/multi"] + t["gaussian_nb/multi"] + t["mlp/multi"] + t["catboost/multi"] + prep
    conf = 20 * conf_split
    blocks = {"learning_curve": lc, "I1": i1, "I2_I3_V2": i23, "I4": i4, "confirmatory": conf}
    return {
        "assumptions": [
            "Times scale linearly with FIT rows (learning-curve fractions).",
            "Block counts follow design note section 7 (48 / 75 / 6 / 78 / 260 fits); I1 tuning = 12 XGBoost + 8 CatBoost configs on one split, "
            "costed at the mean of the measured tune configs.",
            "I4 compact fits are costed at full-width XGBoost multi time (upper bound); SHAP costed once per split on 5,000 rows.",
            "Confirmatory per (protocol, seed): 2 binary XGB + 7 multi XGB (L2, compact, 5 random-k) + DT + GNB + MLP + CatBoost = 13 fits; 20 splits.",
            "Run one job at a time with n_jobs=6; two concurrent jobs share the 12 cores and the ~7 GB RAM.",
            "Protocol B prepare time and fit time are taken equal to A (B has 108k pooled-train rows after dedup, i.e. less data than A, so this is conservative).",
        ],
        "block_seconds": blocks,
        "block_hours": {k: v / 3600 for k, v in blocks.items()},
        "total_hours": sum(blocks.values()) / 3600,
        "confirmatory_catboost_mlp_hours": 20 * (t["catboost/multi"] + t["mlp/multi"]) / 3600,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--child", nargs=2)
    ap.add_argument("--shap-rows", type=int, default=0)
    ap.add_argument("--estimate", action="store_true")
    a = ap.parse_args()
    if a.child:
        m, v = (None if x == "-" else x for x in a.child)
        child(m, v, a.shap_rows)
        return
    if a.estimate:
        r = json.loads(OUT.read_text())
        r["estimate"] = estimate(r)
        OUT.write_text(json.dumps(r, indent=1))
        print(json.dumps(r["estimate"]["block_hours"], indent=1), r["estimate"]["total_hours"])
        return

    from ids import pipeline

    r = {"machine": {"cpu_count": os.cpu_count(), "platform": platform.platform(), "n_jobs": N_JOBS,
                     "loadavg_at_start": os.getloadavg(),
                     "mem_total_gb": int(next(l for l in open("/proc/meminfo") if l.startswith("MemTotal")).split()[1]) / 1e6,
                     "mem_available_gb_at_start": int(next(l for l in open("/proc/meminfo") if l.startswith("MemAvailable")).split()[1]) / 1e6},
         "split": "Protocol A, seed 100, full data, FIT = 60% of official train", "configs": {}, "tune_configs": {}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for label, m, v in BASE:
        print("probe", label, flush=True)
        r["configs"][label] = probe(label, m, v)
        print("  ", {k: (round(x, 2) if isinstance(x, float) else x) for k, x in r["configs"][label].items() if k != "stderr_tail"}, flush=True)
        OUT.write_text(json.dumps(r, indent=1))
    print("probe xgboost/multi+shap", flush=True)
    r["configs"]["xgboost/multi+shap"] = probe("xgboost/multi+shap", "xgboost", "multi", shap_rows=5000)
    # tuning configs: lightest, median and heaviest of the 12 XGBoost and 8 CatBoost, by a cost proxy
    for model, n, proxy in (("xgboost", 12, lambda p: p["n_estimators"] * p["max_depth"]),
                            ("catboost", 8, lambda p: p["iterations"] * 2 ** min(p["depth"], 8))):
        order = sorted(range(n), key=lambda j: proxy(pipeline.tune_params(model, j)))
        for j in (order[0], order[n // 2], order[-1]):
            label = f"{model}/multi-tune{j}"
            print("probe", label, pipeline.tune_params(model, j), flush=True)
            r["tune_configs"][label] = probe(label, model, f"multi-tune{j}")
            r["tune_configs"][label]["params"] = pipeline.tune_params(model, j)
            OUT.write_text(json.dumps(r, indent=1))
    r["peak_rss_mb_max_over_all_children"] = max(c.get("peak_rss_mb", 0) for c in list(r["configs"].values()) + list(r["tune_configs"].values()))
    r["estimate"] = estimate(r)
    OUT.write_text(json.dumps(r, indent=1))
    print(json.dumps(r["estimate"]["block_hours"], indent=1), r["estimate"]["total_hours"])


if __name__ == "__main__":
    main()
