"""Selective decisions: review band, Mondrian conformal sets, risk-coverage (Paper 1, Iteration 3).

Decision codes for the margin band: 0 = auto "normal", 1 = auto "alert", -1 = review.
All functions work on stored probabilities; nothing here fits a model.
"""
from __future__ import annotations

import numpy as np

REVIEW = -1


# ------------------------------------------------------------------ margin band
def apply_band(p: np.ndarray, t_lo: float, t_hi: float) -> np.ndarray:
    """p < t_lo -> normal (0); p >= t_hi -> alert (1); otherwise review (-1). Needs t_lo <= t_hi."""
    p = np.asarray(p)
    d = np.full(len(p), REVIEW, dtype=np.int8)
    d[p < t_lo] = 0
    d[p >= t_hi] = 1
    return d


def decision_metrics(y_bin: np.ndarray, d: np.ndarray) -> dict:
    """Coverage and error of a decision vector against binary truth.

    auto_fpr = auto-alerted normals / auto-decided normals; auto_fnr = auto-passed attacks /
    auto-decided attacks; auto_error over all auto-decided flows. e2e_* count review as alert
    (conservative) or as pass (optimistic) over ALL flows.
    """
    y = np.asarray(y_bin, dtype=int)
    d = np.asarray(d)
    auto = d != REVIEW
    n = len(y)
    n_norm = int(((y == 0) & auto).sum())
    n_att = int(((y == 1) & auto).sum())
    fp = int(((y == 0) & (d == 1)).sum())
    fn = int(((y == 1) & (d == 0)).sum())
    nan = float("nan")
    out = {
        "coverage": float(auto.mean()) if n else nan,
        "review_rate": float((~auto).mean()) if n else nan,
        "auto_fpr": fp / n_norm if n_norm else nan,
        "auto_fnr": fn / n_att if n_att else nan,
        "auto_error": (fp + fn) / auto.sum() if auto.any() else nan,
    }
    for name, review_as in (("alert", 1), ("pass", 0)):
        dd = np.where(auto, d, review_as)
        tn_ = int(((y == 0) & (dd == 0)).sum())
        fp_ = int(((y == 0) & (dd == 1)).sum())
        fn_ = int(((y == 1) & (dd == 0)).sum())
        tp_ = int(((y == 1) & (dd == 1)).sum())
        out[f"e2e_{name}_fpr"] = fp_ / (fp_ + tn_) if (fp_ + tn_) else nan
        out[f"e2e_{name}_fnr"] = fn_ / (fn_ + tp_) if (fn_ + tp_) else nan
    return out


def fit_margin_band(p: np.ndarray, y_bin: np.ndarray, max_fnr: float = 0.03, max_fpr: float = 0.07,
                    n_candidates: int = 400, min_coverage: float = 0.05) -> dict:
    """Choose (t_lo, t_hi) on VAL to maximise coverage s.t. auto FNR <= max_fnr and auto FPR <= max_fpr.

    Candidate thresholds are equal-mass quantiles of p plus 0 and 1 (an exhaustive search over
    all pairs t_lo <= t_hi). If no pair is feasible, return the pair with the smallest worst
    relative violation and report it (`feasible` False, `shortfall`). `min_coverage` (default 5%)
    excludes the degenerate band that sends everything to review, which trivially meets both limits.
    """
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y_bin, dtype=int)
    cand = np.unique(np.concatenate([[0.0], np.quantile(p, np.linspace(0, 1, n_candidates)), [1.0 + 1e-9]]))
    order = np.argsort(p, kind="mergesort")
    ps, ys = p[order], y[order]
    cum_att = np.concatenate([[0], np.cumsum(ys)])  # attacks among the first i sorted rows
    cum_nor = np.concatenate([[0], np.cumsum(1 - ys)])
    pos = np.searchsorted(ps, cand, side="left")  # rows with p < cand
    lo = pos[:, None]  # normal region: rows [0, lo)
    hi = pos[None, :]  # alert region: rows [hi, n)
    valid = lo <= hi
    n_att_tot, n_nor_tot = int(ys.sum()), int((1 - ys).sum())
    fn = cum_att[lo]  # attacks auto-passed
    fp = n_nor_tot - cum_nor[hi]  # normals auto-alerted
    tn_auto = cum_nor[lo]
    tp_auto = n_att_tot - cum_att[hi]
    att_auto = fn + tp_auto
    nor_auto = tn_auto + fp
    with np.errstate(divide="ignore", invalid="ignore"):
        fnr = np.where(att_auto > 0, fn / att_auto, 0.0)
        fpr = np.where(nor_auto > 0, fp / nor_auto, 0.0)
    cover = (cum_att[lo] + cum_nor[lo] + (len(p) - np.minimum(hi, len(p)))) / len(p)
    cover = np.broadcast_to(cover, valid.shape)
    valid = valid & (cover >= min_coverage)
    ok = valid & (fnr <= max_fnr) & (fpr <= max_fpr)
    if ok.any():
        cov = np.where(ok, cover, -1.0)
        i, j = np.unravel_index(np.argmax(cov), cov.shape)
        feasible, shortfall = True, 0.0
    else:
        viol = np.maximum(fnr / max_fnr, fpr / max_fpr)
        viol = np.where(valid, viol, np.inf)
        # smallest worst violation; among ties, the largest coverage
        best = viol.min()
        cov = np.where(viol <= best + 1e-12, cover, -1.0)
        i, j = np.unravel_index(np.argmax(cov), cov.shape)
        feasible, shortfall = False, float(best - 1.0)
    return {
        "t_lo": float(cand[i]),
        "t_hi": float(cand[j]),
        "feasible": bool(feasible),
        "shortfall": shortfall,  # worst relative violation above 1 (0 if feasible)
        "val_coverage": float(cover[i, j]),
        "val_auto_fnr": float(fnr[i, j]),
        "val_auto_fpr": float(fpr[i, j]),
    }


