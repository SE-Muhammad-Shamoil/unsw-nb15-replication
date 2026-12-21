"""Top-10 feature table (mean |SHAP|, rank stability, permutation importance) + LaTeX.
usage: p1_top10.py <rankings.csv> <out_stem>   e.g. confirm_rankings.csv top10_features"""
import sys
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
r = pd.read_csv(R / "tables" / sys.argv[1]); stem = sys.argv[2]
r["rank_shap"] = r.groupby(["protocol", "seed"]).shap.rank(ascending=False); r["rank_perm"] = r.groupby(["protocol", "seed"]).perm.rank(ascending=False)
n = r.groupby(["protocol", "seed"]).ngroups
t = r.groupby("feature").agg(mean_abs_shap=("shap", "mean"), shap_sd=("shap", "std"), mean_rank_shap=("rank_shap", "mean"), sd_rank_shap=("rank_shap", "std"),
                             in_top10=("rank_shap", lambda x: int((x <= 10).sum())), perm_importance=("perm", "mean"), mean_rank_perm=("rank_perm", "mean")).sort_values("mean_abs_shap", ascending=False)
t["n_rankings"] = n; t = t.head(10).reset_index(); t.insert(0, "rank", range(1, len(t) + 1))
t.round(4).to_csv(R / "tables" / f"{stem}.csv", index=False)
fmt = lambda x: f"{x:.3f}"
lines = [r"\begin{tabular}{rlrrrr}", r"\hline", r"Rank & Feature & Mean $|$SHAP$|$ & Rank (SD) & In top 10 & Permutation $\Delta$F1 \\", r"\hline"]
for _, x in t.iterrows():
    lines.append(f"{int(x['rank'])} & \\texttt{{{x.feature.replace('_', chr(92) + '_')}}} & {fmt(x.mean_abs_shap)} & {x.mean_rank_shap:.1f} ({0 if pd.isna(x.sd_rank_shap) else x.sd_rank_shap:.1f}) & {int(x.in_top10)}/{int(x.n_rankings)} & {fmt(x.perm_importance)} \\\\")
lines += [r"\hline", r"\end{tabular}"]
(R / "tables" / f"{stem}.tex").write_text("\n".join(lines) + "\n"); print(t.round(3).to_string())
