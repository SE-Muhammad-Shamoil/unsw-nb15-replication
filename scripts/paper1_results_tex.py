"""Paper 1: write LaTeX tables and number macros from results/paper1 (read only).
Output: paper/generated/p1_numbers.tex (macros) and paper/generated/p1_tables.tex (table environments).
Every number in Section Results of Paper 1 comes from here.  Run: .venv/bin/python scripts/paper1_results_tex.py"""
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "results/paper1/tables"
OUT = ROOT / "paper/generated"
OUT.mkdir(parents=True, exist_ok=True)
FIG = ROOT / "paper/paper1/figures"
FIG.mkdir(parents=True, exist_ok=True)
for f in ("fig_learning_curve", "fig_reliability", "fig_risk_coverage", "fig_fpr_shift", "fig_deletion", "fig_per_class_recall"):
    shutil.copy(ROOT / f"results/paper1/figures/{f}.pdf", FIG / f"{f}.pdf")

M: dict[str, str] = {}
ladder = pd.read_csv(T / "ladder_summary.csv")
L = {(r.protocol, r.metric): r for r in ladder.itertuples()}


def lm(p, m):
    return L[(p, m)].mean


def ci(p, m, d=3, pct=False):
    r = L[(p, m)]
    k = 100 if pct else 1
    return f"{k*r.mean:.{d}f}\\,[{k*r.lo:.{d}f}, {k*r.hi:.{d}f}]"


def pc(x, d=1):
    return f"{100*x:.{d}f}\\%"


def f3(x):
    return f"{x:.3f}"


def f4(x):
    return f"{x:.4f}"


def pp(x, d=1):
    s = f"{100*x:+.{d}f}".replace("-", "$-$")
    return s


# ---------------- macros ----------------
for p in "AB":
    P = p
    M[f"POneAucLtwo{P}"] = f4(lm(p, "L2_auc"))
    M[f"POneFprLone{P}"] = pc(lm(p, "L1_fpr"))
    M[f"POneFprLtwo{P}"] = pc(lm(p, "L2_r95_fpr"))
    M[f"POneRecLtwo{P}"] = pc(lm(p, "L2_r95_recall"))
    M[f"POneMacroLtwo{P}"] = f3(lm(p, "L2_macro_f1"))
    M[f"POneMacroLfive{P}"] = f3(lm(p, "L5_macro_f1"))
    M[f"POneEceRaw{P}"] = f3(lm(p, "L2_ece_raw"))
    M[f"POneEceCal{P}"] = f3(lm(p, "L2_ece_cal"))
    M[f"POneNllRaw{P}"] = f3(lm(p, "L2_nll_raw"))
    M[f"POneNllCal{P}"] = f3(lm(p, "L2_nll_cal"))
    M[f"POneBandCov{P}"] = pc(lm(p, "L2_band_coverage"))
    M[f"POneBandRev{P}"] = pc(lm(p, "L2_band_review_rate"))
    M[f"POneBandFpr{P}"] = pc(lm(p, "L2_band_auto_fpr"))
    M[f"POneBandFnr{P}"] = pc(lm(p, "L2_band_auto_fnr"))
    M[f"POneBandErr{P}"] = pc(lm(p, "L2_band_auto_error"))
    M[f"POneMaxprobErr{P}"] = pc(lm(p, "L2_maxprob_risk_at_band_cov"))
    M[f"POneNoAbstErr{P}"] = pc(lm(p, "L2_l3_error"))
    M[f"POneAurcBand{P}"] = f4(lm(p, "L2_aurc_maxprob"))
    M[f"POneAurcOracle{P}"] = f4(lm(p, "L2_aurc_oracle"))
    M[f"POneAurcRandom{P}"] = f4(lm(p, "L2_aurc_random"))
    M[f"POneTypedRate{P}"] = pc(lm(p, "L2_typed_alert_rate"))
    M[f"POneTauType{P}"] = f3(lm(p, "L2_tau_type"))
    M[f"POneFprFive{P}"] = pc(lm(p, "L5_r95_fpr"))
    M[f"POneAucFive{P}"] = f4(lm(p, "L5_auc"))
    M[f"POneBandFprFive{P}"] = pc(lm(p, "L5_band_auto_fpr"))
    M[f"POneBandRevFive{P}"] = pc(lm(p, "L5_band_review_rate"))
    M[f"POneFprLzero{P}"] = pc(lm(p, "L0p_fpr"))
    M[f"POneRecLzero{P}"] = pc(lm(p, "L0p_recall"))
    M[f"POneAccLzero{P}"] = pc(lm(p, "L0p_accuracy"))
    M[f"POneFprNinetyFiveLone{P}"] = pc(lm(p, "L1_fpr95_test"))
    M[f"POneFprNinetyFiveLtwo{P}"] = pc(lm(p, "L2_fpr95_test"))

