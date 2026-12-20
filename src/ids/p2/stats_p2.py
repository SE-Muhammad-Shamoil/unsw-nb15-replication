"""Statistics helpers for Paper 2 (design section 5.6): paired t over model-seed means, clustered bootstrap, Wilcoxon, Wilson,
exact one-sided bounds, Holm, restricted mean (Kaplan-Meier), practical-margin verdicts, and the stream-count rule."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def wilson(k: int, n: int, level: float = 0.95) -> tuple[float, float, float]:
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    z = stats.norm.ppf((1 + level) / 2)
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return ph, max(0.0, c - h), min(1.0, c + h)


def clopper_lower(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided exact (Clopper-Pearson) lower bound on a proportion."""
    if n == 0 or k == 0:
        return 0.0
    return float(stats.beta.ppf(alpha, k, n - k + 1))


def holm(pvals) -> np.ndarray:
    """Holm-Bonferroni adjusted p-values (monotone, capped at 1), in the input order."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * p[i])
        adj[i] = min(1.0, run)
    return adj


def km_restricted_mean(times, observed, horizon: float) -> float:
    """Restricted mean survival time up to `horizon` (Kaplan-Meier area). observed=False means right-censored."""
    t = np.asarray(times, dtype=float)
    d = np.asarray(observed, dtype=bool)
    if len(t) == 0:
        return float("nan")
    order = np.argsort(t, kind="stable")
    t, d = t[order], d[order]
    surv, area, prev, n_at = 1.0, 0.0, 0.0, len(t)
    i = 0
    while i < len(t) and t[i] < horizon:
        ti = t[i]
        area += surv * (ti - prev)
        deaths = cnt = 0
        while i < len(t) and t[i] == ti:
            deaths += int(d[i]); cnt += 1; i += 1
        if deaths:
            surv *= 1 - deaths / n_at
        n_at -= cnt
        prev = ti
    area += surv * (horizon - prev)
    return float(area)


def model_seed_means(df: pd.DataFrame, metric: str, policy: str, cell: str) -> pd.Series:
    """Mean over scenario seeds of one model seed: the unit of analysis (the 10 model seeds are the independent replicates)."""
    g = df[(df["policy"] == policy) & (df["cell"] == cell)]
    return g.groupby("model_seed")[metric].mean()


def _paired_stats(d: pd.Series, out: dict, level: float, n_boot: int, seed: int) -> dict:
    """Inference on per-stream paired values d (index: model_seed, scenario_seed): t over model-seed means, clustered bootstrap, Wilcoxon."""
    per_model = d.groupby(level=0).mean()
    m = len(per_model)
    mean = float(per_model.mean())
    out.update({"n_model_seeds": m, "n_streams": len(d), "diff": mean})
    if m >= 2:
        sd = float(per_model.std(ddof=1))
        half = float(stats.t.ppf((1 + level) / 2, m - 1) * sd / np.sqrt(m))
        out.update(lo=mean - half, hi=mean + half, sd=sd, p=float(stats.ttest_1samp(per_model, 0.0).pvalue) if sd > 0 else (0.0 if mean != 0 else 1.0))
        rng = np.random.default_rng(seed)
        groups = [g.to_numpy() for _, g in d.groupby(level=0)]
        boots = []
        for _ in range(n_boot):
            pick = rng.integers(0, m, size=m)
            boots.append(np.mean([rng.choice(groups[i], size=len(groups[i])).mean() for i in pick]))
        out["boot_lo"], out["boot_hi"] = (float(x) for x in np.quantile(boots, [(1 - level) / 2, 1 - (1 - level) / 2]))
        try:
            out["wilcoxon_p"] = float(stats.wilcoxon(per_model).pvalue) if np.any(per_model != 0) else 1.0
        except ValueError:
            out["wilcoxon_p"] = float("nan")
    else:
        out.update(lo=float("nan"), hi=float("nan"), sd=float("nan"), p=float("nan"), boot_lo=float("nan"), boot_hi=float("nan"), wilcoxon_p=float("nan"))
    return out


def paired_diff(df: pd.DataFrame, metric: str, a: str, b: str, cell: str, level: float = 0.95, n_boot: int = 2000, seed: int = 0) -> dict:
    """a - b on the same streams. t interval over model-seed means (t_{m-1}); clustered paired bootstrap; Wilcoxon signed-rank."""
    A = df[(df.policy == a) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
    B = df[(df.policy == b) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
    d = (A - B).dropna()
    return _paired_stats(d, {"cell": cell, "metric": metric, "a": a, "b": b}, level, n_boot, seed)


def paired_combo(df: pd.DataFrame, metric: str, coefs: dict, cell: str, level: float = 0.95, n_boot: int = 2000, seed: int = 0) -> dict:
    """Paired linear contrast sum_k coefs[k] * metric(policy k) on the same streams (same inference as paired_diff)."""
    d = None
    for pol, c in coefs.items():
        x = df[(df.policy == pol) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
        d = c * x if d is None else d.add(c * x, fill_value=np.nan)
    return _paired_stats(d.dropna(), {"cell": cell, "metric": metric, "coefs": dict(coefs)}, level, n_boot, seed)


E3_CONTRASTS = {                                   # Deviation D6: the 2 x 2 factorial on E3 (relative leakage, percentage points)
    "H5_memory_given_long_window": {"B4": 1, "A6": -1},               # RL(B4) - RL(A6): primary, expected possibly null
    "memory_isolated": {"A7": 1, "A6A7": -1},                          # RL(A7) - RL(A6+A7): descriptive
    "interaction": {"A6": 1, "B4": -1, "A6A7": -1, "A7": 1},           # [RL(A6)-RL(B4)] - [RL(A6+A7)-RL(A7)]: descriptive
}


def e3_contrasts(df: pd.DataFrame, metric: str = "rl_pp", cell: str = "E3", **kw) -> dict:
    return {k: paired_combo(df, metric, c, cell, **kw) for k, c in E3_CONTRASTS.items()}


def episode_km(ep: pd.DataFrame, horizon: float) -> float:
    """Restricted mean of TTC_eff (D5, H2) from an episodes table with columns ttc_ms and contained (not contained = right-censored)."""
    return km_restricted_mean(ep["ttc_ms"], ep["contained"], horizon)


def token_bucket_pass_share(rate_per_s: float, interval_s: float = 5.0) -> float:
    """D4: share of a Poisson host's flows that pass a 'one flow per interval' bucket while it is limited: 1 / (1 + interval * rate)
    (renewal argument: a pass, then `interval` seconds of refusals, then an exponential wait with mean 1 / rate)."""
    return 1.0 / (1.0 + interval_s * rate_per_s)


def i9_summary(flags, level: float = 0.95) -> dict:
    """I9 over many SP streams: passes, n, and the exact two-sided Clopper-Pearson interval of the pass share."""
    f = np.asarray(flags, dtype=bool)
    n, k = len(f), int(f.sum())
    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - a, k + 1, n - k))
    return {"n": n, "passed": k, "all_pass": bool(k == n), "share": k / n if n else float("nan"), "lo": lo, "hi": hi}


def adjusted_interval(per_model, m_tests: int, level: float = 0.95) -> tuple[float, float]:
    """Holm-style simultaneous interval: the t interval at level 1 - alpha/m (conservative)."""
    v = np.asarray(per_model, dtype=float)
    n = len(v)
    if n < 2:
        return float("nan"), float("nan")
    alpha = (1 - level) / m_tests
    half = float(stats.t.ppf(1 - alpha / 2, n - 1) * v.std(ddof=1) / np.sqrt(n))
    return float(v.mean() - half), float(v.mean() + half)


def verdict(lo: float, hi: float, margin: float, lower_is_better: bool = True) -> str:
    """'improvement' if the interval excludes zero favourably AND its near end exceeds the practical margin;
    'small' if favourable and excludes zero but not beyond the margin; 'worse' mirrored; otherwise 'not distinguishable'."""
    if np.isnan(lo) or np.isnan(hi):
        return "not distinguishable"
    fav_lo, fav_hi = (-hi, -lo) if lower_is_better else (lo, hi)    # favourable direction is positive
    if fav_lo > 0:
        return "improvement" if fav_lo >= margin else "small"
    if fav_hi < 0:
        return "worse" if -fav_hi >= margin else "small (worse)"
    return "not distinguishable"


def stream_count_rule(per_model_diffs, margin: float, n_model: int = 10, level: float = 0.95) -> dict:
    """Pre-stated rule: the 95% half-width of the paired BHBr difference over model seeds should be <= margin/2."""
    v = np.asarray(per_model_diffs, dtype=float)
    sd = float(v.std(ddof=1)) if len(v) > 1 else float("nan")
    half = float(stats.t.ppf((1 + level) / 2, n_model - 1) * sd / np.sqrt(n_model))
    return {"sd_model_seed_means": sd, "projected_half_width": half, "target": margin / 2, "met": bool(half <= margin / 2)}
