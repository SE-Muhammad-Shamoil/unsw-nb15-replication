"""Paper 2: write LaTeX tables and number macros from results/paper2/tables (read only).
Output: paper/generated/p2_numbers.tex and paper/generated/p2_tables_*.tex.  Run: .venv/bin/python scripts/paper2_results_tex.py"""
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "results/paper2/tables"
OUT = ROOT / "paper/generated"
OUT.mkdir(parents=True, exist_ok=True)
FIG = ROOT / "paper/paper2/figures"
FIG.mkdir(parents=True, exist_ok=True)
for f in ("frontier_bhbr_leakage", "spoof_victims", "reliability", "workload"):
    shutil.copy(ROOT / f"results/paper2/figures/{f}.pdf", FIG / f"{f}.pdf")

S = {p: pd.read_csv(T / f"summary_{p}.csv").set_index(["cell", "policy"]) for p in "AB"}
SP = {p: pd.read_csv(T / f"sp_table_{p}.csv").set_index(["cell", "policy"]) for p in "AB"}
REC = {p: pd.read_csv(T / f"recommender_{p}.csv").set_index("ranker") for p in "AB"}
STR = pd.read_csv(T / "strata_recommender_A.csv").set_index(["ranker", "stratum"])
V = pd.read_csv(T / "h_verdicts.csv")
M: dict[str, str] = {}


def pc(x, d=1):
    return f"{100*x:.{d}f}\\%"


def pp(x, d=1):
    return f"{100*x:+.{d}f}".replace("-", "$-$")


def g(p, cell, pol, col):
    return S[p].loc[(cell, pol), col]


# ---- macros
for p in "AB":
    for cell in ("BG", "NZ"):
        for pol in ("B1", "B2", "B3", "B4"):
            M[f"PTwoBhbr{pol}{cell}{p}"] = pc(g(p, cell, pol, "bhbr"))
            M[f"PTwoBfl{pol}{cell}{p}"] = pc(g(p, cell, pol, "bfl"))
    M[f"PTwoRateShareBG{p}"] = pc(g(p, "BG", "B4", "benign_hosts_ratelimited_share"), 0)
    for cell in (("B30", "B90", "MIX") if p == "A" else ("B30", "MIX")):
        for pol in ("B2", "B3", "B4"):
            M[f"PTwoLeak{pol}{cell}{p}"] = pc(g(p, cell, pol, "leakage"))
            M[f"PTwoCont{pol}{cell}{p}"] = pc(g(p, cell, pol, "containment_rate"))
    for pol in ("B1", "B2", "B3", "B4"):
        M[f"PTwoProtViol{pol}{p}"] = f"{g(p, 'BG', pol, 'protected_violations'):.1f}"
        M[f"PTwoMaxBlocks{pol}{p}"] = f"{g(p, 'BG', pol, 'max_concurrent_blocks'):.1f}"
        M[f"PTwoCost{pol}BG{p}"] = f"{g(p, 'BG', pol, 'cost_l10'):,.0f}".replace(",", "{,}")
    M[f"PTwoWorkloadBfour{p}"] = f"{g(p, 'BG', 'B4', 'workload_ratio'):.3f}"
    M[f"PTwoWorkloadBzero{p}"] = f"{g(p, 'BG', 'B0', 'workload_ratio'):.3f}"
    for rk, nm in (("R-ours", "Ours"), ("R-static", "Static"), ("R-type", "Type"), ("R-random", "Random")):
        M[f"PTwoNdcg{nm}{p}"] = f"{REC[p].loc[rk, 'ndcg3']:.3f}"
        M[f"PTwoPone{nm}{p}"] = f"{REC[p].loc[rk, 'p1']:.3f}"
        M[f"PTwoHarm{nm}{p}"] = pc(REC[p].loc[rk, "harmful_top1"])
        M[f"PTwoMin{nm}{p}"] = f"{REC[p].loc[rk, 'analyst_minutes']:.1f}"