M["POneRecLoneA"] = pc(lm("A", "L1_recall"))
M["POneMacroStwoA"] = f3(lm("A", "S2_macro_f1"))
M["POneMacroStwoB"] = f3(lm("B", "S2_macro_f1"))
M["POneMacroDropStwoA"] = pp(lm("A", "L5_macro_f1") - lm("A", "S2_macro_f1"))
M["POneMacroDropStwoB"] = pp(lm("B", "L5_macro_f1") - lm("B", "S2_macro_f1"))
_tp = pd.read_csv(T / "top10_features.csv").set_index("feature")
M["POneProtoRankShap"] = f"{_tp.loc['proto','mean_rank_shap']:.1f}"
M["POneProtoRankPerm"] = f"{_tp.loc['proto','mean_rank_perm']:.1f}"
_pc = pd.read_csv(T / "per_class.csv")
for _p in "AB":
    M[f"POneWormsN{_p}"] = str(int(_pc[(_pc.rung == "L2") & (_pc.protocol == _p) & (_pc["class"] == "Worms")].support.iloc[0]))
# verdicts
H = pd.read_csv(T / "h_verdicts.csv").set_index("id")
M["POneHoneAEst"] = f"{H.loc['H1_A','estimate']:.4f}".replace("-", "$-$")
M["POneHoneALo"] = f"{H.loc['H1_A','lo']:.4f}".replace("-", "$-$")
M["POneHoneAHi"] = f"{H.loc['H1_A','hi']:.4f}".replace("-", "$-$")
M["POneHoneBEst"] = f"{H.loc['H1_B','estimate']:+.4f}"
M["POneHfourAEst"] = pp(H.loc["H4_A", "estimate"])
M["POneHfourALo"] = pp(H.loc["H4_A", "lo"])
M["POneHfourAHi"] = pp(H.loc["H4_A", "hi"])
M["POneHfourBEst"] = pp(H.loc["H4_B", "estimate"])
M["POneHfourBLo"] = pp(H.loc["H4_B", "lo"])
M["POneHfourBHi"] = pp(H.loc["H4_B", "hi"])
M["POneHfiveEst"] = pp(H.loc["H5_pooled", "estimate"])
M["POneHfiveLo"] = pp(H.loc["H5_pooled", "lo"])
M["POneHfiveHi"] = pp(H.loc["H5_pooled", "hi"])
M["POneHtwoAEst"] = f3(H.loc["H2_A", "estimate"]).replace("-", "$-$")
M["POneHtwoBEst"] = f"{H.loc['H2_B','estimate']:.4f}".replace("-", "$-$")
M["POneHthreeAEst"] = f3(H.loc["H3_A", "estimate"]).replace("-", "$-$")
M["POneHthreeBEst"] = f3(H.loc["H3_B", "estimate"]).replace("-", "$-$")
M["POneVerdictHtwoB"] = H.loc["H2_B", "verdict"]
note = H.loc["H1_A", "note"]
M["POneDFprAEst"] = pp(0.0227, 2) if False else ""  # placeholder replaced below
# dFPR at R95 for H1 (from the note text, mechanical output of the analysis script)
import re
m = re.search(r"dFPR@R95 ([+\-]\d\.\d+) \(upper ([+\-]\d\.\d+), lower ([+\-]\d\.\d+)\)", H.loc["H1_A", "note"])
M["POneDFprAEst"] = f"{100*float(m.group(1)):+.1f}"
M["POneDFprAUp"] = f"{100*float(m.group(2)):+.1f}"
m = re.search(r"dFPR@R95 ([+\-]\d\.\d+) \(upper ([+\-]\d\.\d+), lower ([+\-]\d\.\d+)\)", H.loc["H1_B", "note"])
M["POneDFprBEst"] = f"{100*float(m.group(1)):+.1f}".replace("-", "$-$")
M["POneDFprBUp"] = f"{100*float(m.group(2)):+.1f}".replace("-", "$-$")
M["POneBootALo"] = f"{H.loc['H1_A','boot_lo']:.4f}".replace("-", "$-$")
M["POneBootAHi"] = f"{H.loc['H1_A','boot_hi']:.4f}".replace("-", "$-$")
m = re.search(r"vs random-k ([+\-]\d\.\d+) \[([+\-]\d\.\d+),([+\-]\d\.\d+)\]", H.loc["H5_pooled", "note"])
M["POneRandKEst"] = pp(float(m.group(1)))
M["POneRandKLo"] = pp(float(m.group(2)))
M["POneRandKHi"] = pp(float(m.group(3)))

