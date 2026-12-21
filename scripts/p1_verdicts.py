"""Mechanical verdict table for H1-H6 -> results/paper1/tables/h_verdicts.csv (negative results stated as plainly as positive).
Reads {stage}_holm_family.csv (from p1_tables.py), stored npz (cluster bootstrap on A), random-k and stress tables.
usage: p1_verdicts.py --stage confirm|dev [--seeds ...]"""
import argparse, json, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from scipy import stats as sps
from ids import metrics, stats as ist

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="confirm"); ap.add_argument("--seeds", nargs="+", type=int, default=list(range(10)))
    a = ap.parse_args(); st = a.stage; pre = "" if st == "confirm" else "dev_"
    T = R / "tables"; fz = json.loads((R / "FROZEN.json").read_text()); V = fz["backbone"]["variant"]
    fam = pd.read_csv(T / f"{pre}holm_family.csv"); rows = []
    # cluster bootstrap over test rows for H1 FPR@R95 on A (L2 - L1), shared groups, mean over seeds
    boot = {}
    na, nb, groups = [], [], None
    for s in a.seeds:
        try: zb, zm = load(st, f"A_s{s}_xgboost_bin"), load(st, f"A_s{s}_xgboost_{V}")
        except FileNotFoundError: continue
        yb = zb["yb_test"].astype(int); neg = (yb == 0)
        pb = zb["P_test"].astype(float)[:, 1]; tb = metrics.r95_threshold(zb["yb_val"].astype(int), zb["P_val"].astype(float)[:, 1])
        pm = 1 - zm["P_test"].astype(float)[:, 0]; tm = metrics.r95_threshold(zm["yb_val"].astype(int), 1 - zm["P_val"].astype(float)[:, 0])
        na.append(((pm >= tm) & neg).astype(float)); nb.append(((pb >= tb) & neg).astype(float)); groups = zb["group_test"]
    if na:
        den = np.tile(neg.astype(float), (len(na), 1))
        e, lo, hi = ist.cluster_bootstrap_ratio_diff(groups, np.array(na), den, np.array(nb), den, n_boot=2000, seed=0)
        boot["H1_A"] = (e, lo, hi, len(na))
    rk = pd.read_csv(T / f"{pre}random_k.csv") if (T / f"{pre}random_k.csv").exists() else None
    ps = pd.read_csv(T / f"{pre}ladder_per_seed.csv")
    stress = pd.read_csv(T / f"{pre}stress.csv") if (T / f"{pre}stress.csv").exists() else None
    for _, r in fam.iterrows():
        hid = r["id"]; kind = hid.split("_")[0]
        if kind == "H1":
            v = "supported" if (r.pass_margin and r.p_holm < 0.05) else ("harmful" if r.lo2 > 0.01 else "not shown")
            note = f"bootstrap columns = cluster bootstrap of FPR at the VAL-fixed R95 threshold (L2-L1, test rows resampled by group, A only); t-interval columns use FPR at 95% recall on test; dAUC {r.est:+.4f} [{r.lo:+.4f},{r.hi:+.4f}]; dFPR@R95 {r.est2:+.4f} (upper {r.hi2:+.4f}, lower {r.lo2:+.4f}); margins AUC>=-0.005, FPR<=+0.01"
        elif kind == "H2": v = ist.classify("lower", r.lo, r.hi, r.p_holm, delta=0.01); note = "ECE after - before; margin 0.01"
        elif kind == "H3": v = ist.classify("lower", r.lo, r.hi, r.p_holm, delta=0.0); note = "NLL after - before"
        elif kind == "H4": v = ist.classify("lower", r.lo, r.hi, r.p_holm, delta=0.02); note = "band auto error - max-prob selective risk at equal coverage; margin 2 pp"
        elif kind == "H5":
            v = ist.classify("noninf", r.lo, r.hi, r.p_holm, margin=-0.01); note = "L5 - L2 macro-F1, margin -1 pp"
            beats = None
            if rk is not None and "L5_macro_f1" in ps:
                m = rk.groupby(["protocol", "seed"]).macro_f1.mean().reset_index().merge(ps[["protocol", "seed", "L5_macro_f1"]], on=["protocol", "seed"])
                d = (m.L5_macro_f1 - m.macro_f1).to_numpy()
                if len(d) > 1:
                    mm, lo, hi = np.mean(d), *sps.t.interval(0.95, len(d) - 1, loc=np.mean(d), scale=sps.sem(d)); beats = bool(lo > 0)
                    note += f"; vs random-k {mm:+.4f} [{lo:+.4f},{hi:+.4f}]"
            more = None
            if stress is not None:
                g = stress[(stress.sttl == 31)].groupby("arm").recall.mean()
                if {"S0", "S1"} <= set(g.index): more = bool(g["S1"] > g["S0"]); note += f"; stress recall at sttl=31 S1 {g['S1']:.3f} vs S0 {g['S0']:.3f}"
            if v == "supported" and not (beats or more): v = "non-inferior only (no better than random-k, no better stress recall)"
        else: continue
        b = boot.get(hid)
        rows.append({"id": hid, "statement": r["stat"], "estimate": r["est"], "lo": r["lo"], "hi": r["hi"], "p": r["p"], "p_holm": r["p_holm"],
                     "wilcoxon_p": r.get("wilcoxon_p", np.nan), "boot_est": b[0] if b else np.nan, "boot_lo": b[1] if b else np.nan,
                     "boot_hi": b[2] if b else np.nan, "verdict": v, "note": note})
    # H6 exploratory (dev only: the confirmatory matrix has no unweighted XGBoost 10-class arm)
    x = T / "i1_xgb_variants_val.csv"
    if x.exists():
        d = pd.read_csv(x); g = d.groupby("variant")[["rec_Fuzzers", "rec_Analysis"]].mean()
        rows.append({"id": "H6_exploratory_dev", "statement": "weak-class recall with imbalance handling vs none (dev VAL, exploratory)",
                     "estimate": g.loc["multi-sqrt", "rec_Fuzzers"] - g.loc["multi", "rec_Fuzzers"], "verdict": "see note",
                     "note": f"Fuzzers recall none {g.loc['multi','rec_Fuzzers']:.3f} -> sqrt {g.loc['multi-sqrt','rec_Fuzzers']:.3f}; Analysis {g.loc['multi','rec_Analysis']:.3f} -> {g.loc['multi-sqrt','rec_Analysis']:.3f}"})
    out = pd.DataFrame(rows); out.to_csv(T / ("h_verdicts.csv" if st == "confirm" else "dev_h_verdicts.csv"), index=False)
    pd.set_option("display.width", 220); pd.set_option("display.max_colwidth", 90); print(out[["id", "estimate", "lo", "hi", "p_holm", "boot_lo", "boot_hi", "verdict"]].round(4))
main()
