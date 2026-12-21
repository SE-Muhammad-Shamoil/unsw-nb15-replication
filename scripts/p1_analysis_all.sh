#!/usr/bin/env bash
# Paper 1 analysis after the confirmatory runs. Resumable: each step leaves a marker in results/paper1/.analysis/ and is skipped
# on relaunch. Writes results/paper1/ANALYSIS_DONE. Heavy steps run single-threaded; run only after CONFIRM_DONE.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python; R=results/paper1; M=$R/.analysis; mkdir -p $M
[ -f $R/CONFIRM_DONE ] || { echo "no CONFIRM_DONE"; exit 1; }
rm -f $R/ANALYSIS_DONE
step() { local n=$1; shift; if [ -f $M/$n ]; then echo "skip $n"; else echo "== $n"; "$@"; touch $M/$n; fi; }
FIN=$($PY - <<'P'
import json; f=json.load(open("results/paper1/FROZEN.json")); print(f["backbone"]["variant"]+"-fs="+f["feature_set"]["name"])
P
)
BB=$($PY -c 'import json;print(json.load(open("results/paper1/FROZEN.json"))["backbone"]["variant"])')
export OMP_NUM_THREADS=1
step tables       bash scripts/p1_tables_all.sh
step verdict_pre  $PY scripts/p1_tables.py --stage confirm
step rankings     $PY scripts/p1_i4_rank.py "$FIN" --stage confirm --seeds 0 1 2 3 4 5 6 7 8 9 --out confirm_rankings.csv
step top10        $PY scripts/p1_top10.py confirm_rankings.csv top10_features
step faith        $PY scripts/p1_faith.py --stage confirm --protocol A B --seed 0 1 2 3 4 5 6 7 8 9 --part test
step verdicts     $PY scripts/p1_verdicts.py --stage confirm
step site_tables  $PY scripts/p1_site_tables.py --stage confirm
step v2_fit       $PY scripts/p1_fit.py --stage dev --protocol A B --seed 100 101 102 --model xgboost --variant "$BB" --inner cluster --n-jobs 1
step v2           $PY scripts/p1_v2.py
step figures      $PY scripts/p1_figures.py --stage confirm
step site_export  $PY scripts/make_site_data.py
touch $R/ANALYSIS_DONE; echo "analysis done"
