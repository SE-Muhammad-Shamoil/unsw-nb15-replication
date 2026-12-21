"""Learning curve table + Iteration 1 tables (VAL only)."""
import sys, glob, re, json
sys.path.insert(0, "scripts")
from p1_common import *
import pandas as pd
from sklearn.metrics import roc_auc_score
from ids import metrics, calib

def val_row(z):
    P = z["P_val"]; y = z["y_val"].astype(int); yb = z["yb_val"].astype(int)
    s = att_score(P)
    r = {"auc": roc_auc_score(yb, s), "fpr95": metrics.fpr_at_recall(yb, s)}
    if P.shape[1] == 10:
        pred = P.argmax(1)
        r.update(metrics.multiclass_metrics(y, pred, labels=list(range(10))))
        pc = {t["class"]: t for t in metrics.per_class_table(y, pred, CL)}
        for c in CL: r[f"rec_{c}"] = pc[c]["recall"]; r[f"f1_{c}"] = pc[c]["f1"]
        r["ece"] = calib.ece_top_label(P.astype(float), y) if hasattr(calib, "ece_top_label") else float("nan")
    return r

rows = []
for stage in ("lc", "dev"):
    for f in sorted(glob.glob(str(R / stage / "preds" / "*.json"))):
        key = Path(f).stem
        m = re.match(r"([AB])_s(\d+)_(decision_tree|gaussian_nb|xgboost|catboost|mlp)_(.+?)(?:_f([\d.]+))?$", key)
        proto, seed, model, var, frac = m.groups()
        rows.append({"stage": stage, "protocol": proto, "seed": int(seed), "model": model, "variant": var,
                     "frac": float(frac) if frac else 1.0, **val_row(load(stage, key))})
df = pd.DataFrame(rows); df.to_csv(R / "tables" / "i1_val_all.csv", index=False)
print(df.columns.tolist())
