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


# ---------------------------------------------------------------- Paper 1 analysis helpers
def holm(p) -> np.ndarray:
    """Holm-Bonferroni adjusted p-values (step-down, monotone, capped at 1)."""
    p = np.asarray(p, dtype=float)
    o = np.argsort(p)
    adj = np.empty_like(p)
    run = 0.0
    for r, i in enumerate(o):
        run = max(run, (len(p) - r) * p[i])
        adj[i] = min(1.0, run)
    return adj


def wilcoxon_p(d) -> float:
    """Two-sided Wilcoxon signed-rank p on paired differences (NaN if all zero or n < 2)."""
    d = np.asarray(d, dtype=float)
    d = d[np.isfinite(d)]
    if len(d) < 2 or np.all(d == 0):
        return float("nan")
    return float(stats.wilcoxon(d).pvalue)


def cluster_bootstrap_ratio_diff(groups, num_a, den_a, num_b, den_b, n_boot: int = 2000, seed: int = 0,
                                 level: float = 0.95) -> tuple[float, float, float]:
    """Cluster bootstrap over rows (resampling whole groups) of  ratio_a - ratio_b  where
    ratio_x = sum(num_x) / sum(den_x). Arrays are per row, shape (n,) or (S, n) for S paired runs that
    share the same rows (e.g. seeds on a fixed test set); with S runs the statistic is the mean over runs
    of the per-run difference. Returns (estimate, lo, hi)."""
    groups = np.asarray(groups)
    _, gi = np.unique(groups, return_inverse=True)
    G = gi.max() + 1

    def per_group(x):
        x = np.atleast_2d(np.asarray(x, dtype=float))
        return np.stack([np.bincount(gi, weights=r, minlength=G) for r in x])  # (S, G)

    na, da, nb, db = (per_group(x) for x in (num_a, den_a, num_b, den_b))

    def stat(w):  # w: (B, G) group multiplicities
        with np.errstate(divide="ignore", invalid="ignore"):
            ra = (w @ na.T) / (w @ da.T)
            rb = (w @ nb.T) / (w @ db.T)
        return np.nanmean(ra - rb, axis=1)

    est = float(stat(np.ones((1, G)))[0])
    rng = np.random.default_rng(seed)
    w = rng.multinomial(G, np.full(G, 1.0 / G), size=n_boot).astype(float)
    b = stat(w)
    a = (1 - level) / 2
    return est, float(np.nanquantile(b, a)), float(np.nanquantile(b, 1 - a))


def classify(kind: str, lo: float, hi: float, p_holm: float, delta: float = 0.0, margin: float = 0.0,
             alpha: float = 0.05) -> str:
    """Mechanical verdict from a paired interval (design section 5, 'what counts as improvement').

    kind 'lower'  : the hypothesis is that the quantity DROPS (ECE, NLL, error): supported if the interval
                    lies below -delta and Holm p < alpha; 'small' if it lies below 0 (Holm-significant) but not below -delta;
                    'worse' if the interval lies above 0; else 'not distinguishable'.
    kind 'noninf' : non-inferiority vs `margin` (<0): supported if lo >= margin and Holm p < alpha;
                    'inferior' if hi < margin; else 'not shown'.
    """
    if kind == "lower":
        if hi < -delta and p_holm < alpha:
            return "supported"
        if hi < 0 and p_holm < alpha:
            return "small"
        if lo > 0:
            return "worse"
        return "not distinguishable"
    if kind == "noninf":
        if lo >= margin and p_holm < alpha:
            return "supported"
        if hi < margin:
            return "inferior"
        return "not shown"
    raise ValueError(kind)
