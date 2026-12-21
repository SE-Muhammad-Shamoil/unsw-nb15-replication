"""Iteration 4: arms on VAL: macro-F1 (from stored preds) + TTL stress test (from saved boosters).
usage: p1_i4_eval.py <S1 featureset> <S2 featureset> <S4 featureset> <k_random> <n_draws>  -> tables/i4_arms_val.csv"""
import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd, xgboost as xgb
from sklearn.metrics import roc_auc_score
from ids import data, metrics

BASE = "multi-sqrt-tune6"
GRID = [31, 62, 254]

def arms(s1, s2, s4, krand, ndraw):
    a = [("S0", BASE), ("S1", f"{BASE}-fs={s1}"), ("S2", f"{BASE}-fs={s2}"), ("S4", f"{BASE}-fs={s4}")]
    a += [("S3", f"{BASE}-rk{krand}d{d}") for d in range(ndraw)]
    return a

def main(s1, s2, s4, krand, ndraw):
    rows = []
    for proto in "AB":
        for seed in (100, 101, 102):
            tr, te, info = data.outer_frames(proto, seed)
            p = pipeline.prepare(proto, seed, frames=(tr, te, info))
            tr = tr.reset_index(drop=True)
            raw_fit = tr.iloc[p.idx["fit"]]["sttl"].to_numpy(float); mn, mx = raw_fit.min(), raw_fit.max()
            scol = [i for i, n in enumerate(p.feature_names) if n == "num__sttl"][0]
            att = p.yb["val"] == 1
            for arm, var in arms(s1, s2, s4, krand, ndraw):
                key = f"{proto}_s{seed}_xgboost_{var}"
                z = load("dev", key)
                P = z["P_val"].astype(float); y = z["y_val"].astype(int); yb = z["yb_val"].astype(int)
                from sklearn.metrics import f1_score
                s = 1 - P[:, 0]
                thr = metrics.r95_threshold(yb, s)
                row = {"protocol": proto, "seed": seed, "arm": arm, "variant": var,
                       "macro_f1": f1_score(y, P.argmax(1), average="macro", labels=list(range(10)), zero_division=0),
                       "auc": roc_auc_score(yb, s), "fpr95": metrics.fpr_at_recall(yb, s),
                       "recall_r95": float((s[att] >= thr).mean())}
                v = pipeline.parse_variant(var); cols = pipeline.select_columns(p, v, seed, ROOT)
                has = cols is None or scol in set(cols.tolist()); row["has_sttl"] = bool(has)
                row["n_cols"] = int(p.X["val"].shape[1] if cols is None else len(cols))
                bst = xgb.Booster(); bst.load_model(str(R / "dev" / "models" / f"{key}.main.json"))
                for t in GRID:
                    if not has: row[f"recall_sttl{t}"] = row["recall_r95"]; continue
                    X = p.X["val"][att].copy(); X[:, scol] = (t - mn) / (mx - mn)
                    Xs = X if cols is None else X[:, cols]
                    pr = bst.predict(xgb.DMatrix(Xs)); row[f"recall_sttl{t}"] = float(((1 - pr[:, 0]) >= thr).mean())
                rows.append(row)
            print(proto, seed, "done", flush=True)
    pd.DataFrame(rows).to_csv(R / "tables" / "i4_arms_val.csv", index=False)

if __name__ == "__main__":
    a = sys.argv[1:]; main(a[0], a[1], a[2], int(a[3]), int(a[4]))
