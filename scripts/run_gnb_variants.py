"""Plan step 2.4 (pre-stated): why is GaussianNB far below the paper's 73%?

Variants (all fit on train only, via the shared split):
  default       one-hot categoricals + MinMax numerics (the main-table setting)
  num_minmax    numeric features only, MinMax
  num_std       numeric features only, StandardScaler
  fs10 / fs20   default features, top-k by mutual information (computed on train)
Protocol A is deterministic for GaussianNB, so one run is enough there; Protocol B uses 5 seeds.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_classif
from sklearn.naive_bayes import GaussianNB
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data, metrics, stats  # noqa: E402

OUT = ROOT / "results" / "gnb_variants"
OUT.mkdir(parents=True, exist_ok=True)


def fit_eval(Xtr, ytr, Xte, yte):
    clf = GaussianNB().fit(Xtr, ytr)
    sc = clf.predict_proba(Xte)[:, 1]
    return metrics.binary_metrics(yte, (sc >= 0.5).astype(int), sc)


rows = []
for protocol, seeds in [("A", [0]), ("B", [0, 1, 2, 3, 4])]:
    for seed in seeds:
        s = data.make_split(protocol, seed)
        num = np.array([n.startswith("num__") for n in s.feature_names])
        variants = {"default": (s.X_train, s.X_test)}
        variants["num_minmax"] = (s.X_train[:, num], s.X_test[:, num])
        sc = StandardScaler().fit(s.X_train[:, num])
        variants["num_std"] = (sc.transform(s.X_train[:, num]), sc.transform(s.X_test[:, num]))
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(s.y_train), size=min(60000, len(s.y_train)), replace=False)
        mi = mutual_info_classif(s.X_train[idx], s.y_train[idx], random_state=seed)
        order = np.argsort(-mi)
        for k in (10, 20):
            keep = order[:k]
            variants[f"fs{k}"] = (s.X_train[:, keep], s.X_test[:, keep])
        for name, (Xtr, Xte) in variants.items():
            m = fit_eval(Xtr, s.y_train, Xte, s.y_test)
            m.update(protocol=protocol, variant=name, seed=seed, n_features=Xtr.shape[1])
            rows.append(m)
            print(protocol, seed, name, f"acc={m['accuracy']:.4f} f1={m['f1']:.4f} fpr={m['fpr']:.4f}", flush=True)
        if protocol == "A":
            top = [s.feature_names[i] for i in order[:10]]
            (OUT / "top10_mi_features_protocolA.json").write_text(json.dumps(top, indent=1))

df = pd.DataFrame(rows)
df.to_csv(OUT / "all_runs.csv", index=False)
summ = []
for (proto, var), g in df.groupby(["protocol", "variant"]):
    mean, lo, hi = stats.mean_ci(g["accuracy"])
    summ.append(dict(protocol=proto, variant=var, n_seeds=len(g), accuracy=mean, lo=lo, hi=hi,
                     f1=g["f1"].mean(), fpr=g["fpr"].mean(), paper_accuracy=0.73))
pd.DataFrame(summ).to_csv(OUT / "summary.csv", index=False)
print(pd.DataFrame(summ).round(4).to_string(index=False))
