"""Export the PROTOTYPE Live model (labelled live-proto; its numbers are never cited).

Recipe of light_model.json (XGBoost, 50 trees, depth 4, Protocol B seed 0, binary) on the 21 live_core features, plus
an isotonic calibrator fitted on a CAL slice (20% of the training groups) and a PLACEHOLDER review band 0.3/0.7.
Writes ml-service/model/live_model.json, live_reference.json (deciles, p01, p99 per numeric feature from UNSW normal
FIT rows) and live_golden.json (1,000 test rows with the original library's probabilities, for the parity test).
Replaced by the Paper 1 Arm-L export once results/paper1/FROZEN.json exists.

Usage: python scripts/export_live_model.py --prototype
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.isotonic import IsotonicRegression
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data  # noqa: E402
from ids.features_live import LIVE_CORE_FEATURES, TIER  # noqa: E402

OUT = ROOT / "ml-service" / "model"
SEED, N_TREES, DEPTH, N_GOLDEN = 0, 50, 4, 1000
VERSION = "live-proto-xgb-core21-b0"
CATS = [c for c in data.CATEGORICAL if c in LIVE_CORE_FEATURES]


def fit_binary(train: pd.DataFrame, feats: list[str], n_jobs: int = 2):
    """Same recipe as export_model.py on an arbitrary feature list. Returns (ColumnTransformer, XGBClassifier)."""
    cats = [c for c in feats if c in data.CATEGORICAL]
    numeric = [c for c in feats if c not in cats]
    ct = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False, dtype=np.float32), cats),
        ("num", MinMaxScaler(), numeric),
    ])
    X = ct.fit_transform(train[feats]).astype(np.float32)
    clf = XGBClassifier(n_estimators=N_TREES, max_depth=DEPTH, random_state=SEED, tree_method="hist",
                        n_jobs=n_jobs, eval_metric="logloss").fit(X, train[data.TARGET].to_numpy())
    return ct, clf


def fit_split(train: pd.DataFrame, cal_frac: float = 0.2, seed: int = SEED):
    """Group-aware FIT/CAL split (the group column keeps identical-feature rows together)."""
    rng = np.random.default_rng(seed)
    groups = np.sort(train["group"].unique())
    rng.shuffle(groups)
    cal = set(groups[: int(round(len(groups) * cal_frac))].tolist())
    is_cal = train["group"].isin(cal).to_numpy()
    return train[~is_cal], train[is_cal]


def trees_of(clf) -> tuple[list[dict], float]:
    raw = json.loads(clf.get_booster().save_raw("json"))
    gb = raw["learner"]["gradient_booster"]["model"]["trees"]
    trees = [dict(left=t["left_children"], right=t["right_children"], feature=t["split_indices"],
                  value=t["split_conditions"], default_left=t["default_left"], weight=t["base_weights"]) for t in gb]
    bs = float(str(raw["learner"]["learner_model_param"]["base_score"]).strip("[]"))
    return trees, float(np.log(bs / (1 - bs)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prototype", action="store_true", help="required: only the prototype export exists here")
    if not ap.parse_args().prototype:
        ap.error("--prototype is required (the final Arm-L export comes from the Paper 1 pipeline, step S12)")

    train, test, info = data.outer_frames("B", SEED)
    fit, cal = fit_split(train)
    feats = list(LIVE_CORE_FEATURES)
    ct, clf = fit_binary(fit, feats)
    Xcal = ct.transform(cal[feats]).astype(np.float32)
    pcal = clf.predict_proba(Xcal)[:, 1]
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(pcal, cal[data.TARGET].to_numpy())

    enc: OneHotEncoder = ct.named_transformers_["cat"]
    scaler: MinMaxScaler = ct.named_transformers_["num"]
    numeric = [c for c in feats if c not in CATS]
    trees, base_margin = trees_of(clf)
    Xte = ct.transform(test[feats]).astype(np.float32)
    pte = clf.predict_proba(Xte)[:, 1]
    acc = float(((pte >= 0.5) == test[data.TARGET].to_numpy()).mean())
    model = dict(
        version=VERSION, prototype=True,
        description=f"PROTOTYPE live model: XGBoost ({N_TREES} trees, depth {DEPTH}) on the 21 live_core features, "
                    f"Protocol B seed {SEED}, binary. Not Paper 1 Arm L. Numbers from it are never cited.",
        features=feats, categorical=CATS,
        categories={c: [str(v) for v in cats] for c, cats in zip(CATS, enc.categories_)},
        numeric=numeric, scale=[float(x) for x in scaler.scale_], min=[float(x) for x in scaler.min_],
        feature_names=[str(n) for n in ct.get_feature_names_out()],
        base_margin=base_margin, trees=trees,
        calibrator=dict(kind="isotonic", x=[float(v) for v in iso.X_thresholds_], y=[float(v) for v in iso.y_thresholds_]),
        band=dict(lo=0.3, hi=0.7, placeholder=True),
        approx_features=[f for f in feats if TIER[f] == "A"],
        train_info=dict(protocol="B", seed=SEED, n_fit=len(fit), n_cal=len(cal), n_test=len(test)),
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "live_model.json").write_text(json.dumps(model, separators=(",", ":")))

    # reference distribution: normal FIT rows only
    normal = fit[fit[data.TARGET] == 0]
    ref = dict(version=VERSION, n_rows=int(len(normal)), numeric={}, categorical={})
    for f in numeric:
        v = normal[f].to_numpy(float)
        ref["numeric"][f] = dict(p01=float(np.percentile(v, 1)), p99=float(np.percentile(v, 99)),
                                 deciles=[float(np.percentile(v, q)) for q in range(10, 100, 10)],
                                 min=float(v.min()), max=float(v.max()))
    for c in CATS:
        vc = normal[c].astype(str).value_counts(normalize=True)
        ref["categorical"][c] = {str(k): float(x) for k, x in vc.items()}
    (OUT / "live_reference.json").write_text(json.dumps(ref, separators=(",", ":")))

    # golden: 1,000 raw test rows with the original library's probability
    rng = np.random.default_rng(SEED)
    idx = rng.choice(len(test), size=min(N_GOLDEN, len(test)), replace=False)
    rows = test.iloc[np.sort(idx)]
    p = clf.predict_proba(ct.transform(rows[feats]).astype(np.float32))[:, 1]
    gold = [dict(flow={c: (str(r[c]) if c in CATS else float(r[c])) for c in feats}, proba=float(q))
            for (_, r), q in zip(rows.iterrows(), p)]
    (OUT / "live_golden.json").write_text(json.dumps(dict(model_version=VERSION, rows=gold), separators=(",", ":")))
    print("version", VERSION, "model bytes", (OUT / "live_model.json").stat().st_size,
          "(prototype) test acc", round(acc, 4), "golden rows", len(gold))


if __name__ == "__main__":
    main()
