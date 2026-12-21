"""Iteration 4 step 2: build SHAP/permutation feature sets (stability + correlation collapse).
usage: p1_i4_sets.py grid            -> writes S1 sets for the k grid (featuresets/s1_k<k>.json)
       p1_i4_sets.py arms <k>        -> writes s2_k<k>, s4_k<k>
"""
import sys, json
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from ids import data

TTL = ["sttl", "dttl", "ct_state_ttl"]
GRID = [8, 12, 16, 20, 25]
FS = R / "featuresets"

def rank_tables():
    r = pd.read_csv(R / "tables" / "i4_rankings.csv")
    return r

def dedup_order(r, col, exclude=()):
    """Greedy correlation collapse (|Spearman|>0.9 on FIT numerics) in order of mean importance."""
    mean = r.groupby("feature")[col].mean().sort_values(ascending=False)
    p = pipeline.prepare("A", 100)
    names = p.feature_names
    num = {n.split("__", 1)[1]: i for i, n in enumerate(names) if n.startswith("num__")}
    Xf = p.X["fit"]
    sub = Xf[np.random.default_rng(0).choice(len(Xf), 20000, replace=False)]
    kept = []
    for f in mean.index:
        if f in exclude: continue
        drop = False
        if f in num:
            for g in kept:
                if g in num:
                    rho = pd.Series(sub[:, num[f]]).corr(pd.Series(sub[:, num[g]]), method="spearman")
                    if abs(rho) > 0.9: drop = True; break
        if not drop: kept.append(f)
    return kept

def stable_set(r, col, k, cand, min_frac=0.8):
    n = 0; cnt = {f: 0 for f in cand}
    for (_, _), g in r.groupby(["protocol", "seed"]):
        g = g[g.feature.isin(cand)].sort_values(col, ascending=False)
        for f in g.feature.head(k): cnt[f] += 1
        n += 1
    need = int(np.ceil(min_frac * n - 1e-9))
    return [f for f in cand if cnt[f] >= need], cnt

def main():
    r = rank_tables(); cmd = sys.argv[1]
    if cmd == "grid":
        cand = dedup_order(r, "shap")
        for k in GRID:
            s, cnt = stable_set(r, "shap", k, cand)
            json.dump(s, open(FS / f"s1_k{k}.json", "w")); print("S1 k", k, len(s), s)
    else:
        k = int(sys.argv[2])
        c2 = dedup_order(r, "shap", exclude=TTL); s2, _ = stable_set(r, "shap", k, c2)
        c4 = dedup_order(r, "perm"); s4, _ = stable_set(r, "perm", k, c4)
        json.dump(s2, open(FS / f"s2_k{k}.json", "w")); json.dump(s4, open(FS / f"s4_k{k}.json", "w"))
        print("S2", len(s2), s2); print("S4", len(s4), s4)
main()
