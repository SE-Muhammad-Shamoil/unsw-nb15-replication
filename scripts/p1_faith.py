"""Faithfulness of per-alert explanations and the TTL stress test (design section 6, Iteration 4).
usage: p1_faith.py --stage dev|confirm --protocol A B --seed 100 --part val|test [--n-alerts 3000]
Arms: S0 (42 features), S1 (frozen compact set) [, S2 TTL-free]. Features = encoded columns (one-hot columns separate).
Writes tables/{pre}faithfulness.csv, {pre}deletion_curves.csv, {pre}stress.csv. 1 thread; ~1 GB (data preparation)."""
import argparse, json, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd, xgboost as xgb
from ids import data, explain, metrics

MS = [0, 1, 2, 3, 5, 8, 12, 20]
GRID = [31, 62, 254]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="confirm"); ap.add_argument("--protocol", nargs="+", default=["A", "B"])
    ap.add_argument("--seed", nargs="+", type=int, required=True); ap.add_argument("--part", default="test", choices=["val", "test"])
    ap.add_argument("--n-alerts", type=int, default=3000); ap.add_argument("--sample", type=float, default=None); ap.add_argument("--pre", default=None)
    a = ap.parse_args(); st = a.stage; pre = a.pre if a.pre is not None else ("" if st == "confirm" else "dev_")
    fz = json.loads((R / "FROZEN.json").read_text()); V = fz["backbone"]["variant"]
    arms = {"S0": V, "S1": f"{V}-fs={fz['feature_set']['name']}", "S2": f"{V}-fs={fz['arms']['S2']}"}
    fr, dr, sr = [], [], []
    for proto in a.protocol:
        for seed in a.seed:
            tr, te, info = data.outer_frames(proto, seed)
            p = pipeline.prepare(proto, seed, sample=a.sample, frames=(tr, te, info))
            if a.sample: tr = pipeline.subsample_frame(tr, a.sample, seed)
            tr = tr.reset_index(drop=True)
            raw = tr.iloc[p.idx["fit"]]["sttl"].to_numpy(float); mn, mx = raw.min(), raw.max()
            scol = [i for i, n in enumerate(p.feature_names) if n == "num__sttl"][0]
            rng = np.random.default_rng(seed)
            for arm, var in arms.items():
                key = f"{proto}_s{seed}_xgboost_{var}"
                bst = xgb.Booster(); bst.load_model(str(R / st / "models" / f"{key}.main.json"))
                cols = pipeline.select_columns(p, pipeline.parse_variant(var), seed, ROOT)
                sl = (lambda M: M) if cols is None else (lambda M: M[:, cols])
                z = load(st, key)
                sv = 1 - z["P_val"].astype(float)[:, 0]; thr = metrics.r95_threshold(z["yb_val"].astype(int), sv)
                Xp, ybp = p.X[a.part], p.yb[a.part]
                # ---- stress test on attack rows of `part`
                att = ybp == 1; has = cols is None or scol in set(cols.tolist())
                rec = {"unshifted": float(((1 - bst.predict(xgb.DMatrix(sl(Xp[att])))[:, 0]) >= thr).mean())}
                for t in GRID:
                    if has:
                        X = Xp[att].copy(); X[:, scol] = (t - mn) / (mx - mn)
                        rec[t] = float(((1 - bst.predict(xgb.DMatrix(sl(X)))[:, 0]) >= thr).mean())
                    else: rec[t] = rec["unshifted"]
                for k, v in rec.items(): sr.append({"protocol": proto, "seed": seed, "arm": arm, "part": a.part, "sttl": k if k != "unshifted" else -1, "recall": v, "has_sttl": has})
                if arm == "S2": continue  # no SHAP faithfulness needed for the TTL-free arm
                # ---- faithfulness on predicted-attack alerts of VAL
                Xv = sl(p.X["val"]); P = bst.predict(xgb.DMatrix(Xv)); alert = np.where(P.argmax(1) != 0)[0]
                pick = rng.choice(alert, size=min(a.n_alerts, len(alert)), replace=False); Xa = Xv[pick]; cls = P[pick].argmax(1)
                c = bst.predict(xgb.DMatrix(Xa), pred_contribs=True)  # (n, K, F+1)
                order = explain.per_alert_order(c, cls); bg = explain.background(sl(p.X["fit"]))
                prob = lambda M: bst.predict(xgb.DMatrix(np.ascontiguousarray(M, dtype=np.float32)))
                F = Xa.shape[1]; msx = [m for m in MS if m <= F]
                orders = {"shap": order, "random": explain.random_order(len(Xa), F, seed), "least": explain.reverse_order(order)}
                row = {"protocol": proto, "seed": seed, "arm": arm, "n_alerts": len(Xa), "n_features": F}
                for name, o in orders.items():
                    dc = explain.deletion_curve(prob, Xa, o, bg, msx, cls); ic = explain.insertion_curve(prob, Xa, o, bg, msx, cls)
                    row[f"deletion_auc_{name}"] = explain.curve_auc(msx, dc); row[f"insertion_auc_{name}"] = explain.curve_auc(msx, ic)
                    m5 = min(5, F - 1)
                    row[f"comprehensiveness_{name}"] = explain.comprehensiveness(prob, Xa, o, bg, m5, cls)
                    row[f"sufficiency_{name}"] = explain.sufficiency(prob, Xa, o, bg, m5, cls)
                    for m, v in zip(msx, dc): dr.append({"protocol": proto, "seed": seed, "arm": arm, "order": name, "m": m, "p_class": float(v)})
                # stability: alert vs nearest same-class FIT row (2,000 reference rows)
                ref = rng.choice(len(p.X["fit"]), size=2000, replace=False); Xr = sl(p.X["fit"])[ref]
                cr = bst.predict(xgb.DMatrix(Xr), pred_contribs=True); pr = bst.predict(xgb.DMatrix(Xr)).argmax(1)
                A_ = np.abs(c[np.arange(len(c)), cls, :-1]); R_ = np.abs(cr[np.arange(len(cr)), pr, :-1])
                ns = explain.nn_stability(Xr, R_, pr, Xa, A_, cls, k=min(10, F))
                row["nn_stability_spearman_top10"] = float(np.nanmean(ns))
                fr.append(row); print(proto, seed, arm, {k: round(v, 3) for k, v in row.items() if isinstance(v, float)}, flush=True)
    T = R / "tables"
    def add(path, new):
        df = pd.DataFrame(new)
        if path.exists():
            old = pd.read_csv(path); keys = [k for k in ("protocol", "seed", "arm", "order", "m", "sttl", "part") if k in df]
            old = old.merge(df[keys].drop_duplicates(), on=keys, how="left", indicator=True); old = old[old["_merge"] == "left_only"].drop(columns="_merge")
            df = pd.concat([old, df], ignore_index=True)
        df.to_csv(path, index=False)
    add(T / f"{pre}faithfulness.csv", fr); add(T / f"{pre}deletion_curves.csv", dr); add(T / f"{pre}stress.csv", sr)
main()
