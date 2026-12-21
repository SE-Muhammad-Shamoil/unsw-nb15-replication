"""I3 extras: conformal coverage vs nominal at alpha in {0.01,0.05,0.10} (VAL and TEST) and V2 transfer."""
import sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_i3 import *
model, var, cname = sys.argv[1:4]
rows = []
for proto in "AB":
    for seed in (100, 101, 102):
        z = load("dev", f"{proto}_s{seed}_{model}_{var}")
        Pc, Pv, Pt = calibrated(z, cname); ycal = z["y_cal"].astype(int)
        for a in (0.01, 0.05, 0.10):
            q = S.fit_mondrian_lac(Pc, ycal, a)
            for part, P, y in (("val", Pv, z["y_val"].astype(int)), ("test", Pt, z["y_test"].astype(int))):
                r = S.conformal_report(S.predict_sets(P, q), y, CL)
                rows.append({"protocol": proto, "seed": seed, "alpha": a, "part": part, "nominal": 1 - a, "coverage": r["coverage"],
                             "mean_set_size": r["mean_set_size"], "review_rate": r["review_rate"], "min_class_cov": np.nanmin(list(r["per_class_coverage"].values()))})
df = pd.DataFrame(rows); df.to_csv(R / "tables" / "i3_conformal_alpha.csv", index=False)
print(df.groupby(["protocol", "alpha", "part"])[["nominal", "coverage", "mean_set_size", "review_rate", "min_class_cov"]].mean().round(3))
