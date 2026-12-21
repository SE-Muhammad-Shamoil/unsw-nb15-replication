#!/usr/bin/env bash
# Paper 2 tables, statistics and figures (design section 15 step 10): primary Holm family m = 15, ablation family m = 5, SP table,
# strata, frontier figures (PDF + PNG), mechanical verdict table results/paper2/tables/h_verdicts.csv. Writes results/paper2/TABLES_DONE.
# P2_NONCONF=1: the same on results/paper2/confirm_dryrun (labelled non-confirmatory output folders).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
R=results/paper2
if [ "${P2_NONCONF:-0}" = "1" ]; then
  $PY scripts/p2_tables.py --non-confirmatory; touch $R/tables_dryrun/TABLES_DONE; exit 0
fi
[ -f $R/CONFIRM_DONE ] || { echo "no $R/CONFIRM_DONE"; exit 1; }
rm -f $R/TABLES_DONE
$PY scripts/p2_tables.py
touch $R/TABLES_DONE
echo "tables done"
