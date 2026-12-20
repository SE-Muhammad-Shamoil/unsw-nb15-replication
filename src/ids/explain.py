"""Explanations for the XGBoost backbone (Paper 1, Iteration 4).

Attributions come from XGBoost's own TreeSHAP (`pred_contribs`), the same estimator the serving
path uses. Faithfulness here means faithful to the MODEL (what the model's output depends on),
not correctness about the attack.

Shapes: for a K-class model `contribs` is (n, K, F+1) (last column = bias); for a binary
model it is (n, F+1). Functions that rank features drop the bias column.
"""
from __future__ import annotations

import numpy as np
import xgboost as xgb
from scipy.stats import kendalltau, spearmanr


def contribs(model, X: np.ndarray) -> np.ndarray:
    """TreeSHAP contributions via `pred_contribs`. `model` is an XGBClassifier or a Booster."""
    booster = model.get_booster() if hasattr(model, "get_booster") else model
    return booster.predict(xgb.DMatrix(np.asarray(X, dtype=np.float32)), pred_contribs=True)


def class_importance(c: np.ndarray) -> np.ndarray:
    """Mean |contribution| per (class, feature), shape (K, F); (1, F) for a binary model."""
    c = c[:, None, :] if c.ndim == 2 else c
    return np.abs(c[:, :, :-1]).mean(axis=0)


def aggregate_importance(c: np.ndarray) -> np.ndarray:
    """Per-class normalised mean |SHAP|, averaged over classes (design section 6, Iteration 4)."""
    imp = class_importance(c)
    tot = imp.sum(axis=1, keepdims=True)
    return (imp / np.where(tot > 0, tot, 1.0)).mean(axis=0)


def per_alert_order(c: np.ndarray, target: np.ndarray | None = None) -> np.ndarray:
    """Per-row feature order (most important first), by |contribution| for the target class.

    `target` is the class index to explain per row (default: class 0). Ignored for binary.
    """
    if c.ndim == 2:
        a = np.abs(c[:, :-1])
    else:
        t = np.zeros(len(c), dtype=int) if target is None else np.asarray(target, dtype=int)
        a = np.abs(c[np.arange(len(c)), t, :-1])
    return np.argsort(-a, axis=1, kind="mergesort")


def background(X_fit: np.ndarray) -> np.ndarray:
    """Per-column median of FIT. Columns are 0/1 one-hot or scaled numerics, so the median is
    also the mode for one-hot columns."""
    return np.median(X_fit, axis=0).astype(np.float32)


def _replace(X: np.ndarray, order: np.ndarray, m: int, bg: np.ndarray, keep: bool) -> np.ndarray:
    """Copy of X with the top-m features of each row (order[:, :m]) set to the background;
    if keep, instead keep only those and set all others to the background."""
    n, f = X.shape
    rows = np.arange(n)[:, None]
    if keep:
        out = np.broadcast_to(bg, X.shape).copy()
        idx = order[:, :m]
        out[rows, idx] = X[rows, idx]
    else:
        out = X.copy()
        idx = order[:, :m]
        out[rows, idx] = bg[idx]
    return out


def deletion_curve(prob_fn, X: np.ndarray, order: np.ndarray, bg: np.ndarray, ms, cls: np.ndarray) -> np.ndarray:
    """Mean probability of the explained class (`cls` per row) after replacing the top-m features
    with the background. m=0 is the unmodified prediction. `prob_fn(X) -> (n, K)`."""
    cls = np.asarray(cls, dtype=int)
    out = []
    for m in ms:
        Xm = X if m == 0 else _replace(X, order, m, bg, keep=False)
        out.append(prob_fn(Xm)[np.arange(len(X)), cls].mean())
    return np.asarray(out)


