"""Paper 2 tables, statistics and figures from the confirmatory results (design sections 5.6, 8 with Deviations D1-D10).

  python scripts/p2_tables.py [--non-confirmatory]
Reads results/paper2/confirm/{A,B}_seed*.csv (+ _rec, _i9). Writes results/paper2/tables/*.csv, h_verdicts.csv and h_verdicts.md
(EVERY hypothesis, supported or not, in the same format), results/paper2/figures/*.pdf and *.png.
Unit of analysis: the mean over scenario seeds of one model seed; intervals are Student t over the model seeds, Holm-adjusted
(primary family m = 15, ablation family m = 5); one-sided t test against the practical margin gives the p value; protocol B is a replication
with its own correction family. Nothing is typed by hand."""
import argparse, glob, json, os, sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from ids.p2 import stats_p2 as S  # noqa: E402
from ids.stats import mean_ci as _mean_ci  # noqa: E402

P2 = ROOT / "results/paper2"
KEYS = ["bhbr", "bfl", "benign_hosts_ratelimited_share", "benign_host_minutes_blocked", "leakage", "containment_rate", "mean_tta2_ms_censored",
        "mean_tta3_ms_censored", "incidents", "flagged", "workload_ratio", "victims_blocked", "victims", "victims_ratelimited", "victims_bfl",
        "protected_violations", "breaker_trips", "max_concurrent_blocks", "cost_l1", "cost_l10", "cost_l100", "rl_pp", "attack_incidents",
        "attack_incidents_no_suggestion", "suggestions", "suggestions_cap_withheld"]
BLOCK_STEPS = {"extend_block", "block_source", "block_subnet", "isolate_host"}


def load(outd: Path, proto: str):
    fs = sorted(glob.glob(str(outd / f"{proto}_seed*.csv")))
    f_main = [f for f in fs if not f.endswith(("_rec.csv", "_i9.csv"))]
    rd = lambda fl: pd.concat([pd.read_csv(f) for f in fl], ignore_index=True) if fl else pd.DataFrame()   # noqa: E731
    return rd(f_main), rd([f.replace(".csv", "_rec.csv") for f in f_main if os.path.exists(f.replace(".csv", "_rec.csv"))]), \
        rd([f.replace(".csv", "_i9.csv") for f in f_main if os.path.exists(f.replace(".csv", "_i9.csv"))])


def ms_mean(df, policy, cell, metric):
    g = df[(df.policy == policy) & (df.cell == cell)]
    return g.groupby("model_seed")[metric].mean().dropna() if len(g) else pd.Series(dtype=float)