# random-k, stress, faithfulness
rk = pd.read_csv(T / "random_k.csv").groupby("protocol").macro_f1.mean()
M["POneRandKA"] = f3(rk["A"])
M["POneRandKB"] = f3(rk["B"])
st = pd.read_csv(T / "stress.csv")
sm = st.groupby(["protocol", "arm", "sttl"]).recall.mean()
for p in "AB":
    for a, an in (("S0", "Full"), ("S1", "Shap"), ("S2", "Notl")):
        for s in (-1, 31, 62):
            nm = {-1: "Clean", 31: "ThirtyOne", 62: "SixtyTwo"}[s]
            M[f"POneStress{an}{nm}{p}"] = pc(sm[(p, a, s)])
fa = pd.read_csv(T / "faithfulness.csv").groupby(["protocol", "arm"]).mean(numeric_only=True)
for p in "AB":
    for a, an in (("S0", "Full"), ("S1", "Shap")):
        r = fa.loc[(p, a)]
        M[f"POneDel{an}{p}"] = f3(r.deletion_auc_shap)
        M[f"POneDelRand{an}{p}"] = f3(r.deletion_auc_random)
        M[f"POneDelLeast{an}{p}"] = f3(r.deletion_auc_least)
        M[f"POneCompShap{an}{p}"] = f3(r.comprehensiveness_shap)
        M[f"POneCompRand{an}{p}"] = f3(r.comprehensiveness_random)
        M[f"POneSuffShap{an}{p}"] = f3(r.sufficiency_shap)
        M[f"POneSuffRand{an}{p}"] = f3(r.sufficiency_random)
        M[f"POneNnStab{an}{p}"] = f3(r.nn_stability_spearman_top10)
M["POneFaithAlerts"] = f"{int(pd.read_csv(T/'faithfulness.csv').n_alerts.iloc[0]):,}".replace(",", "{,}")

# conformal (development seeds, test part, report only)
cf = pd.read_csv(T / "i3_conformal_alpha.csv")
cft = cf[cf.part == "test"].groupby(["protocol", "alpha"])[["nominal", "coverage", "mean_set_size", "review_rate", "min_class_cov"]].mean()
for p in "AB":
    for al, an in ((0.01, "One"), (0.05, "Five"), (0.1, "Ten")):
        M[f"POneConfCov{an}{p}"] = f3(cft.loc[(p, al), "coverage"])
        M[f"POneConfSet{an}{p}"] = f"{cft.loc[(p, al), 'mean_set_size']:.2f}"
        M[f"POneConfMin{an}{p}"] = f3(cft.loc[(p, al), "min_class_cov"])

