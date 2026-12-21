"""Paper 1 tables from stored runs: ladder L0'-L5, Holm family H1-H5, model table, per-class table, Arm L, random-k.
usage: p1_tables.py --stage confirm|dev [--seeds 0 1 ...]   -> results/paper1/tables/<stage>_*.csv
Reads only stored npz files and FROZEN.json; never fits a base model (calibrator/band/R95 are refitted on CAL/VAL as in the
frozen pipeline, via ids.export). Statistics: t-interval over seeds (paired), Wilcoxon robustness, Holm over the H1-H5 family (m = 9).
The cluster bootstrap over test rows (design section 5) is NOT implemented here (see docs/handoff/02_paper1_dev_NOTES.md)."""
import argparse, json, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score
from ids import calib, export, metrics, selective as S
from ids.stats import wilcoxon_p

def tci(x, level=0.95):
    x = np.asarray(x, float); n = len(x); m = x.mean()
    h = stats.t.ppf((1 + level) / 2, n - 1) * x.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    return m, m - h, m + h

def holm(p):
    p = np.asarray(p, float); o = np.argsort(p); adj = np.empty_like(p); run = 0.0
    for r, i in enumerate(o):
        run = max(run, (len(p) - r) * p[i]); adj[i] = min(1.0, run)
    return adj

def bin_stats(yb, dec_pos):
    tn = ((yb == 0) & ~dec_pos).sum(); fp = ((yb == 0) & dec_pos).sum(); fn = ((yb == 1) & ~dec_pos).sum(); tp = ((yb == 1) & dec_pos).sum()
    return {"fpr": fp / max(fp + tn, 1), "recall": tp / max(tp + fn, 1), "accuracy": (tp + tn) / len(yb), "f1": 2 * tp / max(2 * tp + fp + fn, 1)}

