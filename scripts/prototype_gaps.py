"""Plan step 3.1: cheap prototypes of the four candidate gaps (3 seeds, DT + XGBoost).

These are PROTOTYPES to inform the user's choice, not the pre-stated main experiment.
Outputs: results/gap_prototypes/g{1..4}_*.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data, metrics, models, stats  # noqa: E402

OUT = ROOT / "results" / "gap_prototypes"
OUT.mkdir(parents=True, exist_ok=True)
SEEDS = [0, 1, 2]
MODELS = ["decision_tree", "xgboost"]


def fit_score(name, seed, Xtr, ytr, Xte):
    clf = models.build(name, seed)
    clf.fit(Xtr, ytr)
    return clf, clf.predict_proba(Xte)[:, 1]


def ev(y, score, thr=0.5):
    return metrics.binary_metrics(y, (score >= thr).astype(int), score)


# ------------------------------------------------------------------ G1
def g1():
    tr, te = data.load_official()
    feats = data.feature_columns(tr)
    tr = tr.assign(h=data._row_hash(tr, feats))
    te = te.assign(h=data._row_hash(te, feats))
    variants = {}
    variants["A_official"] = (tr, te)
    variants["A_no_overlap"] = (tr, te[~te.h.isin(set(tr.h))])
    trd = tr.drop_duplicates(subset=["h", "label"])
    ted = te.drop_duplicates(subset=["h", "label"])
    variants["A_dedup_no_overlap"] = (trd, ted[~ted.h.isin(set(trd.h))])
    rows = []
    for vname, (a, b) in variants.items():
        Xtr, Xte, _ = data._preprocess(a, b)
        for m in MODELS:
            for s in SEEDS:
                _, sc = fit_score(m, s, Xtr, a.label.to_numpy(), Xte)
                r = ev(b.label.to_numpy(), sc)
                r.update(variant=vname, model=m, seed=s, n_train=len(a), n_test=len(b),
                         attack_rate_test=float(b.label.mean()))
                rows.append(r)
    # Protocol B (resampled, grouped) for reference
    for m in MODELS:
        for s in SEEDS:
            sp = data.make_split("B", s)
            _, sc = fit_score(m, s, sp.X_train, sp.y_train, sp.X_test)
            r = ev(sp.y_test, sc)
            r.update(variant="B_resampled_grouped", model=m, seed=s, n_train=sp.info["n_train"],
                     n_test=sp.info["n_test"], attack_rate_test=sp.info["attack_rate_test"])
            rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "g1_leakage.csv", index=False)
    print("\n=== G1: leakage / duplicates ===")
    print(df.groupby(["model", "variant"])[["accuracy", "f1", "fpr", "n_test", "attack_rate_test"]].mean().round(4).to_string())


# ------------------------------------------------------------------ G2
def g2():
    rows = []
    rng = np.random.default_rng(123)
    for s in SEEDS:
        tr, te = data.load_official()
        pooled = pd.concat([tr, te], ignore_index=True)
        pooled = data.dedup_and_group(pooled)
        a, b = data._group_stratified_split(pooled, 0.3, s)
        A, B = pooled.iloc[a], pooled.iloc[b]
        Xtr, Xte, _ = data._preprocess(A, B)
        _, sc = fit_score("xgboost", s, Xtr, A.label.to_numpy(), Xte)
        pred = (sc >= 0.5).astype(int)
        attack = B.label.to_numpy() == 1
        overall = pred[attack].mean()
        cats = B.attack_cat.to_numpy()
        for c in sorted(set(cats) - {"Normal"}):
            mask = cats == c
            n = int(mask.sum())
            rec = pred[mask].mean()
            draws = [pred[rng.choice(np.where(attack)[0], size=n, replace=False)].mean() for _ in range(300)]
            rows.append(dict(seed=s, category=c, n_test=n, recall=rec, overall_attack_recall=overall,
                             noise_sd_same_size_random=float(np.std(draws))))
    df = pd.DataFrame(rows)
    df["z_vs_random"] = (df.recall - df.overall_attack_recall) / df.noise_sd_same_size_random
    df.to_csv(OUT / "g2_rare_categories.csv", index=False)
    g = df.groupby("category").agg(n_test=("n_test", "mean"), recall=("recall", "mean"),
                                   recall_sd_over_seeds=("recall", "std"), noise_sd=("noise_sd_same_size_random", "mean"),
                                   z=("z_vs_random", "mean")).sort_values("n_test")
    print("\n=== G2: per-category recall (XGBoost, Protocol B, 3 seeds) vs same-size random attack subsets ===")
    print(g.round(3).to_string())


# ------------------------------------------------------------------ G3
TTL = ["num__sttl", "num__dttl", "num__ct_state_ttl"]


def g3():
    rows, imp_rows = [], []
    for protocol, seeds in [("A", [0]), ("B", SEEDS)]:
        for s in seeds:
            sp = data.make_split(protocol, s)
            names = np.array(sp.feature_names)
            num_idx = [i for i, n in enumerate(names) if n.startswith("num__") and n not in TTL]
            ttl_idx = [i for i, n in enumerate(names) if n in TTL]
            rng = np.random.default_rng(1000 + s)
            sub = rng.choice(len(sp.y_test), size=min(8000, len(sp.y_test)), replace=False)
            for m in MODELS:
                clf, sc = fit_score(m, s, sp.X_train, sp.y_train, sp.X_test)
                base = ev(sp.y_test, sc)
                pi = permutation_importance(clf, sp.X_test[sub], sp.y_test[sub], n_repeats=3, random_state=s, n_jobs=4)
                order = np.argsort(-pi.importances_mean)
                rank = {names[i]: r + 1 for r, i in enumerate(order)}
                imp_rows.append(dict(protocol=protocol, model=m, seed=s, sttl_rank=rank["num__sttl"],
                                     top5=",".join(names[order[:5]])))
                keep = [i for i in range(len(names)) if i not in ttl_idx]
                _, sc2 = fit_score(m, s, sp.X_train[:, keep], sp.y_train, sp.X_test[:, keep])
                nottl = ev(sp.y_test, sc2)
                rand = []
                for d in range(5):
                    drop = set(rng.choice(num_idx, size=len(ttl_idx), replace=False).tolist())
                    keep_r = [i for i in range(len(names)) if i not in drop]
                    _, sc3 = fit_score(m, s, sp.X_train[:, keep_r], sp.y_train, sp.X_test[:, keep_r])
                    rand.append(ev(sp.y_test, sc3))
                for k in ["accuracy", "f1", "fpr"]:
                    rows.append(dict(protocol=protocol, model=m, seed=s, metric=k, baseline=base[k], no_ttl=nottl[k],
                                     random3_mean=float(np.mean([r[k] for r in rand])),
                                     random3_sd=float(np.std([r[k] for r in rand]))))
    df = pd.DataFrame(rows)
    df["drop_ttl"] = df.no_ttl - df.baseline
    df["drop_random"] = df.random3_mean - df.baseline
    df.to_csv(OUT / "g3_ttl_removal.csv", index=False)
    pd.DataFrame(imp_rows).to_csv(OUT / "g3_importance.csv", index=False)
    print("\n=== G3: sttl rank (permutation importance) ===")
    print(pd.DataFrame(imp_rows).to_string(index=False))
    print("\n=== G3: change after removing TTL features vs removing 3 random numeric features ===")
    print(df.groupby(["protocol", "model", "metric"])[["baseline", "drop_ttl", "drop_random", "random3_sd"]].mean().round(4).to_string())


# ------------------------------------------------------------------ G4
def ece(y, p, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    return float(sum(abs(y[idx == b].mean() - p[idx == b].mean()) * (idx == b).mean() for b in range(bins) if (idx == b).any()))


def g4():
    rows = []
    tr, te = data.load_official()
    for m in MODELS:
        for s in SEEDS:
            a, v = train_test_split(tr, test_size=0.2, random_state=s, stratify=tr.label)
            Xa, Xte, _ = data._preprocess(a, te)
            _, Xv, _ = data._preprocess(a, v)
            clf = models.build(m, s).fit(Xa, a.label.to_numpy())
            pv = clf.predict_proba(Xv)[:, 1]
            pt = clf.predict_proba(Xte)[:, 1]
            grid = np.linspace(0.05, 0.95, 91)
            best = grid[np.argmax([metrics.binary_metrics(v.label.to_numpy(), (pv >= t).astype(int), pv)["recall"]
                                   - metrics.binary_metrics(v.label.to_numpy(), (pv >= t).astype(int), pv)["fpr"] for t in grid])]
            y = te.label.to_numpy()
            for label, thr in [("thr_0.5", 0.5), ("thr_val_youden", best)]:
                r = ev(y, pt, thr)
                r.update(model=m, seed=s, rule=label, threshold=float(thr), brier=float(np.mean((pt - y) ** 2)), ece=ece(y, pt))
                rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "g4_threshold.csv", index=False)
    print("\n=== G4: threshold chosen on a validation split from train vs 0.5 (official test) ===")
    print(df.groupby(["model", "rule"])[["threshold", "accuracy", "fpr", "fnr", "brier", "ece"]].mean().round(4).to_string())


if __name__ == "__main__":
    which = sys.argv[1:] or ["g1", "g2", "g3", "g4"]
    for w in which:
        globals()[w]()
