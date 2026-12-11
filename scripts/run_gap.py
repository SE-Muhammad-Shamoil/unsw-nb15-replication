"""Main gap study, exactly as pre-stated in docs/gap_design.md.

Study 1: does removing the 3 TTL features hurt more than removing 3 random numeric features?
Study 2: leakage / duplicates / shift behind the high false-alarm rate on the official split, plus the
         threshold mitigation, with a random-group-split control.
One JSON per run in results/gap/; finished runs are skipped, so the script can be re-launched after a disconnect.

    python scripts/run_gap.py --study 1 --tier 1       # DT + XGBoost, seeds 0-9
    python scripts/run_gap.py --study all --tier all
    python scripts/run_gap.py --smoke                  # tiny local check
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data, metrics, models  # noqa: E402

OUT = ROOT / "results" / "gap"
TTL = ["num__sttl", "num__dttl", "num__ct_state_ttl"]
TIERS = {
    1: dict(models=["decision_tree", "xgboost"], seeds=list(range(10)), draws=20),
    2: dict(models=["catboost", "mlp"], seeds=list(range(5)), draws=6),
}


def small(r: dict) -> dict:
    return {k: float(r[k]) for k in ("accuracy", "f1", "fpr", "fnr", "recall", "roc_auc")}


def fit_predict(name, seed, Xtr, ytr, Xte):
    clf = models.build(name, seed)
    clf.fit(Xtr, ytr)
    return clf, clf.predict_proba(Xte)[:, 1]


def ev(y, score, thr=0.5):
    return small(metrics.binary_metrics(y, (score >= thr).astype(int), score))


# ---------------------------------------------------------------- Study 1
def study1(protocol, model, seed, draws):
    path = OUT / f"s1_{protocol}_{model}_s{seed}.json"
    if path.exists():
        return
    t0 = time.perf_counter()
    sp = data.make_split(protocol, seed)
    names = np.array(sp.feature_names)
    ttl_idx = [i for i, n in enumerate(names) if n in TTL]
    num_idx = [i for i, n in enumerate(names) if n.startswith("num__") and n not in TTL]
    assert len(ttl_idx) == 3 and len(num_idx) == 36, (len(ttl_idx), len(num_idx))
    rng = np.random.default_rng(1000 + seed)

    clf, sc = fit_predict(model, seed, sp.X_train, sp.y_train, sp.X_test)
    full = ev(sp.y_test, sc)
    sub = rng.choice(len(sp.y_test), size=min(8000, len(sp.y_test)), replace=False)
    pi = permutation_importance(clf, sp.X_test[sub], sp.y_test[sub], n_repeats=3, random_state=seed, n_jobs=4)
    order = np.argsort(-pi.importances_mean)
    sttl_rank = int(np.where(order == int(np.where(names == "num__sttl")[0][0]))[0][0]) + 1

    keep = [i for i in range(len(names)) if i not in ttl_idx]
    _, sc2 = fit_predict(model, seed, sp.X_train[:, keep], sp.y_train, sp.X_test[:, keep])
    no_ttl = ev(sp.y_test, sc2)

    rand = []
    for _ in range(draws):
        drop = set(rng.choice(num_idx, size=3, replace=False).tolist())
        keep_r = [i for i in range(len(names)) if i not in drop]
        _, sc3 = fit_predict(model, seed, sp.X_train[:, keep_r], sp.y_train, sp.X_test[:, keep_r])
        rand.append(ev(sp.y_test, sc3))
    res = dict(study=1, protocol=protocol, model=model, seed=seed, draws=draws, full=full, no_ttl=no_ttl,
               random3=rand, sttl_rank=sttl_rank, top5=[str(n) for n in names[order[:5]]],
               n_train=len(sp.y_train), n_test=len(sp.y_test), seconds=time.perf_counter() - t0)
    path.write_text(json.dumps(res, indent=1))
    print(f"s1 {protocol} {model} s{seed} done in {res['seconds']:.0f}s sttl_rank={sttl_rank}", flush=True)


# ---------------------------------------------------------------- Study 2
def prep_multi(train_df, tests: dict):
    feats = data.feature_columns(train_df)
    numeric = [c for c in feats if c not in data.CATEGORICAL]
    ct = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False, dtype=np.float32), data.CATEGORICAL),
        ("num", MinMaxScaler(), numeric),
    ])
    Xtr = ct.fit_transform(train_df[feats]).astype(np.float32)
    return Xtr, {k: ct.transform(v[feats]).astype(np.float32) for k, v in tests.items()}


def eval_with_threshold(model, seed, train_df, tests: dict):
    """Train on 80% of train_df; threshold on the other 20%; evaluate every test set at 0.5 and tuned."""
    a, v = train_test_split(train_df, test_size=0.2, random_state=seed, stratify=train_df[data.TARGET])
    Xa, Xs = prep_multi(a, {"val": v, **tests})
    clf = models.build(model, seed).fit(Xa, a[data.TARGET].to_numpy())
    pv = clf.predict_proba(Xs["val"])[:, 1]
    yv = v[data.TARGET].to_numpy()
    grid = np.linspace(0.05, 0.95, 91)
    gains = []
    for t in grid:
        m = metrics.binary_metrics(yv, (pv >= t).astype(int), pv)
        gains.append(m["recall"] - m["fpr"])
    thr = float(grid[int(np.argmax(gains))])
    out = {}
    for k, df in tests.items():
        p = clf.predict_proba(Xs[k])[:, 1]
        y = df[data.TARGET].to_numpy()
        out[k] = dict(default=ev(y, p, 0.5), tuned=ev(y, p, thr), threshold=thr,
                      attack_rate=float(y.mean()), n_test=int(len(y)))
    return out


def study2(model, seed):
    path = OUT / f"s2_{model}_s{seed}.json"
    if path.exists():
        return
    t0 = time.perf_counter()
    tr, te = data.load_official()
    feats = data.feature_columns(tr)
    tr = tr.assign(group=data._row_hash(tr, feats))
    te = te.assign(group=data._row_hash(te, feats))
    no_overlap = te[~te.group.isin(set(tr.group))]
    trd = tr.drop_duplicates(subset=["group", "label"])
    ted = te.drop_duplicates(subset=["group", "label"])
    dedup_no_overlap = ted[~ted.group.isin(set(trd.group))]
    res = dict(study=2, model=model, seed=seed)
    # official-trained models (train on official training set; variants differ only in the test set)
    res["official_train"] = eval_with_threshold(
        model, seed, tr, {"official": te, "no_overlap": no_overlap, "dedup_no_overlap_testonly": dedup_no_overlap})
    # dedup training set, dedup test variant (the strictly cleaned official split)
    res["official_clean"] = eval_with_threshold(model, seed, trd, {"dedup_no_overlap": dedup_no_overlap})
    # control: random group splits of pooled, deduplicated data with matching test fractions
    pooled = data.dedup_and_group(pd.concat([data.load_official()[0], data.load_official()[1]], ignore_index=True))
    fracs = {"official": len(te) / (len(tr) + len(te)),
             "no_overlap": len(no_overlap) / (len(tr) + len(no_overlap)),
             "dedup_no_overlap": len(dedup_no_overlap) / (len(trd) + len(dedup_no_overlap))}
    res["control"] = {}
    for name, f in fracs.items():
        a_idx, b_idx = data._group_stratified_split(pooled, float(f), seed)
        res["control"][name] = eval_with_threshold(model, seed, pooled.iloc[a_idx], {"control": pooled.iloc[b_idx]})["control"]
        res["control"][name]["test_fraction"] = float(f)
    res["seconds"] = time.perf_counter() - t0
    path.write_text(json.dumps(res, indent=1))
    print(f"s2 {model} s{seed} done in {res['seconds']:.0f}s", flush=True)


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--study", default="all", choices=["1", "2", "all"])
    ap.add_argument("--tier", default="all", choices=["1", "2", "all"])
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--models", nargs="+", default=None, help="restrict to these models (run order only; design unchanged)")
    ap.add_argument("--seeds", nargs="+", type=int, default=None, help="restrict/reorder seeds")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.smoke:
        OUT = ROOT / "results" / "gap_smoke"
        OUT.mkdir(parents=True, exist_ok=True)
        study1("B", "decision_tree", 0, 2)
        study2("decision_tree", 0)
        return
    tiers = [1, 2] if a.tier == "all" else [int(a.tier)]
    for t in tiers:
        cfg = TIERS[t]
        for seed in (a.seeds if a.seeds is not None else cfg["seeds"]):
            for m in (a.models if a.models else cfg["models"]):
                if a.study in ("1", "all"):
                    for protocol in ("B", "A"):
                        study1(protocol, m, seed, cfg["draws"])
                if a.study in ("2", "all"):
                    study2(m, seed)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
