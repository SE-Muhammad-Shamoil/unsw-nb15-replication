"""Export the light demo model (shallow XGBoost, Protocol B seed 0) to JSON plus golden outputs.

Writes ml-service/model/light_model.json (preprocessing + trees) and ml-service/model/golden.json
(200 raw test flows with the ORIGINAL library's probabilities). Both the Python scorer and the
TypeScript scorer are tested against golden.json in CI.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data  # noqa: E402

OUT = ROOT / "ml-service" / "model"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 0
N_TREES, DEPTH, N_GOLDEN = 50, 4, 200


def main() -> None:
    tr, te = data.load_official()
    pooled = data.dedup_and_group(pd.concat([tr, te], ignore_index=True))
    a, b = data._group_stratified_split(pooled, 0.3, SEED)
    train, test = pooled.iloc[a], pooled.iloc[b]

    feats = data.feature_columns(train)
    numeric = [c for c in feats if c not in data.CATEGORICAL]
    ct = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False, dtype=np.float32), data.CATEGORICAL),
        ("num", MinMaxScaler(), numeric),
    ])
    Xtr = ct.fit_transform(train[feats]).astype(np.float32)
    clf = XGBClassifier(n_estimators=N_TREES, max_depth=DEPTH, random_state=SEED, tree_method="hist",
                        n_jobs=4, eval_metric="logloss").fit(Xtr, train[data.TARGET].to_numpy())

    # --- preprocessing description
    enc: OneHotEncoder = ct.named_transformers_["cat"]
    scaler: MinMaxScaler = ct.named_transformers_["num"]
    categories = {c: [str(v) for v in cats] for c, cats in zip(data.CATEGORICAL, enc.categories_)}

    # --- trees from XGBoost's JSON model (float32 thresholds kept at full precision)
    raw = json.loads(clf.get_booster().save_raw("json"))
    gb = raw["learner"]["gradient_booster"]["model"]["trees"]
    trees = [dict(left=t["left_children"], right=t["right_children"], feature=t["split_indices"],
                  value=t["split_conditions"], default_left=t["default_left"], weight=t["base_weights"]) for t in gb]
    bs = raw["learner"]["learner_model_param"]["base_score"]
    base_score = float(str(bs).strip("[]"))
    base_margin = float(np.log(base_score / (1 - base_score)))

    model = dict(
        version="light-xgb-b0-v1",
        description=f"Shallow XGBoost ({N_TREES} trees, depth {DEPTH}) trained on Protocol B seed {SEED}; demo only.",
        categorical=data.CATEGORICAL, categories=categories,
        numeric=numeric, scale=[float(x) for x in scaler.scale_], min=[float(x) for x in scaler.min_],
        feature_names=[str(n) for n in ct.get_feature_names_out()],
        base_margin=base_margin, trees=trees,
    )
    (OUT / "light_model.json").write_text(json.dumps(model, separators=(",", ":")))

    # --- golden outputs from the original library on raw test rows (stratified over attack categories)
    rng = np.random.default_rng(SEED)
    picks = []
    for cat, g in test.groupby(data.ATTACK_CAT):
        k = max(2, int(round(N_GOLDEN * len(g) / len(test))))
        picks.extend(rng.choice(g.index.to_numpy(), size=min(k, len(g)), replace=False).tolist())
    rows = test.loc[picks[:N_GOLDEN]] if len(picks) >= N_GOLDEN else test.loc[picks]
    Xg = ct.transform(rows[feats]).astype(np.float32)
    proba = clf.predict_proba(Xg)[:, 1]
    golden = []
    for (idx, r), p in zip(rows.iterrows(), proba):
        flow = {c: (str(r[c]) if c in data.CATEGORICAL else float(r[c])) for c in feats}
        golden.append(dict(flow=flow, proba=float(p), label=int(r[data.TARGET]), attack_cat=str(r[data.ATTACK_CAT])))
    (OUT / "golden.json").write_text(json.dumps(dict(model_version=model["version"], rows=golden), separators=(",", ":")))
    print("model bytes", (OUT / "light_model.json").stat().st_size, "golden rows", len(golden),
          "test acc", float((clf.predict(ct.transform(test[feats]).astype(np.float32)) == test[data.TARGET].to_numpy()).mean()))


if __name__ == "__main__":
    main()
