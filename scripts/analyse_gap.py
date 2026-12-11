"""Apply the decision rules of docs/gap_design.md to results/gap/*.json (no hand-typed numbers).

Study 1: per (protocol, model): diff_seed = effect_ttl - effect_random3; mean + 95% t-interval over seeds;
         Holm-adjusted p-values over the primary family (accuracy, 4 models x 2 protocols).
Study 2: FPR of each official-split variant vs the random-group-split control (95% interval over seeds),
         and default-vs-tuned threshold (paired).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids.stats import mean_ci  # noqa: E402

GAP = ROOT / "results" / "gap"


def holm(pvals: list[float]) -> list[float]:
    order = np.argsort(pvals)
    adj = np.empty(len(pvals))
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(pvals) - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj.tolist()


def study1() -> None:
    rows = []
    for f in sorted(GAP.glob("s1_*.json")):
        d = json.loads(f.read_text())
        for metric in ("accuracy", "f1", "fpr"):
            full = d["full"][metric]
            eff_ttl = d["no_ttl"][metric] - full
            eff_rand = float(np.mean([r[metric] for r in d["random3"]])) - full
            rows.append(dict(protocol=d["protocol"], model=d["model"], seed=d["seed"], metric=metric,
                             effect_ttl=eff_ttl, effect_random=eff_rand, diff=eff_ttl - eff_rand,
                             sttl_rank=d["sttl_rank"]))
    colab = ROOT / "results" / "gap_colab" / "study1_runs.csv"   # per-run table printed from the Colab session
    df = pd.DataFrame(rows)
    if colab.exists():
        df = pd.concat([df, pd.read_csv(colab)[["protocol", "model", "seed", "metric", "effect_ttl", "effect_random", "diff", "sttl_rank"]]], ignore_index=True)
    if df.empty:
        print("study 1: no results yet")
        return
    df.to_csv(GAP / "study1_runs.csv", index=False)
    out = []
    for (proto, model, metric), g in df.groupby(["protocol", "model", "metric"]):
        m, lo, hi = mean_ci(g["diff"])
        n = len(g)
        p = float(sps.ttest_1samp(g["diff"], 0.0).pvalue) if n > 1 and g["diff"].std(ddof=1) > 0 else float("nan")
        out.append(dict(protocol=proto, model=model, metric=metric, n_seeds=n, effect_ttl=g.effect_ttl.mean(),
                        effect_random=g.effect_random.mean(), diff=m, lo=lo, hi=hi, p=p,
                        sttl_rank1_share=float((g.sttl_rank == 1).mean()), median_sttl_rank=float(g.sttl_rank.median())))
    res = pd.DataFrame(out)
    prim = res.metric == "accuracy"
    testable = prim & res.p.notna()
    res["p_holm_primary"] = np.nan
    if testable.any():
        res.loc[testable, "p_holm_primary"] = holm(res.loc[testable, "p"].tolist())
    # decision rule from the design: interval excludes 0 (accuracy/F1 below 0; FPR above 0)
    def verdict(r):
        if pd.isna(r.lo):
            return "not interval-tested (no seed variance)"
        if r.metric == "fpr":
            return "TTL removal differs from random removal" if r.lo > 0 else "not distinguishable from random removal"
        return "TTL removal differs from random removal" if r.hi < 0 else "not distinguishable from random removal"
    res["verdict"] = res.apply(verdict, axis=1)
    res.to_csv(GAP / "study1_summary.csv", index=False)
    print(res.round(4).to_string(index=False))


def study2() -> None:
    rows = []
    for f in sorted(GAP.glob("s2_*.json")):
        d = json.loads(f.read_text())
        for group in ("official_train", "official_clean"):
            for variant, x in d[group].items():
                for rule in ("default", "tuned"):
                    rows.append(dict(model=d["model"], seed=d["seed"], kind=f"{group}:{variant}", rule=rule,
                                     fpr=x[rule]["fpr"], fnr=x[rule]["fnr"], accuracy=x[rule]["accuracy"],
                                     attack_rate=x["attack_rate"]))
        for variant, x in d["control"].items():
            for rule in ("default", "tuned"):
                rows.append(dict(model=d["model"], seed=d["seed"], kind=f"control:{variant}", rule=rule,
                                 fpr=x[rule]["fpr"], fnr=x[rule]["fnr"], accuracy=x[rule]["accuracy"],
                                 attack_rate=x["attack_rate"]))
    colab2 = ROOT / "results" / "gap_colab" / "study2_summary.csv"
    if not rows and not colab2.exists():
        print("study 2: no results yet")
        return
    if not rows:
        res = pd.read_csv(colab2)
        res.to_csv(GAP / "study2_summary.csv", index=False)
        print(res.round(4).to_string(index=False))
        return
    df = pd.DataFrame(rows)
    df.to_csv(GAP / "study2_runs.csv", index=False)
    out = []
    for (model, kind, rule), g in df.groupby(["model", "kind", "rule"]):
        m, lo, hi = mean_ci(g["fpr"])
        out.append(dict(model=model, kind=kind, rule=rule, n_seeds=len(g), fpr=m, fpr_lo=lo, fpr_hi=hi,
                        fnr=g.fnr.mean(), accuracy=g.accuracy.mean(), attack_rate=g.attack_rate.mean()))
    res = pd.DataFrame(out)
    res.to_csv(GAP / "study2_summary.csv", index=False)
    print(res.round(4).to_string(index=False))


if __name__ == "__main__":
    which = sys.argv[1:] or ["1", "2"]
    if "1" in which:
        study1()
    if "2" in which:
        study2()
