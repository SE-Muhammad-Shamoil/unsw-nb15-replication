#!/usr/bin/env bash
# Paper 2 pipeline: export (Paper 1 stored predictions for development) -> dev iterations 1-4 (scripted freeze) -> FROZEN.json -> confirm -> tables.
# Started by the free autopilot when Paper 1's confirmatory run is done (results/paper1/CONFIRM_DONE). Resumable: each stage skips finished work.
# Gate: refuses if the git tag paper2-design-v1.1 is missing (the hub tags it after checking pilot v2).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
R=results/paper2
git tag | grep -qx paper2-design-v1.1 || { echo "git tag paper2-design-v1.1 is missing: hub gate not passed"; exit 3; }
[ -f results/paper1/FROZEN.json ] || { echo "no Paper 1 FROZEN.json"; exit 1; }
# 1. export: development (validation) predictions for protocol A, seeds 100-102 (skipped if present); test predictions come from Paper 1's confirm run
need=0; for s in 100 101 102; do [ -f results/paper1/preds/A_val_seed$s.npz ] || need=1; done
if [ $need = 1 ]; then $PY scripts/p1_export_preds.py --stage dev --split val --protocol A --seed 100 101 102; fi
# 2. development iterations 1-4 and the scripted freeze
if [ ! -f $R/FROZEN.json ]; then $PY scripts/p2_dev.py --iteration all --streams 30 --workers 3; fi
[ -f $R/FROZEN.json ] || { echo "freeze did not produce FROZEN.json"; exit 1; }
# 3. confirmatory runs, 4. tables
bash scripts/p2_confirm_all.sh
bash scripts/p2_tables_all.sh
echo "paper 2 pipeline done"