for cell in ("SS15", "SS45", "SS90"):
    for pol in ("B3", "B4"):
        M[f"PTwoLeak{pol}{cell}A"] = pc(g("A", cell, pol, "leakage"))
        M[f"PTwoCont{pol}{cell}A"] = pc(g("A", cell, pol, "containment_rate"))
for cell, nm in (("E1", "EOne"), ("E1-S2", "EOneS"), ("E2B4", "ETwoFour"), ("E2A", "ETwoA"), ("E3", "EThree"), ("E4", "EFour")):
    for pol in ("B3", "B4"):
        M[f"PTwoLeak{pol}{nm}"] = pc(g("A", cell, pol, "leakage"))
        M[f"PTwoCont{pol}{nm}"] = pc(g("A", cell, pol, "containment_rate"))
M["PTwoAtenViol"] = f"{g('A', 'BG', 'A10', 'protected_violations'):.2f}"
M["PTwoRlBfourE"] = f"{g('A','E3','B4','rl_pp'):.2f}"
M["PTwoRlAsixE"] = f"{g('A','E3','A6','rl_pp'):.2f}"
M["PTwoRlAseven"] = f"{g('A','E3','A7','rl_pp'):.2f}"
M["PTwoRlAsixSeven"] = f"{g('A','E3','A6+A7','rl_pp'):.2f}"
M["PTwoRlBthreeE"] = f"{g('A','E3','B3','rl_pp'):.2f}"
for cell in ("SP_V1_R10", "SP_V5_R10", "SP_V20_R10"):
    r = SP["A"].loc[(cell, "B4")]
    M[f"PTwoVictB{cell.replace('_','')}"] = f"{r.victims_blocked:.2f}"
    M[f"PTwoVictN{cell.replace('_','')}"] = f"{r.victims:.0f}"
    if (cell, "A3") in SP["A"].index:
        M[f"PTwoVictAthree{cell.replace('_','')}"] = f"{SP['A'].loc[(cell,'A3'),'victims_blocked']:.2f}"
    M[f"PTwoVictBthree{cell.replace('_','')}"] = f"{SP['A'].loc[(cell,'B3'),'victims_blocked']:.2f}" if (cell, "B3") in SP["A"].index else ""
r = SP["A"].loc[("SPV_V5_R10", "B4")]
M["PTwoSpvFiveBlocked"] = f"{r.victims_blocked:.2f}"
M["PTwoSpvFiveN"] = f"{r.victims:.0f}"
r = SP["A"].loc[("SPV_V20_R10", "B4")]
M["PTwoSpvTwentyBlocked"] = f"{r.victims_blocked:.2f}"
M["PTwoSpvTwentyN"] = f"{r.victims:.0f}"
r = SP["A"].loc[("SP_V5_R10", "B4")]
M["PTwoI9Pass"] = str(int(r.i9_pass))
M["PTwoI9N"] = str(int(r.i9_streams))
M["PTwoI9Lower"] = f"{r.i9_clopper_lower95:.3f}"
r = SP["B"].loc[("SP_V5_R10", "B4")]
M["PTwoVictBFiveB"] = f"{r.victims_blocked:.2f}"
M["PTwoSpvNstreamsA"] = str(int(S["A"].loc[("SP_V5_R10", "B4"), "n_streams"]))
M["PTwoNStreams"] = str(int(S["A"].loc[("BG", "B4"), "n_streams"]))
M["PTwoNStreamsB"] = str(int(S["B"].loc[("BG", "B4"), "n_streams"]))
inv = pd.read_csv(T / "invariants_A.csv", header=None, skiprows=3)
M["PTwoMaxBlocksAll"] = str(int(pd.to_numeric(inv[4], errors="coerce").max()))
M["PTwoProtSum"] = str(int(pd.to_numeric(inv[1], errors="coerce").sum()))
M["PTwoCells"] = str(len(inv))

# verdict counts
M["PTwoNSupported"] = str((V.verdict == "SUPPORTED").sum())
M["PTwoNNot"] = str((V.verdict == "NOT SUPPORTED").sum())
M["PTwoNInsufficient"] = str((V.verdict == "INSUFFICIENT DATA").sum())
M["PTwoNTests"] = str(len(V))