def ms_diff(df, a, b, cell, metric):
    A = df[(df.policy == a) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
    B = df[(df.policy == b) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
    d = (A - B).dropna()
    return d.groupby(level=0).mean() if len(d) else pd.Series(dtype=float)


def summary_table(df):
    rows = []
    for (cell, pol), g in df.groupby(["cell", "policy"]):
        r = {"cell": cell, "policy": pol, "n_streams": len(g), "n_model_seeds": g.model_seed.nunique()}
        for k in KEYS:
            if k in g and g[k].notna().any():
                v = g.groupby("model_seed")[k].mean().dropna()
                m, lo, hi = (float(v.mean()), *_mean_ci(v)[1:]) if len(v) > 1 else (float(v.mean()), np.nan, np.nan)
                r[k], r[k + "_lo"], r[k + "_hi"] = m, lo, hi
        rows.append(r)
    return pd.DataFrame(rows)


class Test:
    def __init__(self, tid, fam, text, values, thr, claim, unit="", note=""):
        self.tid, self.fam, self.text, self.v, self.thr, self.claim, self.unit, self.note = tid, fam, text, np.asarray(values, dtype=float), thr, claim, unit, note
        self.p = float("nan"); self.est = float("nan"); self.lo = self.hi = float("nan")
        if len(self.v) >= 2:
            alt = "less" if claim == "less" else "greater"
            self.p = float(stats.ttest_1samp(self.v, thr, alternative=alt).pvalue)
            if not np.isfinite(self.p):
                self.p = 0.0 if ((self.v.mean() < thr) if claim == "less" else (self.v.mean() > thr)) else 1.0
        if len(self.v):
            self.est = float(self.v.mean())


def binom_test(tid, fam, text, k, n, p0, claim, note=""):
    t = Test(tid, fam, text, [], p0, claim, note=note)
    if n > 0:
        t.p = float(stats.binomtest(int(k), int(n), p0, alternative="greater").pvalue)
        t.est = k / n
        t.lo, t.hi = S.wilson(int(k), int(n))[1:]
        t.v = np.array([np.nan])
    return t


def finish(tests, m):
    ok = [t for t in tests if np.isfinite(t.p)]
    adj = S.holm([t.p for t in ok]) if ok else []
    for t, a in zip(ok, adj):
        t.p_holm = float(a) if len(ok) == m else float(min(1.0, a * m / len(ok)))      # missing tests keep the full family size m
    rows = []
    for t in tests:
        if len(t.v) >= 2 and np.isfinite(t.v).all():
            t.lo, t.hi = S.adjusted_interval(t.v, m)
        sup = np.isfinite(t.p) and t.p_holm < 0.05
        rows.append({"id": t.tid, "family": t.fam, "statement": t.text, "estimate": t.est, "adj_lo": t.lo, "adj_hi": t.hi, "margin": t.thr, "claim": t.claim,
                     "unit": t.unit, "p_raw": t.p, "p_holm": getattr(t, "p_holm", np.nan),
                     "verdict": ("SUPPORTED" if sup else "NOT SUPPORTED") if np.isfinite(t.p) else "INSUFFICIENT DATA", "note": t.note})
    return rows


def hypotheses(df, rec):
    prim, abl = [], []
    gate = {}
    for cell in ("BG", "NZ"):
        gate[cell] = (ms_mean(df, "B4", cell, "bhbr").mean(), ms_mean(df, "B4", cell, "bfl").mean())
        for k in ("B1", "B2", "B3"):
            prim.append(Test(f"H1:{k}:{cell}", "primary", f"BHBr(B4) - BHBr({k}) on {cell} < -2.5 points", ms_diff(df, "B4", k, cell, "bhbr"), -0.025, "less", "fraction of hosts"))
    h1_gate = all(np.isfinite(v[0]) and v[0] <= 0.025 and v[1] <= 0.05 for v in gate.values())
    for t in prim:
        t.note = f"safety gate (BHBr(B4) <= 2.5% and BFL(B4) <= 5% on BG and NZ): {'met' if h1_gate else 'NOT MET'}; BG {gate['BG'][0]:.3f}/{gate['BG'][1]:.3f}, NZ {gate['NZ'][0]:.3f}/{gate['NZ'][1]:.3f}"
    g = df[(df.policy == "B4") & (df.cell == "B30")]
    n_ep = int(g.n_episodes.sum()) if "n_episodes" in g else int(len(g))
    k_ep = int(round((g.containment_rate * (g.n_episodes if "n_episodes" in g else 1)).sum())) if len(g) else 0
    prim.append(binom_test("H2:containment:B30", "primary", "containment rate (TTC_eff) of B4 on B30 >= 95% (exact one-sided)", k_ep, n_ep, 0.95, "greater",
                           note=f"{k_ep}/{n_ep} episodes contained"))
    prim.append(Test("H2:leakage:B30", "primary", "leakage(B4) - leakage(B2) on B30 < +10 points (non-inferiority)", ms_diff(df, "B4", "B2", "B30", "leakage"), 0.10, "less", "fraction"))
    for k in ("B1", "B2", "B3"):
        a, b = ms_mean(df, "B4", "MIX", "cost_l10"), ms_mean(df, k, "MIX", "cost_l10")
        rel = (1 - a / b).dropna() if len(a) and len(b) else pd.Series(dtype=float)
        prim.append(Test(f"H3:{k}:MIX", "primary", f"relative reduction of scalar cost (lambda 10) of B4 vs {k} on MIX > 10%", rel, 0.10, "greater", "relative"))
    if "rl_pp" in df:
        prim.append(Test("H5:E3", "primary", "RL(B4) - RL(A6) on E3 < -5 points (repeat memory and probation)", ms_diff(df, "B4", "A6", "E3", "rl_pp"), -5.0, "less", "points"))
    else:
        prim.append(Test("H5:E3", "primary", "RL(B4) - RL(A6) on E3 < -5 points", [], -5.0, "less"))
    if len(rec):
        o = rec[rec.ranker == "R-ours"].groupby("model_seed").ndcg3.mean()
        for r in ("R-static", "R-type"):
            x = rec[rec.ranker == r].groupby("model_seed").ndcg3.mean()
            prim.append(Test(f"H6:{r}", "primary", f"nDCG@3(ours) - nDCG@3({r}) > +0.05", (o - x).dropna(), 0.05, "greater", "nDCG"))
        ht = rec[rec.ranker == "R-ours"].harmful_top1.mean()
        for t in prim[-2:]:
            t.note = f"harmful top-1 of R-ours = {ht:.3f} (rule: <= 0.02: {'met' if ht <= 0.02 else 'NOT MET'}; the verdict below is the nDCG margin test only, the rule needs both)"
    else:
        prim += [Test("H6:R-static", "primary", "nDCG@3(ours) - nDCG@3(R-static) > +0.05", [], 0.05, "greater"), Test("H6:R-type", "primary", "nDCG@3(ours) - nDCG@3(R-type) > +0.05", [], 0.05, "greater")]
    w = df[(df.policy == "B4") & (df.cell == "MIX")].workload_ratio.dropna()
    prim.append(binom_test("H7:MIX", "primary", "median I/F of B4 on MIX <= 0.25 (sign test)", int((w <= 0.25).sum()), len(w), 0.5, "greater", note=f"median {w.median():.3f}" if len(w) else ""))
    # ablation family
    abl.append(Test("A1:BG", "ablation", "BHBr(A1 no ratio rules) - BHBr(B4) on BG > +2.5 points", ms_diff(df, "A1", "B4", "BG", "bhbr"), 0.025, "greater", "fraction"))
    costs = {p: ms_mean(df, p, "BG", "cost_l10") for p in ("B4", "A2w", "A2s")}
    if all(len(v) for v in costs.values()):
        c = pd.concat(costs, axis=1).dropna()
        rel = ((c.max(axis=1) - c.min(axis=1)) / c.max(axis=1))
    else:
        rel = pd.Series(dtype=float)
    abl.append(Test("A2:BG", "ablation", "best vs worst band variant differ by >= 5% on scalar cost (lambda 10) on BG", rel, 0.05, "greater", "relative"))
    abl.append(Test("A3:SP_V5_R10", "ablation", "victims blocked rise when the validation gate is removed (A3 - B4 > 0) on SP_V5_R10", ms_diff(df, "A3", "B4", "SP_V5_R10", "victims_blocked"), 0.0, "greater", "hosts"))
    if len(rec):
        st = rec[rec.ranker == "R-static"].groupby("model_seed").analyst_minutes.mean()
        ou = rec[rec.ranker == "R-ours"].groupby("model_seed").analyst_minutes.mean()
        abl.append(Test("A5", "ablation", "modelled-analyst minutes per incident rise by >= 1 without the recommender (R-static - R-ours)", (st - ou).dropna(), 1.0, "greater", "minutes"))
    else:
        abl.append(Test("A5", "ablation", "modelled-analyst minutes per incident rise by >= 1 without the recommender", [], 1.0, "greater"))
    abl.append(Test("A6:E3", "ablation", "RL(A6) - RL(B4) on E3 > +5 points", ms_diff(df, "A6", "B4", "E3", "rl_pp") if "rl_pp" in df else [], 5.0, "greater", "points"))
    return finish(prim, 15), finish(abl, 5), h1_gate


def sp_table(df, i9):
    cells = [c for c in df.cell.unique() if str(c).startswith(("SP_", "SPV_"))]
    t = df[df.cell.isin(cells)].groupby(["cell", "policy"])[["victims", "victims_blocked", "victims_ratelimited", "victims_bfl", "bhbr", "protected_violations"]].mean().reset_index()
    t["blocked_share"] = t.victims_blocked / t.victims
    if len(i9):
        s = i9.groupby("cell").i9_pass.agg(["sum", "count"]).reset_index()
        s["i9_clopper_lower95"] = [S.clopper_lower(int(a), int(b)) for a, b in zip(s["sum"], s["count"])]
        t = t.merge(s.rename(columns={"sum": "i9_pass", "count": "i9_streams"}), on="cell", how="left")
    return t


def strata(rec):
    if not len(rec):
        return pd.DataFrame()
    r = rec.copy()
    r["block_on_benign"] = (r.top1.isin(BLOCK_STEPS) & (r.label == 0)).astype(float)
    r["dismiss_on_attack"] = ((r.top1 == "dismiss") & (r.label == 1)).astype(float)
    r["stratum"] = np.where(r.label == 1, "attack", "benign")
    g = r.groupby(["ranker", "stratum"])[["ndcg3", "p1", "harmful_top1", "harmful_top3", "regret", "analyst_minutes", "block_on_benign", "dismiss_on_attack"]].mean().reset_index()
    g["n"] = r.groupby(["ranker", "stratum"]).size().values
    k = r.groupby(["ranker", "kind"])[["ndcg3", "harmful_top1", "regret"]].mean().reset_index()
    k["n"] = r.groupby(["ranker", "kind"]).size().values
    return g, k


def figures(df, rec, outd, label, dev_frontier):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pal = {"B1": "#d95f02", "B2": "#7570b3", "B3": "#1b9e77", "B4": "#0b3d91", "B0": "#888888", "B1b": "#e6ab02"}
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    outd.mkdir(parents=True, exist_ok=True)

    def save(fig, name):
        for ext in ("pdf", "png"):
            fig.savefig(outd / f"{name}.{ext}", dpi=200, bbox_inches="tight")
        plt.close(fig)
    for ycol, name in (("bhbr", "frontier_bhbr_leakage"), ("bfl", "frontier_bfl_leakage")):
        fig, ax = plt.subplots(figsize=(4.6, 3.4))
        if dev_frontier is not None:
            for pol, g in dev_frontier.groupby("policy"):
                c = {"B2": pal["B2"], "B3": pal["B3"], "B4": pal["B4"], "B4-structure": "#66a61e"}.get(pol, "#999999")
                ax.scatter(g.leakage, g[ycol], s=10, alpha=0.5, color=c, label=f"{pol} (development grid)")
        for pol in ("B1", "B1b", "B2", "B3", "B4"):
            xs = [ms_mean(df, pol, c, "leakage").mean() for c in ("B30", "MIX")]
            ys = [ms_mean(df, pol, c, ycol).mean() for c in ("BG", "NZ")]
            if np.isfinite(np.nanmean(xs)) and np.isfinite(np.nanmean(ys)):
                ax.scatter([np.nanmean(xs)], [np.nanmean(ys)], s=60, marker="D", color=pal[pol], edgecolor="k", label=f"{pol} confirmatory", zorder=5)
        ax.set_xlabel("attack leakage (B30, MIX)"); ax.set_ylabel(("benign hosts blocked" if ycol == "bhbr" else "benign flow loss") + " (BG, NZ)")
        ax.set_title(label, fontsize=8); ax.legend(fontsize=6, frameon=False)
        save(fig, name)
    sp = sp_table(df, pd.DataFrame())
    if len(sp):
        fig, ax = plt.subplots(figsize=(6, 3.2))
        pv = sp.pivot(index="cell", columns="policy", values="blocked_share").fillna(0)
        pv[[c for c in ("B1", "B2", "B3", "B4", "A3", "A3-v1") if c in pv]].plot.bar(ax=ax, width=0.8)
        ax.set_ylabel("spoof victims blocked (share)"); ax.set_title(label, fontsize=8); ax.legend(fontsize=6, frameon=False, ncol=3)
        save(fig, "spoof_victims")
    if len(rec):
        o = rec[rec.ranker == "R-ours"]
        o = o.assign(bin=pd.qcut(o.q.rank(method="first"), 10, labels=False))
        g = o.groupby("bin").agg(conf=("q", "mean"), rate=("label", "mean"))
        fig, ax = plt.subplots(figsize=(3.6, 3.4))
        ax.plot([0, 1], [0, 1], color="#999", lw=1); ax.plot(g.conf, g.rate, "o-", color=pal["B4"])
        ax.set_xlabel("incident confidence q"); ax.set_ylabel("share of true attack incidents"); ax.set_title(label, fontsize=8)
        save(fig, "reliability")
    w = df[df.policy.isin(["B0", "B4"]) & df.cell.isin(["MIX", "B30", "SS45", "BG"])].groupby(["cell", "policy"])[["incidents", "flagged"]].mean().reset_index()
    if len(w):
        fig, ax = plt.subplots(figsize=(4.6, 3))
        pv = w.pivot(index="cell", columns="policy", values="incidents")
        pv.plot.bar(ax=ax, color=[pal["B0"], pal["B4"]][: len(pv.columns)], width=0.7)
        ax.set_ylabel("analyst items per stream"); ax.set_title(label, fontsize=8); ax.legend(frameon=False, fontsize=7)
        save(fig, "workload")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--non-confirmatory", action="store_true")
    a = ap.parse_args()
    nc = a.non_confirmatory
    src = P2 / ("confirm_dryrun" if nc else "confirm")
    tdir = P2 / ("tables_dryrun" if nc else "tables")
    fdir = P2 / ("figures_dryrun" if nc else "figures")
    tdir.mkdir(parents=True, exist_ok=True)
    banner = "NON-CONFIRMATORY DRY RUN on development predictions" if nc else "confirmatory (protocol A primary)"
    out = {}
    for proto in ("A", "B"):
        df, rec, i9 = load(src, proto)
        if not len(df):
            continue
        summary_table(df).to_csv(tdir / f"summary_{proto}.csv", index=False)
        prim, abl, gate = hypotheses(df, rec)
        v = pd.DataFrame(prim + abl)
        v.insert(0, "protocol", proto)
        out[proto] = v
        sp_table(df, i9).to_csv(tdir / f"sp_table_{proto}.csv", index=False)
        s = strata(rec)
        if isinstance(s, tuple):
            s[0].to_csv(tdir / f"strata_recommender_{proto}.csv", index=False)
            s[1].to_csv(tdir / f"strata_recommender_by_kind_{proto}.csv", index=False)
        if len(rec):
            rec.groupby("ranker")[["ndcg3", "p1", "harmful_top1", "harmful_top3", "regret", "analyst_steps", "analyst_minutes"]].mean().to_csv(tdir / f"recommender_{proto}.csv")
        df[df.policy == "B4"].groupby("cell")[["protected_violations", "max_concurrent_blocks", "breaker_trips"]].agg(["sum", "max"]).to_csv(tdir / f"invariants_{proto}.csv")
        if proto == "A":
            dev = P2 / ("dev_dryrun" if nc else "dev") / "i1_frontier.csv"
            figures(df, rec, fdir, banner, pd.read_csv(dev) if dev.exists() else None)
    if not out:
        sys.exit(f"no results in {src}")
    verd = pd.concat(out.values(), ignore_index=True)
    verd.to_csv(tdir / "h_verdicts.csv", index=False)
    lines = [f"# Hypothesis verdicts ({banner})\n", "Mechanical output of `scripts/p2_tables.py`. Every test is listed, supported or not; Holm-adjusted p values and intervals "
             "(primary family m = 15, ablation family m = 5, per protocol). A verdict is a test against the pre-stated practical margin, not a claim about real networks.\n"]
    for proto, v in out.items():
        lines.append(f"\n## Protocol {proto}\n")
        for _, r in v.iterrows():
            lines.append(f"- **{r['id']}** [{r['family']}] {r['statement']}: **{r['verdict']}** (estimate {r['estimate']:.4g}, adjusted interval [{r['adj_lo']:.4g}, {r['adj_hi']:.4g}], margin {r['margin']}, Holm p {r['p_holm']:.3g}). {r['note']}")
    (tdir / "h_verdicts.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:40]))
    print("wrote", tdir)


if __name__ == "__main__":
    main()