def pipeline_metrics(z, cfg):
    """L2/L3/L4 style metrics for one multi-class run (TEST), calibrator and band from the frozen config."""
    P, y, yb = z["P_test"].astype(float), z["y_test"].astype(int), z["yb_test"].astype(int)
    s_raw = 1 - P[:, 0]; sv = 1 - z["P_val"].astype(float)[:, 0]
    out = {"auc": roc_auc_score(yb, s_raw), "fpr95_test": metrics.fpr_at_recall(yb, s_raw)}
    thr = metrics.r95_threshold(z["yb_val"].astype(int), sv); out.update({f"r95_{k}": v for k, v in bin_stats(yb, s_raw >= thr).items()})
    pred = P.argmax(1); out.update(metrics.multiclass_metrics(y, pred, labels=list(range(10))))
    out["ece_raw"] = calib.ece_top_label(P, y); out["nll_raw"] = calib.nll(P, y); out["brier_raw"] = calib.brier(P, y)
    e = export.export_arrays(z["P_cal"], z["y_cal"], z["P_val"], z["y_val"], z["yb_val"], z["P_test"], cfg)
    C = e["type_proba"].astype(float)
    out["ece_cal"] = calib.ece_top_label(C, y); out["nll_cal"] = calib.nll(C, y); out["brier_cal"] = calib.brier(C, y)
    out["ece_bin_cal"] = calib.ece_binary(e["p_attack_cal"].astype(float), yb)
    thr_c = float(e["thr_r95"]); out.update({f"r95cal_{k}": v for k, v in bin_stats(yb, e["p_attack_cal"] >= thr_c).items()})
    d = e["band_decision"]; m = S.decision_metrics(yb, d)
    out.update({f"band_{k}": v for k, v in m.items()}); out["band_t_lo"], out["band_t_hi"], out["tau_type"] = float(e["t_lo"]), float(e["t_hi"]), float(e["tau_type"])
    pc = e["p_attack_cal"].astype(float); conf = np.maximum(pc, 1 - pc)
    err_l3 = ((pc >= thr_c).astype(int) != yb).astype(float)
    out["l3_error"] = err_l3.mean()
    out["maxprob_risk_at_band_cov"] = S.risk_at_coverage(conf, err_l3, max(m["coverage"], 1e-9))
    out["aurc_maxprob"] = S.aurc(conf, err_l3); out["aurc_oracle"] = S.aurc_oracle(err_l3); out["aurc_random"] = S.aurc_random(err_l3)
    out["typed_alert_rate"] = float(e["type_known"].sum() / max((d == 1).sum(), 1))
    out["review_by_class"] = json.dumps(S.review_rates(d, y, CL))
    return out, pred

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="confirm"); ap.add_argument("--seeds", nargs="+", type=int, default=list(range(10)))
    a = ap.parse_args(); st = a.stage
    fz = json.loads((R / "FROZEN.json").read_text())
    V, F, S2 = fz["backbone"]["variant"], fz["feature_set"]["name"], fz["arms"]["S2"]
    cfg = {"calibrator": fz["calibrator"]["name"], "band": fz["band"]["margin"], "r95_recall": fz["threshold_rule"]["recall"], "tau_type_acc": fz["tau_type"]["target_accuracy"]}
    T = R / "tables"; pre = "" if st == "confirm" else "dev_"
    def ld(p, s, m, v):
        try: return load(st, f"{p}_s{s}_{m}_{v}")
        except FileNotFoundError: return None
    rows, cls_rows, model_rows, armL, rk = [], [], [], [], []
    for p in "AB":
        for s in a.seeds:
            r = {"protocol": p, "seed": s}
            zb = ld(p, s, "xgboost", "bin")
            if zb is not None:
                Pb, yb = zb["P_test"].astype(float)[:, 1], zb["yb_test"].astype(int)
                r.update({f"L0p_{k}": v for k, v in bin_stats(yb, Pb >= 0.5).items()}); r["L0p_auc"] = roc_auc_score(yb, Pb)
                thr = metrics.r95_threshold(zb["yb_val"].astype(int), zb["P_val"].astype(float)[:, 1])
                r.update({f"L1_{k}": v for k, v in bin_stats(yb, Pb >= thr).items()}); r["L1_auc"] = r["L0p_auc"]; r["L1_fpr95_test"] = metrics.fpr_at_recall(yb, Pb)
            for tag, var in (("L2", V), ("L5", f"{V}-fs={F}" if F else None), ("S2", f"{V}-fs={S2}")):
                z = ld(p, s, "xgboost", var) if var else None
                if z is None: continue
                m, pred = pipeline_metrics(z, cfg); r.update({f"{tag}_{k}": v for k, v in m.items() if k != "review_by_class"})
                r[f"{tag}_review_by_class"] = m["review_by_class"]
                if tag in ("L2", "L5"):
                    for c in metrics.per_class_table(z["y_test"].astype(int), pred, CL):
                        cls_rows.append({"rung": tag, "protocol": p, "seed": s, **c})
            zbc = ld(p, s, "xgboost", f"bin-fs={F}") if F else None
            if zbc is not None:
                Pq = zbc["P_test"].astype(float)[:, 1]; r["binc_auc"] = roc_auc_score(zbc["yb_test"].astype(int), Pq)
            for d in range(5):
                z = ld(p, s, "xgboost", f"{V}-rk{fz['arms']['krand']}d{d}")
                if z is not None:
                    P = z["P_test"].astype(float); rk.append({"protocol": p, "seed": s, "draw": d, "macro_f1": metrics.multiclass_metrics(z["y_test"].astype(int), P.argmax(1), labels=list(range(10)))["macro_f1"]})
            for m_ in ("decision_tree", "gaussian_nb", "mlp", "catboost"):
                z = ld(p, s, m_, "multi")
                if z is not None:
                    P = z["P_test"].astype(float); mm = metrics.multiclass_metrics(z["y_test"].astype(int), P.argmax(1), labels=list(range(10)))
                    model_rows.append({"model": m_, "protocol": p, "seed": s, **mm, "ece": calib.ece_top_label(P, z["y_test"].astype(int)), "nll": calib.nll(P, z["y_test"].astype(int))})
            zx = ld(p, s, "xgboost", V)
            if zx is not None:
                P = zx["P_test"].astype(float); mm = metrics.multiclass_metrics(zx["y_test"].astype(int), P.argmax(1), labels=list(range(10)))
                model_rows.append({"model": "xgboost", "protocol": p, "seed": s, **mm, "ece": calib.ece_top_label(P, zx["y_test"].astype(int)), "nll": calib.nll(P, zx["y_test"].astype(int))})
            for setname in ("live", "live_core"):
                z = ld(p, s, "xgboost", f"{V}-fs={setname}")
                if z is not None:
                    m, pred = pipeline_metrics(z, cfg)
                    pc = {c["class"]: c["recall"] for c in metrics.per_class_table(z["y_test"].astype(int), pred, CL)}
                    armL.append({"set": setname, "protocol": p, "seed": s, **{k: v for k, v in m.items() if k != "review_by_class"}, **{f"recall_{k}": v for k, v in pc.items()}, "review_by_class": m["review_by_class"]})
            rows.append(r)
    df = pd.DataFrame(rows); df.to_csv(T / f"{pre}ladder_per_seed.csv", index=False)
    summ = []
    for p in "AB":
        g = df[df.protocol == p]
        for c in g.columns:
            if c in ("protocol", "seed") or c.endswith("review_by_class") or g[c].isna().all(): continue
            m, lo, hi = tci(g[c].dropna()); summ.append({"protocol": p, "metric": c, "n": int(g[c].notna().sum()), "mean": m, "lo": lo, "hi": hi})
    pd.DataFrame(summ).to_csv(T / f"{pre}ladder_summary.csv", index=False)
    # ---- Holm family H1-H5 (m = 9)
    fam = []
    def diff(g, a_, b_): return (g[a_] - g[b_]).dropna().to_numpy()
    for p in "AB":
        g = df[df.protocol == p]
        if "L1_auc" in g and "L2_auc" in g:
            d1, d2 = diff(g, "L2_auc", "L1_auc"), diff(g, "L2_fpr95_test", "L1_fpr95_test")
            m1, l1, _ = tci(d1); m2, _, u2 = tci(d2)
            p1 = stats.ttest_1samp(d1, -0.005, alternative="greater").pvalue; p2 = stats.ttest_1samp(d2, 0.01, alternative="less").pvalue
            fam.append({"id": f"H1_{p}", "stat": "dAUC lower end >= -0.005 and dFPR@R95 upper end <= +0.01", "est": m1, "lo": l1, "hi": tci(d1)[2], "est2": m2, "lo2": tci(d2)[1], "hi2": u2, "p": max(p1, p2), "wilcoxon_p": max(wilcoxon_p(d1 + 0.005), wilcoxon_p(d2 - 0.01)), "pass_margin": bool(l1 >= -0.005 and u2 <= 0.01)})
        for hid, a_, b_, margin in (("H2", "L2_ece_cal", "L2_ece_raw", -0.01), ("H3", "L2_nll_cal", "L2_nll_raw", 0.0)):
            if a_ in g:
                d = diff(g, a_, b_); m, lo, hi = tci(d); pv = stats.ttest_1samp(d, 0, alternative="less").pvalue
                fam.append({"id": f"{hid}_{p}", "stat": f"{a_} - {b_} (<0 better)", "est": m, "lo": lo, "hi": hi, "p": pv, "wilcoxon_p": wilcoxon_p(d), "pass_margin": bool(hi < margin)})
        if "L2_band_auto_error" in g:
            d = diff(g, "L2_band_auto_error", "L2_maxprob_risk_at_band_cov"); m, lo, hi = tci(d)
            fam.append({"id": f"H4_{p}", "stat": "band auto error - max-prob risk at the same coverage (<0 better)", "est": m, "lo": lo, "hi": hi, "p": stats.ttest_1samp(d, 0, alternative="less").pvalue, "wilcoxon_p": wilcoxon_p(d), "pass_margin": bool(hi < -0.02)})
    if "L5_macro_f1" in df:
        d = (df.L5_macro_f1 - df.L2_macro_f1).dropna().to_numpy()
        if len(d):
            m, lo, hi = tci(d); fam.append({"id": "H5_pooled", "stat": "L5 - L2 macro-F1, non-inferiority margin -0.01", "est": m, "lo": lo, "hi": hi, "p": stats.ttest_1samp(d, -0.01, alternative="greater").pvalue, "wilcoxon_p": wilcoxon_p(d + 0.01), "pass_margin": bool(lo >= -0.01)})
    f = pd.DataFrame(fam)
    if len(f):
        f["p_holm"] = holm(f.p.to_numpy()); f["m_family"] = len(f)
    f.to_csv(T / f"{pre}holm_family.csv", index=False)
    pd.DataFrame(cls_rows).groupby(["rung", "protocol", "class"]).agg(precision=("precision", "mean"), recall=("recall", "mean"), f1=("f1", "mean"), support=("support", "first"), recall_sd=("recall", "std")).reset_index().to_csv(T / f"{pre}per_class.csv", index=False) if cls_rows else None
    if model_rows: pd.DataFrame(model_rows).groupby(["model", "protocol"]).mean(numeric_only=True).reset_index().drop(columns="seed").to_csv(T / f"{pre}models_10class.csv", index=False)
    if armL: pd.DataFrame(armL).to_csv(T / "arm_L_per_seed.csv" if st == "confirm" else T / "dev_arm_L_per_seed.csv", index=False)
    if rk: pd.DataFrame(rk).to_csv(T / f"{pre}random_k.csv", index=False)
    print("tables written:", sorted(x.name for x in T.glob(f"{pre}*.csv"))[:20])
main()
