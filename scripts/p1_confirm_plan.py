"""Print the confirmatory plan derived from results/paper1/FROZEN.json.
usage: p1_confirm_plan.py variants   -> one "model variant" per line
"""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "results" / "paper1"
fz = json.loads((R / "FROZEN.json").read_text())
V = fz["backbone"]["variant"]; F = fz["feature_set"]["name"]; k = fz["arms"]["krand"]
lines = [("xgboost", "bin"), ("xgboost", V)]
if F:
    lines += [("xgboost", f"{V}-fs={F}"), ("xgboost", f"bin-fs={F}"), ("xgboost", f"{V}-fs={fz['arms']['S2']}")]
lines += [("xgboost", f"{V}-rk{k}d{d}") for d in range(5)]
lines += [("xgboost", f"{V}-fs=live"), ("xgboost", f"{V}-fs=live_core")]
lines += [(m, "multi") for m in ("decision_tree", "gaussian_nb", "mlp", "catboost")]
if sys.argv[1] == "variants":
    for m, v in lines: print(m, v)
