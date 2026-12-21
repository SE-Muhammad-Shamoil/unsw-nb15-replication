"""Iteration 2: calibrators (fit on CAL) evaluated on VAL (gate) and TEST (reported), post-hoc.
usage: p1_i2.py <variant> [<variant> ...]   -> results/paper1/tables/i2_*.csv"""
import sys, glob
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from sklearn.metrics import roc_auc_score
from ids import calib, metrics

ORDER_M = ["none", "temperature", "isotonic", "dirichlet"]
ORDER_B = ["none", "platt", "isotonic"]

def run(models_variants, stage="dev", seeds=(100, 101, 102)):
    rows, brows = [], []
    for model, var in models_variants:
        for proto in "AB":
            for seed in seeds:
                key = f"{proto}_s{seed}_{model}_{var}"
                try: z = load(stage, key)
                except FileNotFoundError: continue
                Pc, Pv, Pt = (z[f"P_{s}"].astype(float) for s in ("cal", "val", "test"))
                yc, yv, yt = (z[f"y_{s}"].astype(int) for s in ("cal", "val", "test"))
                ybc, ybv, ybt = (z[f"yb_{s}"].astype(int) for s in ("cal", "val", "test"))
                for cn in ORDER_M:
                    cal = calib.MULTICLASS[cn]().fit(Pc, yc)
                    for part, P, y in (("val", Pv, yv), ("test", Pt, yt)):
                        q = calib.prob_quality(cal.predict(P), y)
                        rows.append({"model": model, "variant": var, "protocol": proto, "seed": seed, "calibrator": cn, "part": part, **q})
                pc, pv, pt = (calib.p_attack(P) for P in (Pc, Pv, Pt))
                for cn in ORDER_B:
                    cal = calib.BINARY[cn]().fit(pc, ybc)
                    for part, p, yb in (("val", pv, ybv), ("test", pt, ybt)):
                        pp = np.clip(cal.predict(p), 1e-7, 1 - 1e-7)
                        brows.append({"model": model, "variant": var, "protocol": proto, "seed": seed, "calibrator": cn, "part": part,
                                      "ece": calib.ece_binary(pp, yb), "brier": float(((pp - yb) ** 2).mean()),
                                      "nll": float(-(yb * np.log(pp) + (1 - yb) * np.log(1 - pp)).mean())})
    return pd.DataFrame(rows), pd.DataFrame(brows)

def pick(df, order, tol=0.002):
    """lowest mean VAL NLL; any calibrator within tol of the best -> the simplest (earliest in order)."""
    m = df[df.part == "val"].groupby("calibrator").nll.mean().reindex(order)
    ok = [c for c in order if m[c] <= m.min() + tol]
    return ok[0], m

if __name__ == "__main__":
    mv = [tuple(a.split(":")) for a in sys.argv[1:]]
    m, b = run(mv)
    m.to_csv(R / "tables" / "i2_multiclass_calibration.csv", index=False)
    b.to_csv(R / "tables" / "i2_pattack_calibration.csv", index=False)
    pd.set_option("display.width", 200)
    for (model, var), g in m.groupby(["model", "variant"]):
        c, mm = pick(g, ORDER_M)
        print(model, var, "multi pick:", c, mm.round(4).to_dict())
        print(g[g.part == "val"].groupby("calibrator")[["ece", "brier", "nll"]].mean().round(4))
        print(g[g.part == "test"].groupby(["protocol", "calibrator"])[["ece", "nll"]].mean().round(4).unstack(0))
