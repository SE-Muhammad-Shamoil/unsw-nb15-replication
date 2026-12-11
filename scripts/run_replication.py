"""Run every (protocol, model, seed) once; write one JSON per run; skip finished runs.

Usage:
    python scripts/run_replication.py --protocols A B --models all --seeds 0 1 2 3 4
    python scripts/run_replication.py --summarise
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ids import data, metrics, models, stats  # noqa: E402

OUT = ROOT / "results" / "replication"
METRICS = ["accuracy", "precision", "recall", "f1", "macro_f1", "roc_auc", "fpr", "fnr"]


def run_one(protocol: str, model_name: str, seed: int, split) -> dict:
    clf = models.build(model_name, seed)
    t0 = time.perf_counter()
    clf.fit(split.X_train, split.y_train)
    fit_s = time.perf_counter() - t0
    score = clf.predict_proba(split.X_test)[:, 1]
    pred = (score >= 0.5).astype(int)
    res = metrics.binary_metrics(split.y_test, pred, score)
    res.update(protocol=protocol, model=model_name, seed=seed, fit_seconds=fit_s, **{
        k: v for k, v in split.info.items() if k not in ("protocol", "seed")
    })
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--protocols", nargs="+", default=["A", "B"])
    ap.add_argument("--models", nargs="+", default=["all"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2, 3, 4])
    ap.add_argument("--summarise", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if not a.summarise:
        names = models.MODEL_NAMES if a.models == ["all"] else a.models
        for protocol in a.protocols:
            for seed in a.seeds:
                todo = [m for m in names if not (OUT / f"{protocol}_{m}_s{seed}.json").exists()]
                if not todo:
                    continue
                split = data.make_split(protocol, seed)
                print(f"[{protocol} s{seed}] {split.info}", flush=True)
                for m in todo:
                    res = run_one(protocol, m, seed, split)
                    (OUT / f"{protocol}_{m}_s{seed}.json").write_text(json.dumps(res, indent=2))
                    print(f"  {m:14s} acc={res['accuracy']:.4f} f1={res['f1']:.4f} "
                          f"auc={res['roc_auc']:.4f} ({res['fit_seconds']:.1f}s)", flush=True)

    import pandas as pd

    rows = [json.loads(p.read_text()) for p in sorted(OUT.glob("*_s*.json"))]
    if not rows:
        print("no results yet")
        return
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "all_runs.csv", index=False)
    stats.summarise(df, METRICS).to_csv(OUT / "summary.csv", index=False)
    pd.concat([stats.paired_differences(df, m) for m in ["accuracy", "f1", "roc_auc"]]).to_csv(
        OUT / "paired_differences.csv", index=False
    )
    print(f"wrote {len(df)} runs to {OUT}")


if __name__ == "__main__":
    main()
