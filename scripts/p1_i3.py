"""Iteration 3: margin band M vs Mondrian conformal C, tau_type; all gates on VAL of dev seeds.
usage: p1_i3.py <model> <variant> <calibrator>"""
import sys
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from ids import calib, metrics, selective as S
from scipy import stats

def calibrated(z, cname):
    Pc, Pv, Pt = (z[f"P_{s}"].astype(float) for s in ("cal", "val", "test"))
    cal = calib.MULTICLASS[cname]().fit(Pc, z["y_cal"].astype(int))
    return cal.predict(Pc), cal.predict(Pv), cal.predict(Pt)

def m_at_coverage(p, yb, target=0.90, ncand=300):
    """margin band with VAL coverage >= target and lowest auto error (grid over quantile pairs)."""
    cand = np.unique(np.quantile(p, np.linspace(0, 1, ncand)))
    cand = np.concatenate([[0.0], cand, [1.0 + 1e-9]])
    best = None
    for i, lo in enumerate(cand):
        for hi in cand[i:]:
            d = S.apply_band(p, lo, hi)
            cov = (d != S.REVIEW).mean()
            if cov < target: continue
            err = S.decision_metrics(yb, d)["auto_error"]
            if best is None or err < best[0]: best = (err, lo, hi, cov)
    return best

def c_at_coverage(Pcal, ycal, Pval, yb, target=0.90):
    """conformal (10-class sets, singleton = auto, binary-collapsed error). Returns the alpha with the
    highest VAL coverage (the grid shows 90% is not reachable for C); err/alpha/cov at that point."""
    best = None
    for a in np.concatenate([np.linspace(0.02, 0.4, 77), np.linspace(0.45, 0.9, 10)]):
        q = S.fit_mondrian_lac(Pcal, ycal, a)
        d10 = S.conformal_decisions(S.predict_sets(Pval, q))
        d = np.where(d10 == S.REVIEW, S.REVIEW, (d10 != 0).astype(int))
        m = S.decision_metrics(yb, d)
        if best is None or m["coverage"] > best[3]: best = (m["auto_error"], a, None, m["coverage"])
    return best


def tau_type(Pv, yv):
    """smallest tau with top-type accuracy >= 0.90 among true attacks with P_cond top >= tau (VAL)."""
    att = yv != 0
    Pa = Pv[att][:, 1:]; cond = Pa / np.maximum(Pa.sum(1, keepdims=True), 1e-12)
    top, arg = cond.max(1), cond.argmax(1) + 1
    ok = arg == yv[att]
    for t in np.linspace(0, 0.999, 500):
        sel = top >= t
        if sel.sum() >= 20 and ok[sel].mean() >= 0.90:
            return float(t), float(sel.mean()), float(ok[sel].mean())
    return None, 0.0, float("nan")

def run(model, var, cname, seeds=(100, 101, 102), stage="dev"):
    rows = []
    for proto in "AB":
        for seed in seeds:
            z = load(stage, f"{proto}_s{seed}_{model}_{var}")
            Pc, Pv, Pt = calibrated(z, cname)
            ycal, yv, ybv, ybt = z["y_cal"].astype(int), z["y_val"].astype(int), z["yb_val"].astype(int), z["yb_test"].astype(int)
            pv, pt = calib.p_attack(Pv), calib.p_attack(Pt)
            thr = metrics.r95_threshold(ybv, pv)
            l1 = S.decision_metrics(ybv, (pv >= thr).astype(int))
            band = S.fit_margin_band(pv, ybv)
            dv = S.apply_band(pv, band["t_lo"], band["t_hi"]); mv = S.decision_metrics(ybv, dv)
            dt_ = S.decision_metrics(ybt, S.apply_band(pt, band["t_lo"], band["t_hi"]))
            mc = m_at_coverage(pv, ybv); cc = c_at_coverage(Pc, ycal, Pv, ybv); mcm = m_at_coverage(pv, ybv, target=cc[3])
            tt = tau_type(Pv, yv)
            row = {"protocol": proto, "seed": seed, "r95_thr": thr, "L1_val_fpr": l1["auto_fpr"], "L1_val_fnr": l1["auto_fnr"],
                   "band_t_lo": band["t_lo"], "band_t_hi": band["t_hi"], "band_feasible": band["feasible"], "band_shortfall": band["shortfall"],
                   "M_val_cov": mv["coverage"], "M_val_fpr": mv["auto_fpr"], "M_val_fnr": mv["auto_fnr"], "M_val_review": mv["review_rate"],
                   "M_test_cov": dt_["coverage"], "M_test_fpr": dt_["auto_fpr"], "M_test_fnr": dt_["auto_fnr"],
                   "M90_err": mc[0], "M90_cov": mc[3], "Cmax_err": cc[0], "Cmax_alpha": cc[1], "Cmax_cov": cc[3], "M_at_Cmax_err": mcm[0],
                   "tau_type": tt[0], "tau_cover": tt[1], "tau_acc": tt[2]}
            rows.append(row)
    return pd.DataFrame(rows)

if __name__ == "__main__":
    model, var, cname = sys.argv[1:4]
    df = run(model, var, cname)
    df.to_csv(R / "tables" / "i3_band_dev.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    print(df.round(4).T)
    d = df.M_at_Cmax_err - df.Cmax_err
    m = d.mean(); h = stats.t.ppf(.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
    print("M-C auto error at matched coverage (C max): mean %.4f CI [%.4f, %.4f] n=%d" % (m, m - h, m + h, len(d)))
