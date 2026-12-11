"""Across-seed summaries: mean, 95% t-interval, and paired differences."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def mean_ci(values, level: float = 0.95) -> tuple[float, float, float]:
    v = np.asarray(values, dtype=float)
    m = float(v.mean())
    if len(v) < 2:
        return m, float("nan"), float("nan")
    half = float(stats.t.ppf((1 + level) / 2, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v)))
    return m, m - half, m + half


def summarise(df: pd.DataFrame, metrics: list[str]) -> pd.DataFrame:
    """df has one row per (protocol, model, seed). Returns mean and CI per metric."""
    rows = []
    for (proto, model), g in df.groupby(["protocol", "model"]):
        row = {"protocol": proto, "model": model, "n_seeds": len(g)}
        for m in metrics:
            mean, lo, hi = mean_ci(g[m])
            row[m] = mean
            row[f"{m}_lo"] = lo
            row[f"{m}_hi"] = hi
        rows.append(row)
    return pd.DataFrame(rows)


def paired_differences(df: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Per protocol, every model pair: mean difference (a - b) over shared seeds, with CI."""
    rows = []
    for proto, g in df.groupby("protocol"):
        wide = g.pivot(index="seed", columns="model", values=metric)
        models = sorted(wide.columns)
        for i, a in enumerate(models):
            for b in models[i + 1 :]:
                d = (wide[a] - wide[b]).dropna()
                mean, lo, hi = mean_ci(d)
                rows.append(
                    {
                        "protocol": proto,
                        "metric": metric,
                        "a": a,
                        "b": b,
                        "n": len(d),
                        "diff": mean,
                        "lo": lo,
                        "hi": hi,
                        "distinguishable": bool(lo > 0 or hi < 0),
                    }
                )
    return pd.DataFrame(rows)
