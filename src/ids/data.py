"""Load UNSW-NB15 and build identical train/test matrices for every model.

Every model gets its data through `make_split`, so splits and preprocessing
are shared and seeded in one place.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder

DATA_DIR = Path(os.environ.get("IDS_DATA_DIR", Path(__file__).resolve().parents[2] / "dataset"))
TRAIN_FILE = "training-set.csv"
TEST_FILE = "testing-set.csv"
# The official partition files have 45 columns: id + 42 features + attack_cat + label.
# A parquet copy found in this project had only 36 (id and 8 features missing), so the
# loader reads the CSV and refuses reduced files unless IDS_ALLOW_REDUCED=1 is set.
EXPECTED_COLUMNS = 45

CATEGORICAL = ["proto", "service", "state"]
TARGET = "label"
ATTACK_CAT = "attack_cat"
DROP = ["id", "group"]  # "group" is the leak-control id added in Protocol B, never a feature


def _read(name: str) -> pd.DataFrame:
    path = DATA_DIR / name
    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
    else:
        df = pd.read_csv(path, encoding="utf-8-sig")
    df.columns = [c.strip().lstrip("﻿") for c in df.columns]
    if df.shape[1] != EXPECTED_COLUMNS and os.environ.get("IDS_ALLOW_REDUCED") != "1":
        raise ValueError(
            f"{name} has {df.shape[1]} columns, expected {EXPECTED_COLUMNS}. "
            "Use the full official CSV (or set IDS_ALLOW_REDUCED=1 on purpose)."
        )
    return df


def load_official() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the official training and testing partitions unchanged."""
    return _read(TRAIN_FILE), _read(TEST_FILE)


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in DROP + [TARGET, ATTACK_CAT]]


def _row_hash(df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    """Stable 64-bit hash of the given columns per row (used for dedup and grouping)."""
    return pd.util.hash_pandas_object(df[cols], index=False).to_numpy()


def dedup_and_group(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse exact duplicates (features + label) and attach a feature-group id.

    Rows with identical features but different labels keep one row per label
    and share a `group` id, so they always land on the same side of a split.
    """
    feats = feature_columns(df)
    out = df.copy()
    out["group"] = _row_hash(out, feats)
    out = out.drop_duplicates(subset=["group", TARGET]).reset_index(drop=True)
    return out


@dataclass
class Split:
    X_train: np.ndarray
    y_train: np.ndarray
    X_test: np.ndarray
    y_test: np.ndarray
    cat_train: np.ndarray
    cat_test: np.ndarray
    feature_names: list[str]
    info: dict


def _group_stratified_split(df: pd.DataFrame, test_size: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Split groups (not rows) 70/30, stratified on each group's majority label."""
    rng = np.random.default_rng(seed)
    g = df.groupby("group")[TARGET].agg(lambda s: int(s.mean() >= 0.5))
    test_groups = []
    for _, ids in g.groupby(g):
        idx = np.sort(ids.index.to_numpy())  # sorted copy: order independent of groupby internals
        rng.shuffle(idx)
        test_groups.append(idx[: int(round(len(idx) * test_size))])
    test_set = set(np.concatenate(test_groups))
    is_test = df["group"].isin(test_set).to_numpy()
    return np.where(~is_test)[0], np.where(is_test)[0]


def _preprocess(train: pd.DataFrame, test: pd.DataFrame):
    feats = feature_columns(train)
    numeric = [c for c in feats if c not in CATEGORICAL]
    ct = ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False, dtype=np.float32), CATEGORICAL),
            ("num", MinMaxScaler(), numeric),
        ]
    )
    X_train = ct.fit_transform(train[feats]).astype(np.float32)
    X_test = ct.transform(test[feats]).astype(np.float32)
    return X_train, X_test, list(ct.get_feature_names_out())


def outer_frames(protocol: str, seed: int, test_size: float = 0.3) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Outer train/test DataFrames for one (protocol, seed), each with a `group` column.

    protocol "A": official files as given (seed is unused for the split).
    protocol "B": pooled, deduplicated, group-aware stratified split per seed.
    `group` (hash of the 42 features) is the unit that must never cross an inner split.
    """
    train_df, test_df = load_official()
    if protocol == "A":
        feats = feature_columns(train_df)
        train_df = train_df.assign(group=_row_hash(train_df, feats))
        test_df = test_df.assign(group=_row_hash(test_df, feats))
        info = {"protocol": "A", "n_train": len(train_df), "n_test": len(test_df)}
    elif protocol == "B":
        pooled = pd.concat([train_df, test_df], ignore_index=True)
        n_raw = len(pooled)
        pooled = dedup_and_group(pooled)
        tr, te = _group_stratified_split(pooled, test_size, seed)
        train_df, test_df = pooled.iloc[tr], pooled.iloc[te]
        overlap = len(set(train_df["group"]) & set(test_df["group"]))
        assert overlap == 0, "feature group leaked across split"
        info = {
            "protocol": "B",
            "n_raw": n_raw,
            "n_dedup": len(pooled),
            "n_train": len(train_df),
            "n_test": len(test_df),
        }
    else:
        raise ValueError(f"unknown protocol {protocol!r}")
    return train_df, test_df, info


def make_split(protocol: str, seed: int, test_size: float = 0.3) -> Split:
    """Build the matrices for one (protocol, seed)."""
    train_df, test_df, info = outer_frames(protocol, seed, test_size)

    X_train, X_test, names = _preprocess(train_df, test_df)
    info.update(
        attack_rate_train=float(train_df[TARGET].mean()),
        attack_rate_test=float(test_df[TARGET].mean()),
        seed=seed,
    )
    return Split(
        X_train,
        train_df[TARGET].to_numpy(),
        X_test,
        test_df[TARGET].to_numpy(),
        train_df[ATTACK_CAT].to_numpy(),
        test_df[ATTACK_CAT].to_numpy(),
        names,
        info,
    )


# Addendum L (docs/design_paper1.md): feature sets for Arm L, exact lists of 03_live_capture_DECISION.md section 1.2
LIVE_CORE_FEATURES = ["dur", "proto", "state", "spkts", "dpkts", "sbytes", "dbytes", "rate", "sinpkt", "dinpkt", "tcprtt",
                      "synack", "ackdat", "smean", "dmean", "ct_dst_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm",
                      "ct_dst_src_ltm", "ct_src_ltm", "is_sm_ips_ports"]
LIVE_FEATURES = LIVE_CORE_FEATURES + ["sload", "dload", "sloss", "dloss", "sjit", "djit"]
FEATURE_SETS = {"live": LIVE_FEATURES, "live_core": LIVE_CORE_FEATURES}
