"""Write results/paper1/preds/{protocol}_{split}_seed{seed}.npz for Paper 2 (stored-predictions contract,
04_prevention_design_DECISION.md 5.1) from stored run npz files + FROZEN.json.
usage: p1_export_preds.py --stage dev --split val test --protocol A B --seed 100 101 102
Evasion arrays (evasion_{S0,S1,S2}_seed{seed}.npz, p_attack of attack rows of --split after the TTL stress shift,
grid 31/62/254 on sttl) need the saved boosters: add --evasion.
The confirm stage reads FROZEN.json via the same guard as p1_fit.py."""
import argparse, json, sys
sys.path.insert(0, "scripts")
from p1_common import *
from ids import export

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "confirm"], required=True)
    ap.add_argument("--split", nargs="+", default=["val", "test"], choices=["val", "test"])
    ap.add_argument("--protocol", nargs="+", default=["A", "B"]); ap.add_argument("--seed", nargs="+", type=int, required=True)
    ap.add_argument("--evasion", action="store_true")
    a = ap.parse_args()
    fz = json.loads((R / "FROZEN.json").read_text())
    var = fz["backbone"]["variant"] + (f"-fs={fz['feature_set']['name']}" if fz["feature_set"]["name"] else "")
    cfg = {"calibrator": fz["calibrator"]["name"], "band": fz["band"]["margin"], "r95_recall": fz["threshold_rule"]["recall"],
           "tau_type_acc": fz["tau_type"]["target_accuracy"]}
    out = R / "preds"; out.mkdir(exist_ok=True)
    for proto in a.protocol:
        for seed in a.seed:
            z = load(a.stage, f"{proto}_s{seed}_xgboost_{var}")
            for split in a.split:
                d = export.export_arrays(z["P_cal"], z["y_cal"], z["P_val"], z["y_val"], z["yb_val"], z[f"P_{split}"], cfg,
                                         row_id=z[f"idx_{split}"], y_target=z[f"y_{split}"], yb_target=z[f"yb_{split}"])
                d["y10_names"] = z["class10"]
                np.savez_compressed(out / f"{proto}_{split}_seed{seed}.npz", **d)
                print("wrote", f"{proto}_{split}_seed{seed}.npz")
            if a.evasion:
                import xgboost as xgb
                from ids import data
                tr, te, info = data.outer_frames(proto, seed)
                p = pipeline.prepare(proto, seed, frames=(tr, te, info)); tr = tr.reset_index(drop=True)
                raw = tr.iloc[p.idx["fit"]]["sttl"].to_numpy(float); mn, mx = raw.min(), raw.max()
                scol = [i for i, n in enumerate(p.feature_names) if n == "num__sttl"][0]
                split = a.split[-1]; att = p.yb[split] == 1
                arms = {"S0": fz["backbone"]["variant"], "S1": f"{fz['backbone']['variant']}-fs={fz['arms']['S1']}",
                        "S2": f"{fz['backbone']['variant']}-fs={fz['arms']['S2']}"}
                for arm, v in arms.items():
                    key = f"{proto}_s{seed}_xgboost_{v}"
                    bst = xgb.Booster(); bst.load_model(str(R / a.stage / "models" / f"{key}.main.json"))
                    cols = pipeline.select_columns(p, pipeline.parse_variant(v), seed, ROOT)
                    res = {}
                    for t in (31, 62, 254):
                        X = p.X[split][att].copy()
                        if cols is None or scol in set(cols.tolist()): X[:, scol] = (t - mn) / (mx - mn)
                        Xs = X if cols is None else X[:, cols]
                        res[f"p_attack_sttl{t}"] = (1 - bst.predict(xgb.DMatrix(Xs))[:, 0]).astype(np.float32)
                    np.savez_compressed(out / f"{proto}_evasion_{arm}_seed{seed}.npz", row_id=p.idx[split][att], **res)
                    print("wrote evasion", arm, proto, seed)

if __name__ == "__main__": main()
