"""Paper 1 data preparation and model fitting shared by the run engine and the tests.

One call to `prepare` gives the arrays for one (protocol, seed): outer split -> inner
FIT/CAL/VAL split (group-aware) -> preprocessing fitted on FIT only -> matrices for
FIT, CAL, VAL and TEST. Imbalance treatment (class weights, SMOTE-NC) touches FIT only.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import data, inner

NORMAL = "Normal"
CLASSES = [NORMAL, "Analysis", "Backdoor", "DoS", "Exploits", "Fuzzers", "Generic", "Reconnaissance", "Shellcode", "Worms"]
CLASS_INDEX = {c: i for i, c in enumerate(CLASSES)}
PARTS = ("fit", "cal", "val", "test")


@dataclass
class Prepared:
    X: dict[str, np.ndarray]  # part -> float32 matrix (n, F)
    y: dict[str, np.ndarray]  # part -> 10-class index (0 = Normal)
    yb: dict[str, np.ndarray]  # part -> binary label
    idx: dict[str, np.ndarray]  # part -> positional row index in the outer train (fit/cal/val) or test frame
    group: dict[str, np.ndarray]  # part -> uint64 feature-hash group
    feature_names: list[str]
    cat_blocks: list[slice]  # one-hot column blocks (for SMOTE-NC)
    info: dict = field(default_factory=dict)


def subsample_frame(df: pd.DataFrame, frac: float, seed: int, min_groups: int = 12) -> pd.DataFrame:
    """Keep about `frac` of the groups, stratified by attack_cat, with at least `min_groups`
    groups per class. Used by the smoke test and the learning curve. Groups stay whole."""
    rng = np.random.default_rng(seed)
    keep = []
    for _, sub in df.groupby(data.ATTACK_CAT, sort=True):
        g = np.sort(sub["group"].unique())
        n = min(len(g), max(min_groups, int(round(len(g) * frac))))
        keep.append(rng.choice(g, size=n, replace=False))
    return df[df["group"].isin(set(np.concatenate(keep)))]


def prepare(protocol: str, seed: int, sample: float | None = None, frames=None,
            inner_kind: str = "random", fit_frac: float = 1.0) -> Prepared:
    """Build FIT/CAL/VAL/TEST arrays.

    sample: keep this fraction of groups in the outer train AND test (smoke test only).
    frames: optional (train_df, test_df, info) to bypass the CSVs (tests).
    inner_kind: "random" (group-stratified 60/20/20) or "cluster" (V2: VAL = held-out clusters).
    fit_frac: learning curve; keep this fraction of FIT groups (class-stratified), CAL/VAL/TEST unchanged.
    """
    train_df, test_df, info = frames if frames is not None else data.outer_frames(protocol, seed)
    if sample is not None and sample < 1:
        train_df = subsample_frame(train_df, sample, seed)
        test_df = subsample_frame(test_df, sample, seed + 7)
    train_df = train_df.reset_index(drop=True)
    test_df = test_df.reset_index(drop=True)
    strata = train_df[data.ATTACK_CAT].to_numpy()
    groups = train_df["group"].to_numpy()
    if inner_kind == "random":
        parts = inner.group_stratified_split(groups, strata, seed)
    elif inner_kind == "cluster":
        # cluster on the outer-train scaled matrix (unsupervised; no labels used)
        Xo, _, _ = data._preprocess(train_df, test_df.iloc[:1])
        parts = inner.cluster_heldout_split(Xo, groups, seed, strata=strata)
    else:
        raise ValueError(inner_kind)
    if fit_frac < 1:
        sub = subsample_frame(train_df.iloc[parts["fit"]], fit_frac, seed + 13, min_groups=3)
        parts["fit"] = parts["fit"][np.isin(parts["fit"], sub.index.to_numpy())]
    inner.assert_no_group_overlap(groups, parts)

    fit_df = train_df.iloc[parts["fit"]]
    rest = pd.concat([train_df.iloc[parts["cal"]], train_df.iloc[parts["val"]], test_df])
    X_fit, X_rest, names = data._preprocess(fit_df, rest)  # scaler and encoder fitted on FIT only
    n_cal, n_val = len(parts["cal"]), len(parts["val"])
    X = {"fit": X_fit, "cal": X_rest[:n_cal], "val": X_rest[n_cal : n_cal + n_val], "test": X_rest[n_cal + n_val :]}
    frames_by_part = {"fit": fit_df, "cal": train_df.iloc[parts["cal"]], "val": train_df.iloc[parts["val"]], "test": test_df}
    cat_blocks = []
    for c in data.CATEGORICAL:
        cols = [i for i, n in enumerate(names) if n.startswith(f"cat__{c}_")]
        cat_blocks.append(slice(min(cols), max(cols) + 1))
    p = Prepared(
        X=X,
        y={k: frames_by_part[k][data.ATTACK_CAT].map(CLASS_INDEX).to_numpy(dtype=np.int64) for k in PARTS},
        yb={k: frames_by_part[k][data.TARGET].to_numpy(dtype=np.int64) for k in PARTS},
        idx={"fit": parts["fit"], "cal": parts["cal"], "val": parts["val"],
             "test": np.arange(len(test_df))},
        group={k: frames_by_part[k]["group"].to_numpy(dtype=np.uint64) for k in PARTS},
        feature_names=names,
        cat_blocks=cat_blocks,
        info={**info, "seed": seed, "sample": sample, "fit_frac": fit_frac, "inner_kind": inner_kind,
              **{f"n_{k}": len(X[k]) for k in PARTS}},
    )
    assert not any(c in n for n in names for c in ("group", "attack_cat", "label")), "leak column in features"
    return p


# ------------------------------------------------------------------ imbalance
def class_weights(y: np.ndarray, kind: str, n_classes: int = len(CLASSES)) -> np.ndarray:
    """Per-row weights from FIT labels. "sqrt": inverse sqrt frequency; "balanced": inverse frequency.
    Both are scaled so the mean weight over rows is 1."""
    counts = np.bincount(y, minlength=n_classes).astype(float)
    counts[counts == 0] = 1.0
    if kind == "sqrt":
        w = 1.0 / np.sqrt(counts)
    elif kind == "balanced":
        w = 1.0 / counts
    else:
        raise ValueError(kind)
    row = w[y]
    return row / row.mean()


def smote_nc(X_fit: np.ndarray, y_fit: np.ndarray, cat_blocks: list[slice], seed: int,
             k_neighbors: int = 5, target: str = "sqrt") -> tuple[np.ndarray, np.ndarray]:
    """SMOTE-NC on the FIT split only.

    One-hot blocks are collapsed to one ordinal column each (so SMOTE-NC picks the majority category
    of the neighbours instead of mixing one-hot bits), oversampling runs on scaled numerics, and
    synthetic rows are expanded back to one-hot. Original rows come first and are unchanged.
    `target`: "sqrt" raises each minority class to the geometric mean of its count and the
    majority count; "balanced" raises every class to the majority count. Takes FIT arrays only, so
    CAL, VAL and TEST can never be touched by construction.
    """
    from imblearn.over_sampling import SMOTENC

    n, f = X_fit.shape
    cat_cols = np.concatenate([np.arange(s.start, s.stop) for s in cat_blocks])
    num_cols = np.setdiff1d(np.arange(f), cat_cols)
    ordinal = np.stack([X_fit[:, s].argmax(axis=1) for s in cat_blocks], axis=1).astype(np.float32)
    Z = np.concatenate([X_fit[:, num_cols], ordinal], axis=1)
    cat_idx = list(range(len(num_cols), Z.shape[1]))
    counts = np.bincount(y_fit, minlength=len(CLASSES))
    top = counts.max()
    strategy = {}
    for k, c in enumerate(counts):
        if c == 0 or c == top:
            continue
        want = int(np.sqrt(c * top)) if target == "sqrt" else int(top)
        if want > c:
            strategy[k] = want
    if not strategy:
        return X_fit, y_fit
    kn = max(1, min(k_neighbors, int(min(counts[list(strategy)])) - 1))
    Zr, yr = SMOTENC(categorical_features=cat_idx, sampling_strategy=strategy, k_neighbors=kn,
                     random_state=seed).fit_resample(Z, y_fit)
    new = Zr[n:]
    Xn = np.zeros((len(new), f), dtype=np.float32)
    Xn[:, num_cols] = new[:, : len(num_cols)]
    for j, s in enumerate(cat_blocks):
        codes = new[:, len(num_cols) + j].astype(int)
        block = np.zeros((len(new), s.stop - s.start), dtype=np.float32)
        block[np.arange(len(new)), codes] = 1.0
        Xn[:, s] = block
    return np.concatenate([X_fit, Xn]), np.concatenate([y_fit, yr[n:]])


# ------------------------------------------------------------------ variants and models
def parse_variant(variant: str) -> dict:
    """Variant grammar: dash-separated tokens.

    task:       bin | multi | hier                 (default multi)
    imbalance:  sqrt | balanced | smote | smotebal (default none; sample weights or SMOTE-NC on FIT)
    tuning:     tune<j>                            (deterministic random-search config j)
    features:   fs=<name> (list in results/paper1/featuresets/<name>.json) | rk<k>d<draw> (random k of the
                42 original features, draw seeded by the run seed)
    Example: "multi-sqrt", "multi-tune3", "bin-fs=ttl_free".
    """
    v = {"task": "multi", "imb": "none", "tune": None, "fs": None, "rk": None}
    for tok in variant.split("-"):
        if tok in ("bin", "multi", "hier"):
            v["task"] = tok
        elif tok in ("sqrt", "balanced", "smote", "smotebal"):
            v["imb"] = tok
        elif tok.startswith("tune"):
            v["tune"] = int(tok[4:])
        elif tok.startswith("fs="):
            v["fs"] = tok[3:]
        elif tok.startswith("rk"):
            k, d = tok[2:].split("d")
            v["rk"] = (int(k), int(d))
        elif tok in ("", "default", "none"):
            pass
        else:
            raise ValueError(f"unknown variant token {tok!r}")
    return v


def tune_params(model: str, j: int) -> dict:
    """Deterministic random-search configuration j (same j gives the same params everywhere).
    Search spaces are a build-time choice, logged in docs/handoff/02_paper1_build_NOTES.md."""
    rng = np.random.default_rng(910_000 + 97 * j + (0 if model == "xgboost" else 1))
    if model == "xgboost":
        return {
            "max_depth": int(rng.integers(4, 11)),
            "learning_rate": float(np.exp(rng.uniform(np.log(0.05), np.log(0.3)))),
            "n_estimators": int(rng.choice([200, 300, 500])),
            "subsample": float(rng.uniform(0.7, 1.0)),
            "colsample_bytree": float(rng.uniform(0.6, 1.0)),
            "min_child_weight": int(rng.choice([1, 3, 5])),
            "reg_lambda": float(np.exp(rng.uniform(np.log(0.5), np.log(10)))),
        }
    if model == "catboost":
        return {
            "depth": int(rng.integers(4, 11)),
            "learning_rate": float(np.exp(rng.uniform(np.log(0.03), np.log(0.3)))),
            "iterations": int(rng.choice([300, 500, 800])),
            "l2_leaf_reg": float(np.exp(rng.uniform(np.log(1), np.log(10)))),
        }
    raise ValueError(f"no tuning space for {model}")


def select_columns(p: Prepared, var: dict, seed: int, root=None) -> np.ndarray | None:
    """Column indices for a feature-subset variant (None = all columns)."""
    names = p.feature_names
    if var["fs"]:
        from pathlib import Path

        path = Path(root or data.DATA_DIR.parent) / "results" / "paper1" / "featuresets" / f"{var['fs']}.json"
        keep = set(json.loads(path.read_text()))
        cols = [i for i, n in enumerate(names) if n in keep or n.split("__", 1)[-1] in keep
                or any(n.startswith(f"cat__{k}_") for k in keep)]
        return np.asarray(sorted(set(cols)))
    if var["rk"]:
        k, d = var["rk"]
        orig = [n for n in (data.CATEGORICAL + [n.split("__", 1)[1] for n in names if n.startswith("num__")])]
        rng = np.random.default_rng(seed * 1000 + d)
        pick = set(rng.choice(orig, size=k, replace=False).tolist())
        cols = [i for i, n in enumerate(names)
                if n.split("__", 1)[1] in pick or any(n.startswith(f"cat__{c}_") for c in pick)]
        return np.asarray(cols)
    return None


def build_model(name: str, seed: int, n_classes: int, tune: int | None, n_jobs: int):
    from . import models

    clf = models.build(name, seed, n_jobs=n_jobs)
    if tune is not None:
        clf.set_params(**tune_params(name, tune))
    return clf


def fit_predict(p: Prepared, model: str, variant: str, seed: int, n_jobs: int = 6, root=None):
    """Fit one (model, variant) on FIT and return (proba dict by part, info).

    proba[part] has shape (n, 2) for task bin (columns Normal, Attack) and (n, 10) otherwise.
    """
    import time

    var = parse_variant(variant)
    cols = select_columns(p, var, seed, root)
    sl = (lambda M: M) if cols is None else (lambda M: M[:, cols])
    Xf, yf10, yfb = p.X["fit"], p.y["fit"], p.yb["fit"]
    w = None
    if var["imb"] in ("sqrt", "balanced"):
        if model not in ("xgboost", "catboost", "decision_tree"):
            raise ValueError(f"class weights not supported for {model}")
        w = class_weights(yf10, var["imb"])
    if var["imb"] in ("smote", "smotebal"):
        if var["task"] != "multi":
            raise ValueError("SMOTE-NC variants are 10-class only")
        Xf, yf10 = smote_nc(Xf, yf10, p.cat_blocks, seed, target="sqrt" if var["imb"] == "smote" else "balanced")
        yfb = (yf10 != 0).astype(np.int64)
    t0 = time.perf_counter()
    info = {"n_fit_rows": int(len(Xf)), "n_features_used": int(Xf.shape[1] if cols is None else len(cols)), "task": var["task"]}

    def fit(Xtr, ytr, k, sample_weight=None):
        # relabel to contiguous 0..m-1 so XGBoost accepts a split where some class is absent
        present = np.unique(ytr)
        remap = {int(c): i for i, c in enumerate(present)}
        yy = np.vectorize(remap.get)(ytr)
        clf = build_model(model, seed, len(present), var["tune"], n_jobs)
        kw = {} if sample_weight is None else {"sample_weight": sample_weight}
        clf.fit(Xtr, yy, **kw)
        return clf, present

    def proba(clf, present, X, K):
        raw = clf.predict_proba(X)
        out = np.zeros((len(X), K), dtype=np.float32)
        out[:, present] = raw
        return out

    models_out = {}
    if var["task"] == "bin":
        clf, pr = fit(sl(Xf), yfb, 2, w)
        models_out["main"] = clf
        P = {k: proba(clf, pr, sl(p.X[k]), 2) for k in ("cal", "val", "test")}
    elif var["task"] == "multi":
        clf, pr = fit(sl(Xf), yf10, len(CLASSES), w)
        models_out["main"] = clf
        P = {k: proba(clf, pr, sl(p.X[k]), len(CLASSES)) for k in ("cal", "val", "test")}
    else:  # hier: binary detector, then a type model fitted on FIT attack rows
        clf_b, pr_b = fit(sl(Xf), yfb, 2)
        att = yf10 != 0
        clf_t, pr_t = fit(sl(Xf[att]), yf10[att], len(CLASSES))
        models_out["binary"], models_out["type"] = clf_b, clf_t
        P = {}
        for k in ("cal", "val", "test"):
            pa = proba(clf_b, pr_b, sl(p.X[k]), 2)[:, 1]
            pt = proba(clf_t, pr_t, sl(p.X[k]), len(CLASSES))
            pt[:, 0] = 0.0
            pt = pt / np.maximum(pt.sum(axis=1, keepdims=True), 1e-12)
            full = pt * pa[:, None]
            full[:, 0] = 1.0 - pa
            P[k] = full.astype(np.float32)
    info["fit_seconds"] = time.perf_counter() - t0
    return P, info, models_out
