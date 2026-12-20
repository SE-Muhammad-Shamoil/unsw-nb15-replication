"""Probability calibration and probability-quality metrics (Paper 1, Iteration 2).

Calibrators are fitted on CAL only and work on stored probabilities (no model refits).
Multi-class calibrators take an (n, K) probability matrix; binary ones take P(attack).
Temperature scaling and the isotonic / Platt maps are monotone, so they never change the
ranking of one score (and therefore not the FPR at a threshold tuned on the same scale).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

EPS = 1e-12


def _clip(P: np.ndarray) -> np.ndarray:
    return np.clip(np.asarray(P, dtype=np.float64), EPS, 1.0)


def _renorm(P: np.ndarray) -> np.ndarray:
    s = P.sum(axis=1, keepdims=True)
    k = P.shape[1]
    return np.where(s > 0, P / np.where(s > 0, s, 1.0), 1.0 / k)


# ------------------------------------------------------------------ metrics
def nll(P: np.ndarray, y: np.ndarray) -> float:
    """Mean negative log-likelihood of the true class."""
    P = _clip(P)
    return float(-np.log(P[np.arange(len(y)), np.asarray(y, dtype=int)]).mean())


def brier(P: np.ndarray, y: np.ndarray) -> float:
    """Multi-class Brier score: mean over rows of the summed squared error over classes."""
    P = np.asarray(P, dtype=np.float64)
    onehot = np.zeros_like(P)
    onehot[np.arange(len(y)), np.asarray(y, dtype=int)] = 1.0
    return float(((P - onehot) ** 2).sum(axis=1).mean())


def ece_binned(conf: np.ndarray, outcome: np.ndarray, n_bins: int = 15) -> float:
    """Expected calibration error with equal-mass bins.

    `conf` is a predicted probability, `outcome` is 1 if the event occurred (or the prediction
    was correct). Rows are sorted by `conf` and cut into `n_bins` bins of (almost) equal size.
    """
    conf = np.asarray(conf, dtype=np.float64)
    outcome = np.asarray(outcome, dtype=np.float64)
    n = len(conf)
    if n == 0:
        return float("nan")
    order = np.argsort(conf, kind="mergesort")
    total = 0.0
    for idx in np.array_split(order, min(n_bins, n)):
        total += len(idx) * abs(conf[idx].mean() - outcome[idx].mean())
    return float(total / n)


def ece_top_label(P: np.ndarray, y: np.ndarray, n_bins: int = 15) -> float:
    """Top-label ECE for a multi-class probability matrix."""
    P = np.asarray(P, dtype=np.float64)
    return ece_binned(P.max(axis=1), (P.argmax(axis=1) == np.asarray(y)).astype(float), n_bins)


def ece_binary(p: np.ndarray, y_bin: np.ndarray, n_bins: int = 15) -> float:
    """ECE of P(attack) against the observed attack frequency."""
    return ece_binned(p, y_bin, n_bins)


def classwise_ece(P: np.ndarray, y: np.ndarray, n_bins: int = 15) -> np.ndarray:
    """One-vs-rest ECE per class (NaN for a class with no positive in `y`)."""
    P = np.asarray(P, dtype=np.float64)
    y = np.asarray(y)
    out = np.full(P.shape[1], np.nan)
    for k in range(P.shape[1]):
        if (y == k).any():
            out[k] = ece_binned(P[:, k], (y == k).astype(float), n_bins)
    return out


def reliability_points(conf: np.ndarray, outcome: np.ndarray, n_bins: int = 15) -> list[dict]:
    """Equal-mass reliability curve points: mean confidence, observed rate, count."""
    conf = np.asarray(conf, dtype=np.float64)
    outcome = np.asarray(outcome, dtype=np.float64)
    order = np.argsort(conf, kind="mergesort")
    return [
        {"confidence": float(conf[i].mean()), "accuracy": float(outcome[i].mean()), "n": int(len(i))}
        for i in np.array_split(order, min(n_bins, len(conf)))
        if len(i)
    ]


def prob_quality(P: np.ndarray, y: np.ndarray, n_bins: int = 15) -> dict:
    """Headline probability metrics for a (n, K) matrix."""
    return {
        "ece": ece_top_label(P, y, n_bins),
        "classwise_ece_mean": float(np.nanmean(classwise_ece(P, y, n_bins))),
        "brier": brier(P, y),
        "nll": nll(P, y),
    }


# ------------------------------------------------------------------ multi-class calibrators
class Identity:
    def fit(self, P, y):
        return self

    def predict(self, P):
        return np.asarray(P, dtype=np.float64)


class TemperatureScaler:
    """Temperature scaling (Guo et al. 2017) applied to log-probabilities: softmax(log P / T)."""

    def __init__(self):
        self.T = 1.0

    @staticmethod
    def _apply(P, T):
        z = np.log(_clip(P)) / T
        z -= z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis=1, keepdims=True)

    def fit(self, P, y):
        y = np.asarray(y, dtype=int)
        res = minimize_scalar(lambda lt: nll(self._apply(P, np.exp(lt)), y), bounds=(-3, 3), method="bounded")
        self.T = float(np.exp(res.x))
        return self

    def predict(self, P):
        return self._apply(P, self.T)


class IsotonicOvR:
    """Isotonic regression per class (one vs rest), then rows renormalised to sum to 1."""

    def fit(self, P, y):
        P = np.asarray(P, dtype=np.float64)
        y = np.asarray(y, dtype=int)
        self.maps = []
        for k in range(P.shape[1]):
            t = (y == k).astype(float)
            if t.min() == t.max():  # class absent (or only class) in CAL: constant map
                self.maps.append(float(t[0]) if len(t) else 0.0)
            else:
                self.maps.append(IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(P[:, k], t))
        return self

    def predict(self, P):
        P = np.asarray(P, dtype=np.float64)
        out = np.empty_like(P)
        for k, m in enumerate(self.maps):
            out[:, k] = m if isinstance(m, float) else m.predict(P[:, k])
        return _renorm(out)


class DirichletCalibrator:
    """Dirichlet calibration (Kull et al. 2019): multinomial logistic regression on log P.

    L2-regularised (C=1 by default). Classes absent from CAL keep a tiny probability.
    """

    def __init__(self, C: float = 1.0):
        self.C = C

    def fit(self, P, y):
        y = np.asarray(y, dtype=int)
        self.K = np.asarray(P).shape[1]
        self.lr = LogisticRegression(C=self.C, max_iter=500).fit(np.log(_clip(P)), y)
        return self

    def predict(self, P):
        raw = self.lr.predict_proba(np.log(_clip(P)))
        out = np.full((raw.shape[0], self.K), 1e-6)
        out[:, self.lr.classes_] = raw
        return _renorm(out)


# ------------------------------------------------------------------ binary calibrators (P(attack))
class PlattScaler:
    """Platt sigmoid on the logit of P(attack): a 1-D logistic regression (monotone if slope > 0)."""

    def fit(self, p, y):
        z = self._logit(p).reshape(-1, 1)
        self.lr = LogisticRegression(C=1e6, max_iter=1000).fit(z, np.asarray(y, dtype=int))
        return self

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, dtype=np.float64), 1e-7, 1 - 1e-7)
        return np.log(p / (1 - p))

    def predict(self, p):
        return self.lr.predict_proba(self._logit(p).reshape(-1, 1))[:, 1]


class IsotonicBinary:
    def fit(self, p, y):
        self.iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(p, np.asarray(y, dtype=float))
        return self

    def predict(self, p):
        return self.iso.predict(np.asarray(p, dtype=np.float64))


MULTICLASS = {"none": Identity, "temperature": TemperatureScaler, "isotonic": IsotonicOvR, "dirichlet": DirichletCalibrator}
BINARY = {"none": Identity, "platt": PlattScaler, "isotonic": IsotonicBinary}


def p_attack(P: np.ndarray, normal_index: int = 0) -> np.ndarray:
    """P(attack) = 1 - P(Normal) from a 10-class matrix (or a 2-column binary matrix)."""
    return 1.0 - np.asarray(P, dtype=np.float64)[:, normal_index]
