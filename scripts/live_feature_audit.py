"""Audit of the live-capture feature spec against UNSW-NB15 training-set.csv.

Writes results/live/feature_audit.csv (long format: section,feature,key,value), deterministic.
Sections: partition (spec lists), identity (formula checks), categorical (level x label counts),
range (p01, p99 and deciles of normal rows, used for live_reference.json).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data  # noqa: E402
from ids.features_live import (ALL_FEATURES, EXCLUDED, LIVE_CORE_FEATURES, LIVE_FEATURES, TIER)  # noqa: E402

OUT = ROOT / "results" / "live" / "feature_audit.csv"


def fmt(x) -> str:
    return f"{float(x):.10g}"


def rel_err(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.abs(a - b) / np.maximum(np.abs(b), 1e-12)


def build_rows(df: pd.DataFrame) -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    add = lambda s, f, k, v: rows.append((s, f, k, str(v)))

    # --- partition
    add("partition", "_all", "n_features", len(ALL_FEATURES))
    add("partition", "_live", "n_features", len(LIVE_FEATURES))
    add("partition", "_live_core", "n_features", len(LIVE_CORE_FEATURES))
    add("partition", "_excluded", "n_features", len(EXCLUDED))
    for f in ALL_FEATURES:
        if f in EXCLUDED:
            add("partition", f, "set", "excluded:" + EXCLUDED[f][0])
        else:
            add("partition", f, "set", "live_core" if f in LIVE_CORE_FEATURES else "live")
            add("partition", f, "tier", TIER[f])

    # --- identities on the dataset
    n = df["spkts"] + df["dpkts"]
    pos = df["dur"] > 0
    rate = ((n - 1) / df["dur"])[pos]
    e = rel_err(rate.to_numpy(float), df.loc[pos, "rate"].to_numpy(float))
    add("identity", "rate", "median_rel_err", fmt(np.median(e)))
    add("identity", "rate", "share_within_1e-3", fmt((e <= 1e-3).mean()))
    m = (df["spkts"] > 1) & pos
    sin = df.loc[m, "dur"] * 1000 / (df.loc[m, "spkts"] - 1)
    e = rel_err(sin.to_numpy(float), df.loc[m, "sinpkt"].to_numpy(float))
    add("identity", "sinpkt", "median_rel_err", fmt(np.median(e)))
    m = df["spkts"] > 0
    e = rel_err((df.loc[m, "sbytes"] / df.loc[m, "spkts"]).to_numpy(float), df.loc[m, "smean"].to_numpy(float))
    add("identity", "smean", "median_rel_err", fmt(np.median(e)))
    m = df["dpkts"] > 0
    e = rel_err((df.loc[m, "dbytes"] / df.loc[m, "dpkts"]).to_numpy(float), df.loc[m, "dmean"].to_numpy(float))
    add("identity", "dmean", "median_rel_err", fmt(np.median(e)))
    m = pos & (df["sload"] > 0)
    e = rel_err((df.loc[m, "sbytes"] * 8 / df.loc[m, "dur"]).to_numpy(float), df.loc[m, "sload"].to_numpy(float))
    add("identity", "sload", "median_rel_err", fmt(np.median(e)))
    m = pos & (df["dload"] > 0)
    e = rel_err((df.loc[m, "dbytes"] * 8 / df.loc[m, "dur"]).to_numpy(float), df.loc[m, "dload"].to_numpy(float))
    add("identity", "dload", "median_rel_err", fmt(np.median(e)))
    e = np.abs((df["synack"] + df["ackdat"] - df["tcprtt"]).to_numpy(float))
    add("identity", "tcprtt", "max_abs_err_vs_synack_plus_ackdat", fmt(e.max()))
    add("identity", "sbytes", "min", fmt(df["sbytes"].min()))
    add("identity", "dur", "max", fmt(df["dur"].max()))
    add("identity", "swin", "values", "|".join(str(int(v)) for v in sorted(df["swin"].unique())))

    # --- categorical x label
    for col in ["proto", "state", "service"]:
        ct = df.groupby([col, data.TARGET]).size().unstack(fill_value=0)
        keep = ct.sum(axis=1).sort_values(ascending=False, kind="stable").head(15 if col == "proto" else 30)
        for lvl in sorted(keep.index):
            add("categorical", col, f"{lvl}:normal", int(ct.loc[lvl].get(0, 0)))
            add("categorical", col, f"{lvl}:attack", int(ct.loc[lvl].get(1, 0)))
        add("categorical", col, "n_levels", df[col].nunique())

    # --- ranges on normal rows (for live_reference.json)
    normal = df[df[data.TARGET] == 0]
    for f in LIVE_FEATURES:
        if f in data.CATEGORICAL:
            continue
        v = normal[f].to_numpy(float)
        add("range", f, "min", fmt(v.min()))
        add("range", f, "p01", fmt(np.percentile(v, 1)))
        for q in range(10, 100, 10):
            add("range", f, f"p{q:02d}", fmt(np.percentile(v, q)))
        add("range", f, "p99", fmt(np.percentile(v, 99)))
        add("range", f, "max", fmt(v.max()))
    return rows


def main() -> None:
    train, _ = data.load_official()
    rows = build_rows(train)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["section", "feature", "key", "value"])
        w.writerows(rows)
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
