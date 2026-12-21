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


def paper1_blocks(out: dict) -> None:
    """Design note section 13: Paper 1 blocks from results/paper1/tables (empty states preserved when files are missing)."""
    T = ROOT / "results" / "paper1" / "tables"
    out["improved"], out["per_type"], out["calibration"], out["coverage"], out["pipeline"] = None, None, None, None, None
    fz = ROOT / "results" / "paper1" / "FROZEN.json"
    if (T / "ladder_summary.csv").exists():
        ls = pd.read_csv(T / "ladder_summary.csv").set_index(["protocol", "metric"])
        rows = []
        def add(model, metric, p, base, imp):
            if (p, base) in ls.index and (p, imp) in ls.index:
                b, i = ls.loc[(p, base)], ls.loc[(p, imp)]
                rows.append({"model": model, "metric": f"{metric} (protocol {p})", "baseline": float(b["mean"]), "improved": float(i["mean"]), "lo": float(i["lo"]), "hi": float(i["hi"]), "protocol": p})
        for p in "AB":
            add("Paper 1 pipeline", "false-alarm rate, base-paper threshold vs auto-decided", p, "L0p_fpr", "L5_band_auto_fpr")
            add("Paper 1 pipeline", "ECE before vs after calibration", p, "L2_ece_raw", "L2_ece_cal")
            add("Paper 1 pipeline", "macro-F1, 42 features vs compact set", p, "L2_macro_f1", "L5_macro_f1")
        out["improved"] = rows
    if (T / "per_class.csv").exists():
        pc = pd.read_csv(T / "per_class.csv"); pc = pc[(pc.rung == "L5") & (pc.protocol == "A")]
        review = {}
        if (T / "ladder_per_seed.csv").exists():
            ps = pd.read_csv(T / "ladder_per_seed.csv"); col = "L5_review_by_class"
            if col in ps and ps[ps.protocol == "A"][col].notna().any():
                import numpy as np
                dd = [json.loads(x) for x in ps[ps.protocol == "A"][col].dropna()]
                review = {k: float(np.nanmean([d[k] for d in dd])) for k in dd[0]}
        out["per_type"] = [{"type": r["class"], "precision": float(r.precision), "recall": float(r.recall), "f1": float(r.f1), "n": int(r.support), "recall_sd": None if pd.isna(r.recall_sd) else float(r.recall_sd), "review_rate": review.get(r["class"])} for _, r in pc.iterrows()]
    if (T / "site_calibration_points.csv").exists():
        cp = pd.read_csv(T / "site_calibration_points.csv")
        pts = lambda k: [{"confidence": float(r.confidence), "accuracy": float(r.accuracy), "n": int(r.n)} for _, r in cp[cp.kind == k].iterrows()]
        ece = lambda k: float(cp[cp.kind == k + "_ece"].confidence.iloc[0])
        out["calibration"] = {"ece": ece("cal"), "points": pts("cal"), "ece_raw": ece("raw"), "points_raw": pts("raw")}
    if (T / "site_coverage.csv").exists():
        cv = pd.read_csv(T / "site_coverage.csv")
        out["coverage"] = {"points": [{"coverage": float(r.coverage), "false_alarm": float(r.false_alarm)} for _, r in cv.iterrows()], "random": [{"coverage": float(r.coverage), "false_alarm": float(r.random)} for _, r in cv.iterrows()]}
    if fz.exists():
        f = json.loads(fz.read_text()); out["pipeline"] = {"date": f.get("created_utc"), "commit": f.get("git_commit"), "frozen_sha256": f.get("design_sha256")}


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
    paper1_blocks(out)
    (PUB / "data" / "results.json").write_text(json.dumps(out, separators=(",", ":")))
    for f in ("light_model.json", "golden.json"):
        shutil.copy(ROOT / "ml-service" / "model" / f, PUB / "model" / f)
    print("wrote results.json:", {k: (len(v) if isinstance(v, list) else type(v).__name__) for k, v in out.items()})


if __name__ == "__main__":
    main()
