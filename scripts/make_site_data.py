"""Generate the website's data files from results/ (no hand-typed numbers).

Writes frontend/public/data/results.json and copies the exported model + golden outputs to frontend/public/model/.
Run again whenever results change (e.g. after the Colab gap study is analysed).
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import data  # noqa: E402

PUB = ROOT / "frontend" / "public"
(PUB / "data").mkdir(parents=True, exist_ok=True)
(PUB / "model").mkdir(parents=True, exist_ok=True)


def clean(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.replace({np.nan: None}).to_json(orient="records"))


def dataset_facts() -> dict:
    tr, te = data.load_official()
    feats = data.feature_columns(tr)

    def key(df):  # features + label
        return pd.util.hash_pandas_object(df[feats + [data.TARGET]], index=False)

    ktr, kte = key(tr), key(te)
    return dict(
        train_rows=len(tr), test_rows=len(te), features=len(feats),
        train_attack_rate=float(tr[data.TARGET].mean()), test_attack_rate=float(te[data.TARGET].mean()),
        train_duplicate_rows=int(ktr.duplicated().sum()), test_duplicate_rows=int(kte.duplicated().sum()),
        test_rows_also_in_train=int(kte.isin(set(ktr)).sum()),
    )


def main() -> None:
    rep = ROOT / "results" / "replication"
    out: dict = {"generated": date.today().isoformat(), "dataset": dataset_facts()}
    vs = pd.read_csv(rep / "vs_paper.csv")
    claims = json.loads((ROOT / "results" / "paper_claims.json").read_text())
    ab = claims.get("abstract_claims")
    out["paper_abstract"] = {k: ab[k] for k in ("accuracy", "fpr", "fnr", "models")} if ab else None
    out["vs_paper"] = clean(vs[vs.protocol == "A"])
    summ = pd.read_csv(rep / "summary.csv")
    keep = ["protocol", "model", "n_seeds", "accuracy", "accuracy_lo", "accuracy_hi", "f1", "fpr", "fpr_lo", "fpr_hi",
            "roc_auc"]
    out["baseline"] = clean(summ[keep])
    gap = ROOT / "results" / "gap"
    out["gap"] = {}
    for name in ("study1_summary", "study2_summary"):
        p = gap / f"{name}.csv"
        out["gap"][name] = clean(pd.read_csv(p)) if p.exists() else None
    out["gap_runs_done"] = len(list(gap.glob("s*_*.json"))) if gap.exists() else 0
    mon = ROOT / "results" / "monitor" / "summary.csv"
    out["monitor"] = clean(pd.read_csv(mon)) if mon.exists() else None
    (PUB / "data" / "results.json").write_text(json.dumps(out, separators=(",", ":")))
    for f in ("light_model.json", "golden.json"):
        shutil.copy(ROOT / "ml-service" / "model" / f, PUB / "model" / f)
    print("wrote results.json:", {k: (len(v) if isinstance(v, list) else type(v).__name__) for k, v in out.items()})


if __name__ == "__main__":
    main()
