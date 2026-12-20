"""V0: what masking would have cost. Writes results/live/v0_masking.csv.

On the UNSW test partitions (Protocol A official files; Protocol B seed 0 grouped re-split) compare, at threshold 0.5,
the same XGBoost recipe (50 trees, depth 4) as (a) all42: all 42 features, (b) masked42: the model of (a) with the 15
excluded features replaced at test time by the training median (numeric) or mode (service), (c) live_core21: retrained
on the 21 live_core features. Descriptive only; no hypothesis, nothing from here is a paper headline.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from ids import data  # noqa: E402
from ids.features_live import ALL_FEATURES, EXCLUDED, LIVE_CORE_FEATURES  # noqa: E402
from export_live_model import fit_binary  # noqa: E402

OUT = ROOT / "results" / "live" / "v0_masking.csv"


def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    pred = (p >= 0.5).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    f1 = lambda tp_, fp_, fn_: 0.0 if tp_ == 0 else 2 * tp_ / (2 * tp_ + fp_ + fn_)
    return dict(n=len(y), accuracy=(tp + tn) / len(y), recall=tp / max(tp + fn, 1), fpr=fp / max(fp + tn, 1),
                macro_f1=(f1(tp, fp, fn) + f1(tn, fn, fp)) / 2)


def run(protocol: str) -> list[dict]:
    train, test, _ = data.outer_frames(protocol, 0)
    y = test[data.TARGET].to_numpy()
    rows = []
    ct, clf = fit_binary(train, ALL_FEATURES)
    p = clf.predict_proba(ct.transform(test[ALL_FEATURES]).astype(np.float32))[:, 1]
    rows.append(dict(protocol=protocol, variant="all42", n_features=42, **metrics(y, p)))
    masked = test.copy()
    for f in EXCLUDED:
        masked[f] = train[f].mode().iloc[0] if f in data.CATEGORICAL else train[f].median()
    pm = clf.predict_proba(ct.transform(masked[ALL_FEATURES]).astype(np.float32))[:, 1]
    rows.append(dict(protocol=protocol, variant="masked42", n_features=42, **metrics(y, pm)))
    ct2, clf2 = fit_binary(train, LIVE_CORE_FEATURES)
    pl = clf2.predict_proba(ct2.transform(test[LIVE_CORE_FEATURES]).astype(np.float32))[:, 1]
    rows.append(dict(protocol=protocol, variant="live_core21", n_features=21, **metrics(y, pl)))
    return rows


def main() -> None:
    rows = run("A") + run("B")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cols = ["protocol", "variant", "n_features", "n", "accuracy", "recall", "fpr", "macro_f1"]
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    for r in rows:
        print(r["protocol"], r["variant"], f"acc={r['accuracy']:.4f} rec={r['recall']:.4f} fpr={r['fpr']:.4f} f1={r['macro_f1']:.4f}")


if __name__ == "__main__":
    main()
