"""V2 arm: thresholds/band chosen on cluster-held-out VAL vs default random-group VAL, transferred to TEST.
usage: p1_v2.py [--stage dev] [--seeds 100 101 102]  (needs runs of the backbone with --inner cluster, keys *_cl)"""
import argparse, json, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from ids import export, metrics, selective as S
ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="dev"); ap.add_argument("--seeds", nargs="+", type=int, default=[100, 101, 102]); a = ap.parse_args()
fz = json.loads((R / "FROZEN.json").read_text()); V = fz["backbone"]["variant"]
cfg = {"calibrator": fz["calibrator"]["name"], "band": fz["band"]["margin"], "r95_recall": fz["threshold_rule"]["recall"], "tau_type_acc": fz["tau_type"]["target_accuracy"]}
rows = []
for p in "AB":
    for s in a.seeds:
        for tag, key in (("random_val", f"{p}_s{s}_xgboost_{V}"), ("cluster_val", f"{p}_s{s}_xgboost_{V}_cl")):
            try: z = load(a.stage, key)
            except FileNotFoundError: continue
            e = export.export_arrays(z["P_cal"], z["y_cal"], z["P_val"], z["y_val"], z["yb_val"], z["P_test"], cfg)
            yb = z["yb_test"].astype(int); m = S.decision_metrics(yb, e["band_decision"]); pc = e["p_attack_cal"]; pos = pc >= float(e["thr_r95"])
            rows.append({"protocol": p, "seed": s, "validation": tag, "t_lo": float(e["t_lo"]), "t_hi": float(e["t_hi"]), "thr_r95": float(e["thr_r95"]),
                         "test_band_coverage": m["coverage"], "test_band_auto_fpr": m["auto_fpr"], "test_band_auto_fnr": m["auto_fnr"],
                         "test_r95_fpr": float((pos & (yb == 0)).sum() / (yb == 0).sum()), "test_r95_recall": float((pos & (yb == 1)).sum() / (yb == 1).sum())})
d = pd.DataFrame(rows); d.to_csv(R / "tables" / "v2_transfer.csv", index=False)
print(d.groupby(["protocol", "validation"]).mean(numeric_only=True).drop(columns="seed").round(4).T)