def vrow(pid, prot):
    return V[(V.id == pid) & (V.protocol == prot)].iloc[0]


for pid, nm in (("H1:B3:BG", "HoneBthreeBG"), ("H1:B3:NZ", "HoneBthreeNZ"), ("H2:leakage:B30", "HtwoLeak"), ("H5:E3", "HfiveEthree"), ("H3:B3:MIX", "HthreeBthree"),
                ("H3:B1:MIX", "HthreeBone"), ("H2:containment:B30", "HtwoCont"), ("H1:B1:BG", "HoneBoneBG"), ("H1:B2:BG", "HoneBtwoBG"), ("A1:BG", "AoneBG"), ("A3:SP_V5_R10", "AthreeSP"),
                ("A5", "AfiveWork"), ("H6:R-static", "HsixStatic"), ("H6:R-type", "HsixType"), ("H7:MIX", "HsevenMix"), ("A2:BG", "AtwoBG")):
    for p in "AB":
        r = vrow(pid, p)
        M[f"PTwoV{nm}{p}"] = r.verdict.lower()
        if pd.notna(r.estimate):
            M[f"PTwoEst{nm}{p}"] = f"{r.estimate:+.3f}".replace("-", "$-$")
            M[f"PTwoLo{nm}{p}"] = f"{r.adj_lo:+.3f}".replace("-", "$-$")
            M[f"PTwoHi{nm}{p}"] = f"{r.adj_hi:+.3f}".replace("-", "$-$")
M["PTwoEstHoneBthreeBGpp"] = pp(vrow("H1:B3:BG", "A").estimate)
M["PTwoEstHoneBthreeNZpp"] = pp(vrow("H1:B3:NZ", "A").estimate)
M["PTwoEstHtwoLeakpp"] = pp(vrow("H2:leakage:B30", "A").estimate)
M["PTwoEstHtwoLeakBpp"] = pp(vrow("H2:leakage:B30", "B").estimate)
M["PTwoEstHfiveAbs"] = f"{abs(vrow('H5:E3','A').estimate):.2f}"
M["PTwoEstAfiveWorkA"] = f"{vrow('A5','A').estimate:.1f}"
M["PTwoEstAfiveWorkB"] = f"{vrow('A5','B').estimate:.1f}"
M["PTwoEstHthreeBoneA"] = pc(vrow("H3:B1:MIX", "A").estimate, 0)
M["PTwoEstHthreeBthreeA"] = pc(vrow("H3:B3:MIX", "A").estimate, 0)
M["PTwoEstHthreeBthreeB"] = pc(vrow("H3:B3:MIX", "B").estimate, 0)
M["PTwoEstHsixStaticA"] = f"{vrow('H6:R-static','A').estimate:+.2f}"
M["PTwoEstHsixTypeA"] = f"{vrow('H6:R-type','A').estimate:+.2f}"
M["PTwoMedianIF"] = pc(float(str(vrow("H7:MIX", "A").note).split("median")[1].strip()), 1)
M["PTwoMedianIFB"] = pc(float(str(vrow("H7:MIX", "B").note).split("median")[1].strip()), 1)
M["PTwoRecStaticAttackNdcg"] = f"{STR.loc[('R-static','attack'),'ndcg3']:.3f}"
M["PTwoRecOursAttackNdcg"] = f"{STR.loc[('R-ours','attack'),'ndcg3']:.3f}"
M["PTwoRecTypeAttackNdcg"] = f"{STR.loc[('R-type','attack'),'ndcg3']:.3f}"
M["PTwoRecOursBenignNdcg"] = f"{STR.loc[('R-ours','benign'),'ndcg3']:.3f}"
M["PTwoRecStaticBenignNdcg"] = f"{STR.loc[('R-static','benign'),'ndcg3']:.3f}"
M["PTwoRecOursBenignHarm"] = pc(STR.loc[("R-ours", "benign"), "harmful_top1"])
M["PTwoRecAttackN"] = f"{int(STR.loc[('R-ours','attack'),'n']):,}".replace(",", "{,}")
M["PTwoRecBenignN"] = f"{int(STR.loc[('R-ours','benign'),'n']):,}".replace(",", "{,}")
import glob

