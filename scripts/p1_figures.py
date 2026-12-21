"""Paper 1 figures (PDF + PNG, IEEE-friendly) -> results/paper1/figures/.
usage: p1_figures.py --stage confirm|dev [--seeds ...]   (learning curve always uses the lc stage, dev seeds)"""
import argparse, json, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ids import calib, export, metrics, selective as S

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7, "axes.linewidth": 0.6,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "lines.linewidth": 1.1, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 300, "figure.dpi": 120})
COL = {"A": "#c0392b", "B": "#1f77b4", "raw": "#7f7f7f", "cal": "#2c7fb8"}
FIG = R / "figures"; T = R / "tables"

def save(fig, name):
    FIG.mkdir(exist_ok=True)
    for ext in ("pdf", "png"): fig.savefig(FIG / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig); print("figure", name)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="confirm"); ap.add_argument("--seeds", nargs="+", type=int, default=list(range(10)))
    a = ap.parse_args(); st = a.stage; pre = "" if st == "confirm" else "dev_"
    fz = json.loads((R / "FROZEN.json").read_text()); V = fz["backbone"]["variant"]; F = fz["feature_set"]["name"]
    cfg = {"calibrator": fz["calibrator"]["name"], "band": fz["band"]["margin"], "r95_recall": fz["threshold_rule"]["recall"], "tau_type_acc": fz["tau_type"]["target_accuracy"]}
    final = f"{V}-fs={F}"
    # ---------------- collect pooled test predictions of the final pipeline
    pooled = {}
    for p in "AB":
        acc = {"conf_raw": [], "ok_raw": [], "conf_cal": [], "ok_cal": [], "cov": [], "risk_maxprob": [], "risk_oracle": [], "band_cov": [], "band_err": [], "conf_mat": 0, "err_all": []}
        grid = np.linspace(0.05, 1, 96)
        for s in a.seeds:
            try: z = load(st, f"{p}_s{s}_xgboost_{final}")
            except FileNotFoundError: continue
            y = z["y_test"].astype(int); yb = z["yb_test"].astype(int); P = z["P_test"].astype(float)
            e = export.export_arrays(z["P_cal"], z["y_cal"], z["P_val"], z["y_val"], z["yb_val"], z["P_test"], cfg)
            C = e["type_proba"].astype(float)
            acc["conf_raw"].append(P.max(1)); acc["ok_raw"].append(P.argmax(1) == y); acc["conf_cal"].append(C.max(1)); acc["ok_cal"].append(C.argmax(1) == y)
            pc = e["p_attack_cal"].astype(float); err = ((pc >= float(e["thr_r95"])).astype(int) != yb).astype(float); conf = np.maximum(pc, 1 - pc)
            cov, risk = S.risk_coverage(conf, err); acc["risk_maxprob"].append(np.interp(grid, cov, risk))
            ce, ro = S.risk_coverage(-err, err); acc["risk_oracle"].append(np.interp(grid, ce, ro)); acc["err_all"].append(err.mean())
            m = S.decision_metrics(yb, e["band_decision"]); acc["band_cov"].append(m["coverage"]); acc["band_err"].append(m["auto_error"])
            acc["conf_mat"] = acc["conf_mat"] + metrics.confusion_normalised(y, P.argmax(1), 10)
        pooled[p] = (acc, grid)
    have = {p: len(v[0]["conf_raw"]) for p, v in pooled.items()}
    if not any(have.values()): print("no stored runs for", st, final); return
    # ---------------- 1 reliability before/after
    fig, ax = plt.subplots(1, 2, figsize=(7, 2.9), sharey=True)
    for k, p in enumerate("AB"):
        acc, _ = pooled[p]
        if not have[p]: continue
        for tag, lab in (("raw", "before"), ("cal", "after (Dirichlet)")):
            pts = calib.reliability_points(np.concatenate(acc[f"conf_{tag}"]), np.concatenate(acc[f"ok_{tag}"]).astype(float))
            ax[k].plot([q["confidence"] for q in pts], [q["accuracy"] for q in pts], "o-", ms=2.5, color=COL[tag], label=lab)
        ax[k].plot([0, 1], [0, 1], ":", color="k", lw=0.7); ax[k].set_title(f"Protocol {p} (test, top-label)"); ax[k].set_xlabel("confidence")
    ax[0].set_ylabel("accuracy"); ax[0].legend(frameon=False); save(fig, "fig_reliability")
    # ---------------- 2 risk-coverage
    fig, ax = plt.subplots(1, 2, figsize=(7, 2.9))
    for k, p in enumerate("AB"):
        acc, grid = pooled[p]
        if not have[p]: continue
        ax[k].plot(grid, np.mean(acc["risk_maxprob"], 0) * 100, color=COL[p], label="max-probability")
        ax[k].plot(grid, np.mean(acc["risk_oracle"], 0) * 100, "--", color="k", lw=0.8, label="oracle")
        ax[k].axhline(np.mean(acc["err_all"]) * 100, color=COL["raw"], lw=0.8, ls=":", label="random abstention")
        ax[k].plot(np.mean(acc["band_cov"]), np.mean(acc["band_err"]) * 100, "*", ms=8, color="gold", mec="k", label="margin band")
        ax[k].set_title(f"Protocol {p}"); ax[k].set_xlabel("coverage"); ax[k].set_ylabel("auto-decided error (%)")
    ax[0].legend(frameon=False); save(fig, "fig_risk_coverage")
    # ---------------- 3 per-class recall and confusion
    pc = T / f"{pre}per_class.csv"
    if pc.exists():
        d = pd.read_csv(pc); fig, ax = plt.subplots(1, 2, figsize=(7, 2.9), sharey=True)
        for k, p in enumerate("AB"):
            g = d[d.protocol == p]; w = 0.38; xs = np.arange(10)
            for j, rung in enumerate(("L2", "L5")):
                h = g[g.rung == rung].set_index("class").reindex(CL)
                ax[k].bar(xs + (j - 0.5) * w, h.recall, w, yerr=h.recall_sd, error_kw={"lw": 0.5}, label={"L2": "42 features", "L5": "compact"}[rung], color=["#9ecae1", "#08519c"][j])
            ax[k].set_xticks(xs); ax[k].set_xticklabels([c[:5] for c in CL], rotation=45); ax[k].set_title(f"Protocol {p}"); ax[k].set_ylim(0, 1.02)
        ax[0].set_ylabel("recall"); ax[0].legend(frameon=False); save(fig, "fig_per_class_recall")
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.3))
    for k, p in enumerate("AB"):
        acc, _ = pooled[p]
        if not have[p]: continue
        M = acc["conf_mat"] / have[p]; im = ax[k].imshow(M, cmap="Blues", vmin=0, vmax=1)
        ax[k].set_xticks(range(10)); ax[k].set_yticks(range(10)); ax[k].set_xticklabels([c[:4] for c in CL], rotation=90); ax[k].set_yticklabels([c[:5] for c in CL])
        ax[k].set_title(f"Protocol {p} (row-normalised)"); ax[k].set_xlabel("predicted"); ax[k].set_ylabel("true")
    fig.colorbar(im, ax=ax, fraction=0.02); save(fig, "fig_confusion")
    # ---------------- 4 deletion curves
    dc = T / f"{pre}deletion_curves.csv"
    if dc.exists():
        d = pd.read_csv(dc).groupby(["arm", "order", "m"]).p_class.mean().reset_index(); fig, ax = plt.subplots(1, 2, figsize=(7, 2.8), sharey=True)
        for k, arm in enumerate(("S0", "S1")):
            for o, c in (("shap", "#c0392b"), ("random", "#7f7f7f"), ("least", "#1f77b4")):
                g = d[(d.arm == arm) & (d.order == o)]
                ax[k].plot(g.m, g.p_class, "o-", ms=2.5, color=c, label={"shap": "most important first", "random": "random", "least": "least important first"}[o])
            ax[k].set_title({"S0": "all 42 features", "S1": "compact set"}[arm]); ax[k].set_xlabel("columns replaced by background")
        ax[0].set_ylabel("mean P(predicted class)"); ax[0].legend(frameon=False); save(fig, "fig_deletion")
    # ---------------- 5 learning curve (dev seeds, VAL)
    lc = T / "lc_val.csv"
    if lc.exists():
        d = pd.read_csv(lc); fig, ax = plt.subplots(1, 2, figsize=(7, 2.8))
        for p in "AB":
            g = d[d.protocol == p].groupby("frac"); m = g.macro_f1.mean(); sd = g.macro_f1.std()
            ax[0].errorbar(m.index * 100, m, yerr=sd, color=COL[p], marker="o", ms=3, capsize=2, label=f"Protocol {p}")
            for c, ls in (("rec_Worms", "-"), ("rec_Analysis", "--"), ("rec_Backdoor", ":")):
                ax[1].plot(g[c].mean().index * 100, g[c].mean(), ls, color=COL[p], lw=0.9, label=f"{p} {c[4:]}")
        ax[0].set_xlabel("% of FIT"); ax[0].set_ylabel("VAL macro-F1"); ax[0].legend(frameon=False)
        ax[1].set_xlabel("% of FIT"); ax[1].set_ylabel("VAL recall"); ax[1].legend(frameon=False, ncol=2, fontsize=6); save(fig, "fig_learning_curve")
    # ---------------- 6 FPR under shift
    ls_ = T / f"{pre}ladder_summary.csv"
    if ls_.exists():
        d = pd.read_csv(ls_); names = [("L0p_fpr", "L0' (thr 0.5)"), ("L1_fpr", "L1 (R95)"), ("L2_r95cal_fpr", "L3 (R95, calibrated)"), ("L5_r95cal_fpr", "L5 compact"), ("L5_band_auto_fpr", "L5 + band (auto)")]
        fig, ax = plt.subplots(figsize=(3.6, 2.8)); w = 0.38
        for j, p in enumerate("AB"):
            g = d[d.protocol == p].set_index("metric"); idx = [n for n, _ in names if n in g.index]
            ax.bar(np.arange(len(idx)) + (j - 0.5) * w, [g.loc[n, "mean"] * 100 for n in idx], w, yerr=[[(g.loc[n, "mean"] - g.loc[n, "lo"]) * 100 for n in idx], [(g.loc[n, "hi"] - g.loc[n, "mean"]) * 100 for n in idx]], error_kw={"lw": 0.5}, color=COL[p], label=f"Protocol {p}")
            lab = [dict(names)[n] for n in idx]
        ax.set_xticks(range(len(lab))); ax.set_xticklabels(lab, rotation=30, ha="right"); ax.set_ylabel("false-alarm rate on test (%)"); ax.legend(frameon=False); save(fig, "fig_fpr_shift")
main()