# per class (L2)
pcl = pd.read_csv(T / "per_class.csv")
for p in "AB":
    d = pcl[(pcl.rung == "L2") & (pcl.protocol == p)].set_index("class")
    M[f"POneWormsRec{p}"] = f3(d.loc["Worms", "recall"])
    M[f"POneAnalysisRec{p}"] = f3(d.loc["Analysis", "recall"])
    M[f"POneBackdoorRec{p}"] = f3(d.loc["Backdoor", "recall"])
    M[f"POneNormalRec{p}"] = f3(d.loc["Normal", "recall"])
    M[f"POneAnalysisPrec{p}"] = f3(d.loc["Analysis", "precision"])
    M[f"POneShellcodeRec{p}"] = f3(d.loc["Shellcode", "recall"])
    M[f"POneShellcodePrec{p}"] = f3(d.loc["Shellcode", "precision"])
    M[f"POneFuzzersPrec{p}"] = f3(d.loc["Fuzzers", "precision"])
    M[f"POneDosRec{p}"] = f3(d.loc["DoS", "recall"])
    M[f"POneGenericRec{p}"] = f3(d.loc["Generic", "recall"])
    M[f"POneExploitsRec{p}"] = f3(d.loc["Exploits", "recall"])

# models table macros (xgboost vs best other, macro-F1)
mod = pd.read_csv(T / "models_10class.csv")
for p in "AB":
    d = mod[mod.protocol == p].set_index("model")
    for k, nm in (("xgboost", "Xgb"), ("catboost", "Cat"), ("decision_tree", "Dt"), ("gaussian_nb", "Gnb"), ("mlp", "Mlp")):
        M[f"POneMod{nm}Macro{p}"] = f3(d.loc[k, "macro_f1"])
        M[f"POneMod{nm}Acc{p}"] = f3(d.loc[k, "accuracy"])
        M[f"POneMod{nm}Nll{p}"] = f3(d.loc[k, "nll"])

# v2 transfer (development seeds, exploratory)
v2 = pd.read_csv(T / "v2_transfer.csv")
g = v2.groupby(["protocol", "validation"])[["test_band_auto_fpr", "test_band_auto_fnr", "test_band_coverage"]].mean()
for p in "AB":
    for v, vn in (("random_val", "Rand"), ("cluster_val", "Clus")):
        M[f"POneVtwoFnr{vn}{p}"] = pc(g.loc[(p, v), "test_band_auto_fnr"])
for p in "AB":
    for v, vn in (("random_val", "Rand"), ("cluster_val", "Clus")):
        M[f"POneVtwoFpr{vn}{p}"] = pc(g.loc[(p, v), "test_band_auto_fpr"])
        M[f"POneVtwoCov{vn}{p}"] = pc(g.loc[(p, v), "test_band_coverage"])

# review rate per true class (L2 band), mean over seeds
_lps = pd.read_csv(T / "ladder_per_seed.csv")
REVIEW = {}
for _p in "AB":
    REVIEW[_p] = pd.DataFrame([json.loads(x) for x in _lps[_lps.protocol == _p].L2_review_by_class]).mean()
    for _c in ("Fuzzers", "Analysis", "Normal", "Shellcode"):
        M[f"POneRev{_c}{_p}"] = pc(REVIEW[_p][_c])
# FROZEN / seeds
fz = json.loads((ROOT / "results/paper1/FROZEN.json").read_text())
M["POneConfirmSeeds"] = str(len(fz["seeds"]["confirm"]))
M["POneDevSeeds"] = str(len(fz["seeds"]["dev"]))
M["POneRuns"] = str(len(pd.read_csv(T / "ladder_per_seed.csv")))

with open(OUT / "p1_numbers.tex", "w") as fh:
    fh.write("% generated by scripts/paper1_results_tex.py; do not edit\n")
    for k, v in M.items():
        fh.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")

# ---------------- tables ----------------
tabs: dict[str, str] = {}


def table(label, caption, colspec, header, rows, star=False, note=None):
    env = "table*" if star else "table"
    s = [f"\\begin{{{env}}}[t]", "\\caption{" + caption + "}", f"\\label{{{label}}}", "\\centering\\footnotesize\\setlength{\\tabcolsep}{3.5pt}",
         f"\\begin{{tabular}}{{{colspec}}}", "\\toprule", header + " \\\\", "\\midrule"]
    for r in rows:
        s.append(r if r == "\\midrule" else r + " \\\\")
    s += ["\\bottomrule", "\\end{tabular}"]
    if note:
        s.append("\\\\[2pt]{\\footnotesize " + note + "}")
    s.append(f"\\end{{{env}}}")
    tabs[label.split(":")[1]] = "\n".join(s)