# recommender confidence: decile reliability on the confirmatory incidents of protocol A (R-ours)
_rec = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(ROOT / "results/paper2/confirm/A_seed*_rec.csv")))])
_o = _rec[_rec.ranker == "R-ours"]
_o = _o.assign(bin=pd.qcut(_o.q.rank(method="first"), 10, labels=False))
_g = _o.groupby("bin").agg(conf=("q", "mean"), rate=("label", "mean"), n=("q", "size"))
M["PTwoRecEce"] = f"{(_g.n * (_g.conf - _g.rate).abs()).sum() / _g.n.sum():.3f}"
M["PTwoRecTopConf"] = f"{_g.conf.iloc[-1]:.2f}"
M["PTwoRecTopRate"] = f"{_g.rate.iloc[-1]:.2f}"
M["PTwoRecN"] = f"{len(_o):,}".replace(",", "{,}")
# ablation A9: no automatic level 3 (rate limits only)
M["PTwoAnineBhbr"] = pc(g("A", "BG", "A9", "bhbr"))
M["PTwoAnineBfl"] = pc(g("A", "BG", "A9", "bfl"))
M["PTwoAnineBhbrNZ"] = pc(g("A", "NZ", "A9", "bhbr"))
M["PTwoAnineBflNZ"] = pc(g("A", "NZ", "A9", "bfl"))
M["PTwoAnineLeakBThreeZero"] = pc(g("A", "B30", "A9", "leakage"))
M["PTwoAnineContBThreeZero"] = pc(g("A", "B30", "A9", "containment_rate"), 0)
M["PTwoAnineLeakMIX"] = pc(g("A", "MIX", "A9", "leakage"))
M["PTwoAnineContMIX"] = pc(g("A", "MIX", "A9", "containment_rate"), 0)
_l1 = pd.read_csv(ROOT / "results/paper1/tables/ladder_summary.csv").set_index(["protocol", "metric"])
for _p in "AB":
    M[f"PTwoTlo{_p}"] = f"{_l1.loc[(_p, 'L2_band_t_lo'), 'mean']:.2f}"
    M[f"PTwoThi{_p}"] = f"{_l1.loc[(_p, 'L2_band_t_hi'), 'mean']:.2f}"
fz = json.loads((ROOT / "results/paper2/FROZEN.json").read_text())
M["PTwoStructure"] = fz["structure"]
M["PTwoRateShareNZA"] = pc(g("A", "NZ", "B4", "benign_hosts_ratelimited_share"), 0)

_DIG = {"0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four", "5": "Five", "6": "Six", "7": "Seven", "8": "Eight", "9": "Nine"}


def mname(k):
    return "".join(_DIG.get(c, c) for c in k).replace("_", "")


with open(OUT / "p2_numbers.tex", "w") as fh:
    fh.write("% generated by scripts/paper2_results_tex.py; do not edit\n")
    for k, v in M.items():
        fh.write(f"\\newcommand{{\\{mname(k)}}}{{{v}}}\n")

# ---- tables
tabs: dict[str, str] = {}


def table(name, caption, colspec, header, rows, star=False, note=None):
    env = "table*" if star else "table"
    s = [f"\\begin{{{env}}}[t]", "\\caption{" + caption + "}", f"\\label{{tab:{name}}}", "\\centering\\footnotesize\\setlength{\\tabcolsep}{3.5pt}",
         f"\\begin{{tabular}}{{{colspec}}}", "\\toprule", header + " \\\\", "\\midrule"]
    for r in rows:
        s.append(r if r == "\\midrule" else r + " \\\\")
    s += ["\\bottomrule", "\\end{tabular}"]
    if note:
        s.append("\\\\[2pt]{\\footnotesize " + note + "}")
    s.append(f"\\end{{{env}}}")
    tabs[name] = "\n".join(s)


