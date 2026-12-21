"""Iteration 4 step 1: SHAP (pred_contribs) and permutation importance on VAL, per (protocol, dev seed).
usage: p1_i4_rank.py <variant>   (backbone variant, e.g. multi-sqrt-tune3) -> tables/i4_rankings.csv"""
import sys, time
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd, xgboost as xgb
from sklearn.metrics import f1_score
from ids import explain

def orig(n): return n.split("__", 1)[1].rsplit("_", 1)[0] if n.startswith("cat__") else n.split("__", 1)[1]

def main(var):
    rows = []
    for proto in "AB":
        for seed in (100, 101, 102):
            key = f"{proto}_s{seed}_xgboost_{var}"
            p = pipeline.prepare(proto, seed)
            names = p.feature_names
            owner = np.array([next((c for c in ("proto", "service", "state") if n.startswith(f"cat__{c}_")), None) or n.split("__", 1)[1] for n in names])
            feats = list(dict.fromkeys(owner))
            bst = xgb.Booster(); bst.load_model(str(R / "dev" / "models" / f"{key}.main.json"))
            Xv, yv = p.X["val"], p.y["val"]
            sub = np.random.default_rng(seed).choice(len(Xv), 10000, replace=False)
            Xs = Xv[sub[:5000]]  # SHAP on 5,000 VAL rows (RAM rule), permutation on 10,000
            Xv, yv = Xv[sub], yv[sub]
            imp = []
            for i in range(0, len(Xs), 2500):
                c = bst.predict(xgb.DMatrix(Xs[i:i + 2500]), pred_contribs=True)
                imp.append((np.abs(c[:, :, :-1]).sum(axis=0), len(c)))
            tot = sum(a for a, _ in imp) / len(Xs)             # (K, F) mean |SHAP|
            tot = tot / np.where(tot.sum(1, keepdims=True) > 0, tot.sum(1, keepdims=True), 1)
            col_imp = tot.mean(0)
            shap = {f: float(col_imp[owner == f].sum()) for f in feats}
            base = f1_score(yv, bst.predict(xgb.DMatrix(Xv)).argmax(1), average="macro", labels=list(range(10)))
            rng = np.random.default_rng(seed); perm = {}
            for f in feats:
                cols = np.where(owner == f)[0]; drops = []
                for _ in range(2):
                    Xp = Xv.copy(); Xp[:, cols] = Xv[rng.permutation(len(Xv))][:, cols]
                    drops.append(base - f1_score(yv, bst.predict(xgb.DMatrix(Xp)).argmax(1), average="macro", labels=list(range(10))))
                perm[f] = float(np.mean(drops))
            for f in feats: rows.append({"protocol": proto, "seed": seed, "feature": f, "shap": shap[f], "perm": perm[f]})
            print(key, "base macro-F1 %.4f" % base, flush=True)
    pd.DataFrame(rows).to_csv(R / "tables" / "i4_rankings.csv", index=False)

if __name__ == "__main__": main(sys.argv[1])