# Table 3: replication
rep = pd.read_csv(ROOT / "results/replication/summary.csv")
names = {"xgboost": "XGBoost", "catboost": "CatBoost", "decision_tree": "Decision tree", "gaussian_nb": "Gaussian NB", "mlp": "MLP"}
rows = []
for p in "AB":
    for k in ("xgboost", "catboost", "decision_tree", "mlp", "gaussian_nb"):
        r = rep[(rep.protocol == p) & (rep.model == k)].iloc[0]
        rows.append(f"{p} & {names[k]} & {pc(r.accuracy)} & {pc(r.recall)} & {pc(r.fpr)} & {pc(r.fnr)} & {r.roc_auc:.3f}")
    if p == "A":
        rows.append("\\midrule")
table("tab:replication", "Replication of the base-study models with default settings and threshold 0.5 on the full training partition (mean over five seeds). Protocol A is the fixed official split, protocol B a grouped split of the pooled records.",
      "llccccc", "Prot. & Model & Accuracy & Recall & FPR & FNR & AUC", rows)

# Table 4: ten-class models
rows = []
for k in ("xgboost", "catboost", "decision_tree", "mlp", "gaussian_nb"):
    a = mod[(mod.model == k) & (mod.protocol == "A")].iloc[0]
    b = mod[(mod.model == k) & (mod.protocol == "B")].iloc[0]
    rows.append(f"{names[k]} & {a.macro_f1:.3f} & {a.mcc:.3f} & {a.ece:.3f} & {a.nll:.3f} & {b.macro_f1:.3f} & {b.mcc:.3f} & {b.ece:.3f} & {b.nll:.3f}")
table("tab:models", "Ten-class attack-type classification, mean over the ten confirmatory seeds, uncalibrated probabilities. The XGBoost row is the frozen configuration (tuned, square-root class weights); the other four models use library defaults without class weights, as in the base study.",
      "lcccccccc", "Model & \\multicolumn{4}{c}{Protocol A} & \\multicolumn{4}{c}{Protocol B} \\\\ \\cmidrule(lr){2-5}\\cmidrule(lr){6-9} & mF1 & MCC & ECE & NLL & mF1 & MCC & ECE & NLL", rows, star=True,
      note="mF1: macro-F1; MCC: multi-class Matthews coefficient; ECE: expected calibration error; NLL: negative log-likelihood.")

# Table 5: ladder
def lrow(label, p, auc, fpr, rec, mf, ece, nll):
    def g(m):
        return "--" if m is None else (f"{lm(p, m):.3f}" if m not in (fpr, rec) else pc(lm(p, m)))
    return f"{p} & {label} & {g(auc)} & {g(fpr)} & {g(rec)} & {g(mf)} & {g(ece)} & {g(nll)}"


rows = []
for p in "AB":
    rows += [
        lrow("L0$'$ binary, thr. 0.5", p, "L0p_auc", "L0p_fpr", "L0p_recall", None, None, None),
        lrow("L1 binary, R95", p, "L1_auc", "L1_fpr", "L1_recall", None, None, None),
        lrow("L2 ten-class, R95", p, "L2_auc", "L2_r95_fpr", "L2_r95_recall", "L2_macro_f1", "L2_ece_raw", "L2_nll_raw"),
        lrow("L3 + Dirichlet", p, "L2_auc", "L2_r95cal_fpr", "L2_r95cal_recall", "L2_macro_f1", "L2_ece_cal", "L2_nll_cal"),
        lrow("L5 + compact set", p, "L5_auc", "L5_r95cal_fpr", "L5_r95cal_recall", "L5_macro_f1", "L5_ece_cal", "L5_nll_cal"),
    ]
    if p == "A":
        rows.append("\\midrule")
table("tab:ladder", "Pipeline ladder on the test sets, mean over ten seeds. The binary decision of L2 to L5 is $1-P(\\mathrm{Normal})$; FPR and recall are at the operating threshold fixed on validation data (L0$'$: 0.5). The review band (L4) is reported in Table~\\ref{tab:band}.",
      "llcccccc", "Prot. & Rung & AUC & FPR & Recall & mF1 & ECE & NLL", rows, star=True)

