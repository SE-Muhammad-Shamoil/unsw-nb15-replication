"""Metrics used by the paper (attack = positive class), plus macro-F1."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def binary_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_score: np.ndarray) -> dict:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        "macro_f1": f1_score(y_true, y_pred, average="macro", zero_division=0),
        "roc_auc": roc_auc_score(y_true, y_score),
        "fpr": fp / (fp + tn) if (fp + tn) else float("nan"),
        "fnr": fn / (fn + tp) if (fn + tp) else float("nan"),
    }


# ---------------------------------------------------------------- Paper 1 additions
def multiclass_metrics(y_true, y_pred, labels: list[int] | None = None) -> dict:
    """Headline multi-class metrics: macro-F1 (primary), macro-recall, balanced accuracy, MCC,
    weighted-F1 (secondary only). `labels` fixes the class set so absent classes count as 0."""
    from sklearn.metrics import balanced_accuracy_score, matthews_corrcoef

    labels = sorted(set(y_true) | set(y_pred)) if labels is None else labels
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0),
        "macro_recall": recall_score(y_true, y_pred, labels=labels, average="macro", zero_division=0),
        "macro_precision": precision_score(y_true, y_pred, labels=labels, average="macro", zero_division=0),
        "balanced_accuracy": balanced_accuracy_score(y_true, y_pred),
        "mcc": matthews_corrcoef(y_true, y_pred),
        "weighted_f1": f1_score(y_true, y_pred, labels=labels, average="weighted", zero_division=0),
    }


def per_class_table(y_true, y_pred, class_names: list[str]) -> list[dict]:
    """Per-class precision / recall / F1 / support, one dict per class (class index order)."""
    from sklearn.metrics import precision_recall_fscore_support

    labels = list(range(len(class_names)))
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, average=None, zero_division=0)
    return [
        {"class": n, "precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])}
        for i, n in enumerate(class_names)
    ]


def confusion_normalised(y_true, y_pred, n_classes: int) -> np.ndarray:
    """Row-normalised confusion matrix (rows = true class); empty rows stay 0."""
    cm = confusion_matrix(y_true, y_pred, labels=list(range(n_classes))).astype(float)
    return cm / np.maximum(cm.sum(axis=1, keepdims=True), 1.0)


def r95_threshold(y_true, score, recall: float = 0.95) -> float:
    """Rule R95: the threshold with the smallest FPR subject to recall >= `recall` (on the given
    data, normally VAL). Decision is `score >= threshold`."""
    from sklearn.metrics import roc_curve

    fpr, tpr, thr = roc_curve(y_true, score)
    ok = np.where(tpr >= recall)[0]
    return float(thr[ok[0]])  # roc_curve is sorted by rising FPR, so the first is the smallest FPR


def fpr_at_recall(y_true, score, recall: float = 0.95) -> float:
    """Smallest FPR achievable with recall >= `recall` on this data."""
    from sklearn.metrics import roc_curve

    fpr, tpr, _ = roc_curve(y_true, score)
    return float(fpr[np.where(tpr >= recall)[0][0]])


def extra_binary(y_true, score) -> dict:
    """AUPRC and FPR at 95% recall (design section 7 metric list)."""
    from sklearn.metrics import average_precision_score

    return {
        "auprc": float(average_precision_score(y_true, score)),
        "fpr_at_95_recall": fpr_at_recall(y_true, score, 0.95),
    }