def insertion_curve(prob_fn, X: np.ndarray, order: np.ndarray, bg: np.ndarray, ms, cls: np.ndarray) -> np.ndarray:
    """Mean probability of the explained class when only the top-m features are kept (rest at
    background). Rises faster for a faithful ranking."""
    cls = np.asarray(cls, dtype=int)
    out = []
    for m in ms:
        Xm = _replace(X, order, m, bg, keep=True)
        out.append(prob_fn(Xm)[np.arange(len(X)), cls].mean())
    return np.asarray(out)


def curve_auc(ms, curve: np.ndarray) -> float:
    """Normalised area under a curve over m (m scaled to [0,1])."""
    ms = np.asarray(ms, dtype=float)
    x = (ms - ms.min()) / (ms.max() - ms.min())
    return float(np.trapezoid(curve, x))


def comprehensiveness(prob_fn, X, order, bg, m: int, cls) -> float:
    """DeYoung et al. 2020: mean drop in p(cls) when the top-m features are removed."""
    cls = np.asarray(cls, dtype=int)
    r = np.arange(len(X))
    return float((prob_fn(X)[r, cls] - prob_fn(_replace(X, order, m, bg, keep=False))[r, cls]).mean())


def sufficiency(prob_fn, X, order, bg, m: int, cls) -> float:
    """DeYoung et al. 2020: mean drop in p(cls) when ONLY the top-m features are kept (lower = better)."""
    cls = np.asarray(cls, dtype=int)
    r = np.arange(len(X))
    return float((prob_fn(X)[r, cls] - prob_fn(_replace(X, order, m, bg, keep=True))[r, cls]).mean())


def random_order(n: int, f: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.argsort(rng.random((n, f)), axis=1)


def reverse_order(order: np.ndarray) -> np.ndarray:
    """Least important first."""
    return order[:, ::-1]


# ------------------------------------------------------------------ stability and agreement
def topk_spearman(a: np.ndarray, b: np.ndarray, k: int = 10) -> np.ndarray:
    """Per row: Spearman correlation of |attribution| vectors a[i], b[i] over the union of
    their top-k features. a, b: (n, F) attribution magnitudes of the same rows."""
    a = np.abs(a)
    b = np.abs(b)
    out = np.full(len(a), np.nan)
    for i in range(len(a)):
        u = np.union1d(np.argsort(-a[i])[:k], np.argsort(-b[i])[:k])
        if len(u) > 2 and np.ptp(a[i, u]) > 0 and np.ptp(b[i, u]) > 0:
            out[i] = spearmanr(a[i, u], b[i, u]).statistic
    return out


def topk_jaccard(a: np.ndarray, b: np.ndarray, k: int = 10) -> np.ndarray:
    ta = np.argsort(-np.abs(a), axis=1)[:, :k]
    tb = np.argsort(-np.abs(b), axis=1)[:, :k]
    res = []
    for x, y in zip(ta, tb):
        s, t = set(x.tolist()), set(y.tolist())
        res.append(len(s & t) / len(s | t))
    return np.asarray(res)


def rank_agreement(imp_a: np.ndarray, imp_b: np.ndarray) -> float:
    """Kendall tau between two global importance vectors."""
    return float(kendalltau(imp_a, imp_b).statistic)


def nn_stability(X_ref: np.ndarray, attr_ref: np.ndarray, pred_ref: np.ndarray,
                 X: np.ndarray, attr: np.ndarray, pred: np.ndarray, k: int = 10) -> np.ndarray:
    """Alvarez-Melis & Jaakkola style: Spearman (top-k union) between an alert's attribution and
    that of its nearest reference row (e.g. FIT) with the same predicted class. NaN if none."""
    from sklearn.neighbors import NearestNeighbors

    out = np.full(len(X), np.nan)
    for c in np.unique(pred):
        qi = np.where(pred == c)[0]
        ri = np.where(pred_ref == c)[0]
        if len(ri) == 0:
            continue
        nn = NearestNeighbors(n_neighbors=1).fit(X_ref[ri])
        j = ri[nn.kneighbors(X[qi], return_distance=False)[:, 0]]
        out[qi] = topk_spearman(attr[qi], attr_ref[j], k)
    return out