# Table: band
rows = []
for p in "AB":
    for rg, lab in (("L2", "L2 + band, 42 features"), ("L5", "L5, compact set")):
        rows.append(f"{p} & {lab} & {pc(lm(p, rg+'_band_review_rate'))} & {pc(lm(p, rg+'_band_auto_fpr'))} & {pc(lm(p, rg+'_band_auto_fnr'))} & {pc(lm(p, rg+'_band_auto_error'))} & {pc(lm(p, rg+'_maxprob_risk_at_band_cov'))} & {pc(lm(p, rg+'_l3_error'))}")
    if p == "A":
        rows.append("\\midrule")
table("tab:band", "Margin review band on the test sets, mean over ten seeds. Auto error is the error rate on the alerts the band decides on its own; the max-probability column is the error of the standard selective rule at the same coverage; the last column is the error without abstention.",
      "llcccccc", "Prot. & Pipeline & Review & Auto FPR & Auto FNR & Auto err. & Max-prob. & No abst.", rows, star=True)

# Table: verdicts
vd = pd.read_csv(T / "h_verdicts.csv")
lab = {"H1_A": "H1 detection non-inferior (A)", "H1_B": "H1 detection non-inferior (B)", "H2_A": "H2 ECE lower (A)", "H2_B": "H2 ECE lower (B)",
       "H3_A": "H3 NLL lower (A)", "H3_B": "H3 NLL lower (B)", "H4_A": "H4 band beats max-prob. (A)", "H4_B": "H4 band beats max-prob. (B)",
       "H5_pooled": "H5 compact set non-inferior"}
rows = []
for r in vd.itertuples():
    if r.id not in lab:
        continue
    est = f"{r.estimate:+.4f}".replace("-", "$-$")
    ints = f"[{r.lo:+.4f}, {r.hi:+.4f}]".replace("-", "$-$")
    ph = "$<$0.001" if r.p_holm < 0.001 else f"{r.p_holm:.3f}"
    rows.append(f"{lab[r.id]} & {est} & {ints} & {ph} & \\textbf{{{r.verdict}}}")
table("tab:verdicts", "Mechanical verdicts of the pre-stated hypotheses on the confirmatory seeds (paired difference, 95\\% $t$-interval, Holm-adjusted $p$). H1: difference in AUC; H2, H3: calibrated minus raw; H4: band auto error minus max-probability risk; H5: macro-F1 of L5 minus L2.",
      "lccrl", "Hypothesis & Estimate & 95\\% interval & $p_\\mathrm{Holm}$ & Verdict", rows, star=True)

# Table: top-10
tp = pd.read_csv(T / "top10_features.csv")
rows = [f"{r.rank} & \\texttt{{{r.feature.replace('_', chr(92)+'_')}}} & {r.mean_abs_shap:.3f} $\\pm$ {r.shap_sd:.3f} & {r.mean_rank_shap:.1f} & {int(r.in_top10)}/{int(r.n_rankings)} & {r.perm_importance:.3f} & {r.mean_rank_perm:.1f}" for r in tp.itertuples()]
table("tab:top10", "The ten features of the compact set ranked by mean absolute Shapley value (class-normalised, mean $\\pm$ s.d. over the 20 confirmatory fits), with the mean rank, the number of fits in which the feature is in the top ten, and the permutation importance (macro-F1 drop) with its mean rank.",
      "rlcccrc", "\\# & Feature & Mean $|$SHAP$|$ & Rank & In top 10 & Perm. & Rank", rows, star=True)

# Table: per class
rows = []
for c in ["Normal", "Generic", "Exploits", "Reconnaissance", "Fuzzers", "DoS", "Shellcode", "Backdoor", "Analysis", "Worms"]:
    cells = []
    for p in "AB":
        a = pcl[(pcl.rung == "L2") & (pcl.protocol == p) & (pcl["class"] == c)].iloc[0]
        b = pcl[(pcl.rung == "L5") & (pcl.protocol == p) & (pcl["class"] == c)].iloc[0]
        cells += [f"{int(a.support):,}".replace(",", "{,}"), f"{a.precision:.2f}", f"{a.recall:.2f}", f"{b.recall:.2f}"]
    rows.append(f"{c} & " + " & ".join(cells))