# safety
rows = []
for p in "AB":
    for cell in ("BG", "NZ"):
        for pol in ("B1", "B2", "B3", "B4"):
            r = S[p].loc[(cell, pol)]
            rows.append(f"{p} & {cell} & {pol} & {pc(r.bhbr)} & {pc(r.bfl)} & {r.protected_violations:.2f} & {r.max_concurrent_blocks:.1f} & {r.cost_l10:,.0f}".replace(",", "{,}"))
        rows.append("\\midrule" if not (p == "B" and cell == "NZ") else rows.pop())
table("safety", "Safety on the benign cells (mean over streams of the model-seed means; 200 streams per cell and protocol; protocol B has no ablation cells). BHBr is the share of benign hosts blocked at least once, BFL the share of benign flows dropped or limited, then protected-host violations per stream, the largest number of concurrent blocks and the scalar cost with $\\lambda=10$. B0 (no action) has zero in the first columns and is omitted.",
      "lllrrrrr", "Prot. & Cell & Policy & BHBr & BFL & Viol. & Max blocks & Cost", rows, star=True)

# containment
rows = []
for cell in ("B30", "B90", "MIX", "SS15", "SS45", "SS90"):
    cs = []
    for pol in ("B2", "B3", "B4"):
        r = S["A"].loc[(cell, pol)]
        cs += [pc(r.containment_rate, 0), pc(r.leakage)]
    rows.append(f"{cell} & " + " & ".join(cs))
table("contain", "Containment and leakage of attack episodes on protocol A (containment: share of episodes contained below 10 per cent leakage; leakage: share of episode flows that pass enforcement).",
      "lcccccc", "Cell & \\multicolumn{2}{c}{B2 threshold} & \\multicolumn{2}{c}{B3 ban-after-$N$} & \\multicolumn{2}{c}{B4 engine} \\\\ \\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\\cmidrule(lr){6-7} & Cont. & Leak. & Cont. & Leak. & Cont. & Leak.", rows)

# attacks on the prevention layer
rows = []
for cell, lab in (("E1", "E1 TTL evasion (shifted)"), ("E1-S2", "E1 on compact set without TTL"), ("E2A", "E2A dilution with chaff"), ("E2B4", "E2B4 low and slow, 4 per 10 min"), ("E3", "E3 waits out each block"), ("E4", "E4 rotating sources")):
    a, b = S["A"].loc[(cell, "B3")], S["A"].loc[(cell, "B4")]
    rows.append(f"{lab} & {pc(a.containment_rate,0)} & {pc(a.leakage)} & {pc(b.containment_rate,0)} & {pc(b.leakage)}")
table("attacks", "Attacks on the prevention layer on protocol A: containment and leakage of the tuned ban-after-$N$ policy (B3) and the engine (B4).",
      "lcccc", "Cell & \\multicolumn{2}{c}{B3} & \\multicolumn{2}{c}{B4} \\\\ \\cmidrule(lr){2-3}\\cmidrule(lr){4-5} & Cont. & Leak. & Cont. & Leak.", rows)

# spoofing
rows = []
for p, cells in (("A", ("SP_V1_R10", "SP_V5_R10", "SP_V20_R10", "SPV_V5_R10", "SPV_V20_R10")), ("B", ("SP_V5_R10",))):
    for cell in cells:
        cs = []
        for pol in ("B2", "B3", "A3", "B4"):
            if (cell, pol) in SP[p].index:
                r = SP[p].loc[(cell, pol)]
                cs.append(f"{r.victims_blocked:.2f}")
            else:
                cs.append("--")
        r = SP[p].loc[(cell, "B4")]
        i9 = f"{int(r.i9_pass)}/{int(r.i9_streams)}" if pd.notna(r.i9_pass) else "--"
        rows.append(f"{p} & {cell.replace('_', chr(92)+'_')} & {int(r.victims)} & " + " & ".join(cs) + f" & {i9}")