def review_rates(d: np.ndarray, classes_true: np.ndarray, class_names: list[str]) -> dict[str, float]:
    """Review rate per true class (a band that dumps one class into review is not a win)."""
    d = np.asarray(d)
    ct = np.asarray(classes_true)
    return {
        name: float((d[ct == k] == REVIEW).mean()) if (ct == k).any() else float("nan")
        for k, name in enumerate(class_names)
    }


# ------------------------------------------------------------------ Mondrian LAC conformal
def fit_mondrian_lac(P_cal: np.ndarray, y_cal: np.ndarray, alpha: float) -> np.ndarray:
    """Class-conditional quantiles of the LAC score s = 1 - P[true class].

    For class k with n_k calibration rows the threshold is the ceil((n_k+1)(1-alpha))-th smallest
    score; if that rank exceeds n_k the threshold is +inf (the class is always included).
    """
    P_cal = np.asarray(P_cal, dtype=np.float64)
    y_cal = np.asarray(y_cal, dtype=int)
    K = P_cal.shape[1]
    q = np.full(K, np.inf)
    for k in range(K):
        s = np.sort(1.0 - P_cal[y_cal == k, k])
        n = len(s)
        if n == 0:
            continue
        rank = int(np.ceil((n + 1) * (1 - alpha)))
        if rank <= n:
            q[k] = s[rank - 1]
    return q


def predict_sets(P: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Boolean (n, K) prediction sets: class k included iff 1 - P[:, k] <= q[k]."""
    return (1.0 - np.asarray(P, dtype=np.float64)) <= np.asarray(q)[None, :]


def conformal_report(sets: np.ndarray, y: np.ndarray, class_names: list[str]) -> dict:
    """Empirical coverage (true label in set), set-size statistics, and per-class coverage."""
    y = np.asarray(y, dtype=int)
    hit = sets[np.arange(len(y)), y]
    size = sets.sum(axis=1)
    return {
        "coverage": float(hit.mean()),
        "mean_set_size": float(size.mean()),
        "singleton_rate": float((size == 1).mean()),
        "review_rate": float((size != 1).mean()),
        "per_class_coverage": {n: float(hit[y == k].mean()) if (y == k).any() else float("nan")
                               for k, n in enumerate(class_names)},
    }


def conformal_decisions(sets: np.ndarray) -> np.ndarray:
    """Singleton set -> that class index; anything else (empty or >1) -> review (-1)."""
    size = sets.sum(axis=1)
    return np.where(size == 1, sets.argmax(axis=1), REVIEW)


# ------------------------------------------------------------------ risk-coverage
def risk_coverage(confidence: np.ndarray, error: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Selective risk (error rate among the accepted) when accepting the k most confident rows.

    Returns (coverage, risk) for k = 1..n. Ties are broken by input order (stable sort).
    """
    order = np.argsort(-np.asarray(confidence, dtype=np.float64), kind="mergesort")
    e = np.asarray(error, dtype=np.float64)[order]
    n = len(e)
    k = np.arange(1, n + 1)
    return k / n, np.cumsum(e) / k


def aurc(confidence: np.ndarray, error: np.ndarray) -> float:
    """Area under the risk-coverage curve = mean selective risk over all n coverages."""
    return float(risk_coverage(confidence, error)[1].mean())


def aurc_oracle(error: np.ndarray) -> float:
    """Best possible AURC: all correct rows accepted first, errors last."""
    e = np.sort(np.asarray(error, dtype=np.float64))  # zeros first
    return float((np.cumsum(e) / np.arange(1, len(e) + 1)).mean())


def aurc_random(error: np.ndarray) -> float:
    """Random abstention keeps the overall error at every coverage: AURC = overall error rate."""
    return float(np.asarray(error, dtype=np.float64).mean())


def risk_at_coverage(confidence: np.ndarray, error: np.ndarray, target: float) -> float:
    """Selective risk at the smallest coverage >= target."""
    cov, risk = risk_coverage(confidence, error)
    return float(risk[min(int(np.searchsorted(cov, target - 1e-12)), len(risk) - 1)])
