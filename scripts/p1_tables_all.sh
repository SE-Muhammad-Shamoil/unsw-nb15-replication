#!/usr/bin/env bash
# Build Paper 1 confirmatory tables into results/paper1/tables/ and write results/paper1/TABLES_DONE.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python; R=results/paper1
[ -f $R/CONFIRM_DONE ] || { echo "confirmatory runs not finished (no CONFIRM_DONE)"; exit 1; }
rm -f $R/TABLES_DONE
$PY scripts/p1_tables.py --stage confirm
cp -f $R/tables/arm_L_per_seed.csv $R/arm_L_per_seed.csv 2>/dev/null || true
$PY scripts/p1_fit.py --manifest
touch $R/TABLES_DONE
echo "tables done"