table("spoof", "Spoofed floods in the name of benign victims (flows per second after the second underscore): mean number of victims blocked per stream by the threshold policy (B2), the ban policy (B3), the engine without the validation gate (A3) and the engine (B4), and the number of streams passing invariant I9 (no victim of a forged flood without validated evidence is blocked). The SPV cells carry the validation flag on forged flows, which violates the threat model on purpose.",
      "llcccccc", "Prot. & Cell & Victims & B2 & B3 & A3 & B4 & I9", rows, star=True)

# verdicts
lab_short = {}
rows = []
ids = list(dict.fromkeys(V.id))
for pid in ids:
    ra = V[(V.id == pid) & (V.protocol == "A")]
    rb = V[(V.id == pid) & (V.protocol == "B")]

    def cell(r):
        if r.empty:
            return "--"
        r = r.iloc[0]
        if pd.isna(r.estimate):
            return f"-- & \\textbf{{{r.verdict.lower()}}}"
        return f"{r.estimate:+.3f} [{r.adj_lo:+.3f}, {r.adj_hi:+.3f}] & \\textbf{{{r.verdict.lower()}}}".replace("-", "$-$").replace("$-$", "$-$")
    nm = pid.replace("_", "\\_")
    rows.append(f"{nm} & {cell(ra)} & {cell(rb)}")
table("verdicts", "Mechanical verdicts of all pre-stated tests of the confirmatory run (estimate, Holm-adjusted 95\\% interval, verdict). Primary family H1 to H7, ablations A1 to A6; the full statements and margins are in the result files. Insufficient data means that the cell or the ablation arm was not run on protocol B in the reduced matrix.",
      "lcccc", "Test & \\multicolumn{2}{c}{Protocol A} & \\multicolumn{2}{c}{Protocol B} \\\\ \\cmidrule(lr){2-3}\\cmidrule(lr){4-5} & Estimate and interval & Verdict & Estimate and interval & Verdict", rows, star=True)

# ablations on BG (A)
rows = []
for pol, lab in (("B4", "B4 engine"), ("A1", "A1 no ratio rules"), ("A2w", "A2w weak grade ignored"), ("A2s", "A2s weak equals strong"), ("A9", "A9 no automatic level 3"), ("A10", "A10 empty protected list")):
    r = S["A"].loc[("BG", pol)]
    rows.append(f"{lab} & {pc(r.bhbr)} & {pc(r.bfl)} & {pc(r.benign_hosts_ratelimited_share, 0)} & {r.cost_l10:,.0f}".replace(",", "{,}"))
table("ablate", "Ablations on the benign background (BG), protocol A: BHBr, BFL, the share of benign hosts rate-limited at least once, and the scalar cost with $\\lambda=10$. A10 is a deterministic demonstration on 20 streams of one model seed.",
      "lcccc", "Arm & BHBr & BFL & Rate-limited & Cost", rows)

# recommender
rows = []
for p in "AB":
    for rk, lab in (("R-ours", "R-ours (evidence table)"), ("R-static", "R-static (fixed order)"), ("R-type", "R-type (by attack type)"), ("R-random", "R-random")):
        r = REC[p].loc[rk]
        rows.append(f"{p} & {lab} & {r.ndcg3:.3f} & {r.p1:.3f} & {pc(r.harmful_top1)} & {r.regret:.2f} & {r.analyst_minutes:.1f}")
    if p == "A":
        rows.append("\\midrule")
table("recommender", "Next-step recommendation against the rubric: nDCG at three, precision at one, share of harmful top-one suggestions, mean regret, and the minutes per incident of the modelled analyst.",
      "llccccc", "Prot. & Ranker & nDCG@3 & P@1 & Harm. top-1 & Regret & Minutes", rows, star=True)

for k, v in tabs.items():
    (OUT / f"p2_tables_{k}.tex").write_text("% generated by scripts/paper2_results_tex.py; do not edit\n" + v + "\n")
print(len(M), "macros;", len(tabs), "tables")