table("tab:perclass", "Per-class results of the frozen ten-class model (mean over ten seeds): test support, precision and recall with 42 features (L2), and recall with the compact set (L5 R).",
      "lcccccccc", "Class & \\multicolumn{4}{c}{Protocol A} & \\multicolumn{4}{c}{Protocol B} \\\\ \\cmidrule(lr){2-5}\\cmidrule(lr){6-9} & $n$ & P & R & L5 R & $n$ & P & R & L5 R", rows, star=True)

# Table: review rate per class
rows = [f"{c} & {pc(REVIEW['A'][c])} & {pc(REVIEW['B'][c])}" for c in ["Normal", "Generic", "Exploits", "Reconnaissance", "Fuzzers", "DoS", "Shellcode", "Backdoor", "Analysis", "Worms"]]
table("tab:reviewrate","Share of the test records of each true class that the margin band sends to review (frozen configuration, 42 features, mean over ten seeds).",
      "lcc", "True class & Protocol A & Protocol B", rows)

# Table: conformal
rows = []
for al, an in ((0.01, "One"), (0.05, "Five"), (0.1, "Ten")):
    rows.append(f"{100*(1-al):.0f}\\% & {cft.loc[('A', al), 'coverage']:.3f} & {cft.loc[('A', al), 'mean_set_size']:.2f} & {cft.loc[('A', al), 'min_class_cov']:.3f} & {cft.loc[('B', al), 'coverage']:.3f} & {cft.loc[('B', al), 'mean_set_size']:.2f} & {cft.loc[('B', al), 'min_class_cov']:.3f}")
table("tab:conformal", "Class-conditional conformal prediction sets on the test sets (development seeds 100 to 102, reported only, not used for any choice): empirical coverage, mean set size and lowest per-class coverage against the nominal level.",
      "lcccccc", "Nominal & \\multicolumn{3}{c}{Protocol A} & \\multicolumn{3}{c}{Protocol B} \\\\ \\cmidrule(lr){2-4}\\cmidrule(lr){5-7} & Cov. & Size & Min. cls. & Cov. & Size & Min. cls.", rows)

# Table: stress
rows = []
for p in "AB":
    for s, sn in ((-1, "unchanged"), (62, "62"), (31, "31")):
        rows.append(f"{p} & {sn} & {pc(sm[(p,'S0',s)])} & {pc(sm[(p,'S1',s)])} & {pc(sm[(p,'S2',s)])}")
    if p == "A":
        rows.append("\\midrule")
table("tab:stress", "Attack recall at the validation-fixed threshold when the time-to-live value of every attack record is replaced by the given benign-like value (mean over ten seeds). S0: all 42 features, S1: compact set with the time-to-live feature, S2: compact set without the time-to-live family.",
      "llccc", "Prot. & sttl set to & S0 & S1 & S2", rows)

# Table: faithfulness
rows = []
for p in "AB":
    for a, an in (("S0", "S0 (42)"), ("S1", "S1 (10)")):
        r = fa.loc[(p, a)]
        rows.append(f"{p} & {an} & {r.deletion_auc_shap:.3f} & {r.deletion_auc_random:.3f} & {r.deletion_auc_least:.3f} & {r.comprehensiveness_shap:.3f} & {r.sufficiency_shap:.3f} & {r.nn_stability_spearman_top10:.3f}")
table("tab:faith", "Faithfulness of the per-alert Shapley explanations on 3{,}000 test alerts per seed (mean over ten seeds): area under the deletion curve when features are removed in the order of Shapley importance, at random and from the least important; comprehensiveness and sufficiency of the top set; Spearman agreement of the top-ten importance between an alert and its nearest neighbour. Lower deletion area and sufficiency and higher comprehensiveness are better.",
      "llcccccc", "Prot. & Arm & Del. SHAP & Del. rand. & Del. least & Comp. & Suff. & NN stab.", rows, star=True)

for k, v in tabs.items():
    (OUT / f"p1_tables_{k}.tex").write_text("% generated by scripts/paper1_results_tex.py; do not edit\n" + v + "\n")
print(len(M), "macros;", len(tabs), "tables")
