"""Small CSVs for the website export (design section 13): reliability points and margin-band sweep of the final model.
usage: p1_site_tables.py --stage confirm|dev [--seeds ...] -> tables/{pre}site_calibration_points.csv, {pre}site_coverage.csv"""
import argparse, json, sys, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from ids import calib, export, selective as S
ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="confirm"); ap.add_argument("--seeds", nargs="+", type=int, default=list(range(10))); ap.add_argument("--protocol", default="A")
a = ap.parse_args(); pre = "" if a.stage == "confirm" else "dev_"
fz = json.loads((R / "FROZEN.json").read_text()); final = f"{fz['backbone']['variant']}-fs={fz['feature_set']['name']}"
cfg = {"calibrator": fz["calibrator"]["name"], "band": fz["band"]["margin"], "r95_recall": fz["threshold_rule"]["recall"], "tau_type_acc": fz["tau_type"]["target_accuracy"]}
cr, cc, ok_r, ok_c, curves = [], [], [], [], []
for s in a.seeds:
    try: z = load(a.stage, f"{a.protocol}_s{s}_xgboost_{final}")
    except FileNotFoundError: continue
    y, yb, P = z["y_test"].astype(int), z["yb_test"].astype(int), z["P_test"].astype(float)
    e = export.export_arrays(z["P_cal"], z["y_cal"], z["P_val"], z["y_val"], z["yb_val"], z["P_test"], cfg); C = e["type_proba"].astype(float)
    cr.append(P.max(1)); ok_r.append(P.argmax(1) == y); cc.append(C.max(1)); ok_c.append(C.argmax(1) == y)
    pc = e["p_attack_cal"].astype(float); thr = float(e["thr_r95"]); rows = []
    for d in np.linspace(0, max(thr, 1 - thr), 200):
        m = S.decision_metrics(yb, S.apply_band(pc, thr - d, thr + d)); rows.append((m["coverage"], m["auto_fpr"]))
    curves.append(rows)
if cr:
    out = []
    for tag, c, o in (("cal", cc, ok_c), ("raw", cr, ok_r)):
        pts = calib.reliability_points(np.concatenate(c), np.concatenate(o).astype(float))
        out += [{"kind": tag, **q} for q in pts]
        out.append({"kind": tag + "_ece", "confidence": calib.ece_binned(np.concatenate(c), np.concatenate(o).astype(float)), "accuracy": np.nan, "n": sum(len(x) for x in c)})
    pd.DataFrame(out).to_csv(R / "tables" / f"{pre}site_calibration_points.csv", index=False)
    cv = np.linspace(0.5, 1.0, 26); fp = []
    for rows in curves:
        r = np.array(rows); o = np.argsort(r[:, 0]); fp.append(np.interp(cv, r[o, 0], np.nan_to_num(r[o, 1])))
    fpr_all = np.mean(fp, 0); pd.DataFrame({"coverage": cv, "false_alarm": fpr_all, "random": fpr_all[-1]}).to_csv(R / "tables" / f"{pre}site_coverage.csv", index=False)
    print("site tables written for", len(cr), "seeds")
