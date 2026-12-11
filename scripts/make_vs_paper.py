"""Compare our Protocol A results with the paper's Table 4 using the pre-stated rule
(docs/replication_spec.md): 'consistent' if the paper's value lies inside our 95% CI
or within +-1 percentage point of our mean; otherwise 'not replicated' with the gap.

Caveat written into the output: for deterministic models on Protocol A (the split never
changes) the across-seed CI can be zero-width. That reflects no randomness, not precision.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
claims = json.loads((ROOT / "results" / "paper_claims.json").read_text())
tol = claims["tolerance_pp_for_rounded_values"] / 100
summ = pd.read_csv(ROOT / "results" / "replication" / "summary.csv")
runs = pd.read_csv(ROOT / "results" / "replication" / "all_runs.csv")

rows = []
for model, vals in claims["models"].items():
    for metric, paper in vals.items():
        for proto in ["A", "B"]:
            r = summ[(summ.protocol == proto) & (summ.model == model)]
            if r.empty:
                continue
            r = r.iloc[0]
            mean, lo, hi = r[metric], r[f"{metric}_lo"], r[f"{metric}_hi"]
            inside = pd.notna(lo) and lo <= paper <= hi
            near = abs(mean - paper) <= tol
            verdict = "consistent" if (inside or near) else f"not replicated (gap {100 * (mean - paper):+.1f} pp)"
            n_unique = runs[(runs.protocol == proto) & (runs.model == model)][metric].round(10).nunique()
            rows.append(
                dict(protocol=proto, model=model, metric=metric, paper=paper, ours_mean=mean,
                     ours_lo=lo, ours_hi=hi, n_seeds=int(r.n_seeds), distinct_values_across_seeds=n_unique,
                     verdict=verdict if proto == "A" else "n/a (different test set; shown for reference)")
            )
out = pd.DataFrame(rows)
out.to_csv(ROOT / "results" / "replication" / "vs_paper.csv", index=False)
a = out[(out.protocol == "A") & (out.metric.isin(["accuracy", "f1"]))]
print(a[["model", "metric", "paper", "ours_mean", "ours_lo", "ours_hi", "distinct_values_across_seeds", "verdict"]].round(4).to_string(index=False))
sys.exit(0)
