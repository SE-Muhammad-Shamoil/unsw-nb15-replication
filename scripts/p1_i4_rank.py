"""SHAP (pred_contribs) and permutation importance on VAL, per (protocol, seed), original-feature level.
usage: p1_i4_rank.py <variant> [--stage dev|confirm] [--seeds 100 101 102] [--out i4_rankings.csv]
Final-model ranking: variant = <backbone>-fs=<final set>. SHAP on 5,000 VAL rows (RAM rule), permutation on 10,000 (2 repeats), 1 thread."""
import argparse, sys
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd, xgboost as xgb
from sklearn.metrics import f1_score

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("variant"); ap.add_argument("--stage", default="dev")
    ap.add_argument("--seeds", nargs="+", type=int, default=[100, 101, 102]); ap.add_argument("--out", default="i4_rankings.csv")
    ap.add_argument("--nthread", type=int, default=0)
    a = ap.parse_args(); rows = []
    for proto in "AB":
        for seed in a.seeds:
            key = f"{proto}_s{seed}_xgboost_{a.variant}"
            p = pipeline.prepare(proto, seed); names = p.feature_names
            cols = pipeline.select_columns(p, pipeline.parse_variant(a.variant), seed, ROOT)
            cols = np.arange(len(names)) if cols is None else cols
            owner = np.array([next((c for c in ("proto", "service", "state") if names[i].startswith(f"cat__{c}_")), None) or names[i].split("__", 1)[1] for i in cols])
            feats = list(dict.fromkeys(owner))
            bst = xgb.Booster(); bst.load_model(str(R / a.stage / "models" / f"{key}.main.json"))
            if a.nthread: bst.set_param({"nthread": a.nthread})
            Xv, yv = p.X["val"][:, cols], p.y["val"]
            sub = np.random.default_rng(seed).choice(len(Xv), min(10000, len(Xv)), replace=False)
            Xs = Xv[sub[:5000]]; Xv, yv = Xv[sub], yv[sub]
            tot = 0
            for i in range(0, len(Xs), 2500):
                c = bst.predict(xgb.DMatrix(Xs[i:i + 2500]), pred_contribs=True); tot = tot + np.abs(c[:, :, :-1]).sum(axis=0)
            tot = tot / len(Xs); tot = tot / np.where(tot.sum(1, keepdims=True) > 0, tot.sum(1, keepdims=True), 1)
            col_imp = tot.mean(0); shap = {f: float(col_imp[owner == f].sum()) for f in feats}
            f1 = lambda M: f1_score(yv, bst.predict(xgb.DMatrix(M)).argmax(1), average="macro", labels=list(range(10)))
            base = f1(Xv); rng = np.random.default_rng(seed); perm = {}
            for f in feats:
                cc = np.where(owner == f)[0]; drops = []
                for _ in range(2):
                    Xp = Xv.copy(); Xp[:, cc] = Xv[rng.permutation(len(Xv))][:, cc]; drops.append(base - f1(Xp))
                perm[f] = float(np.mean(drops))
            for f in feats: rows.append({"protocol": proto, "seed": seed, "feature": f, "shap": shap[f], "perm": perm[f]})
            print(key, "base macro-F1 %.4f" % base, flush=True)
    pd.DataFrame(rows).to_csv(R / "tables" / a.out, index=False)
main()
