#!/usr/bin/env bash
# Paper 1 confirmatory programme (design_paper1.md section 7 plan). Reads results/paper1/FROZEN.json.
# Resumable: scripts/p1_fit.py skips finished keys. At most 3 fit processes in parallel (n_jobs 2 each, <1 GB each).
# Order: A seeds 0-4, A 5-9, B 0-4, B 5-9; archive after each chunk; stored-predictions export; CONFIRM_DONE at the end.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
R=results/paper1
[ -f $R/FROZEN.json ] || { echo "no FROZEN.json"; exit 1; }
rm -f $R/CONFIRM_DONE
run_unit() {  # protocol seed ; all variants of one (protocol, seed) share one data preparation
  local p=$1 s=$2
  mapfile -t PLAN < <($PY scripts/p1_confirm_plan.py variants)
  local args=()
  # group variants by model (p1_fit takes the cross product of --model and --variant, so call per model)
  for line in "${PLAN[@]}"; do
    set -- $line; args+=("$1:$2")
  done
  for m in xgboost decision_tree gaussian_nb mlp catboost; do
    vs=()
    for a in "${args[@]}"; do [ "${a%%:*}" = "$m" ] && vs+=("${a#*:}"); done
    [ ${#vs[@]} -gt 0 ] && $PY scripts/p1_fit.py --stage confirm --protocol $p --seed $s --model $m --variant "${vs[@]}" --n-jobs 2
  done
}
export -f run_unit; export PY
chunk() {  # protocol seeds...
  local p=$1; shift
  printf '%s\n' "$@" | xargs -P 3 -I{} bash -c "run_unit $p {}"
  $PY scripts/p1_fit.py --archive confirm
}
chunk A 0 1 2 3 4
chunk A 5 6 7 8 9
chunk B 0 1 2 3 4
chunk B 5 6 7 8 9
$PY scripts/p1_fit.py --manifest
$PY scripts/p1_export_preds.py --stage confirm --split test --protocol A B --seed 0 1 2 3 4 5 6 7 8 9 --evasion
touch $R/CONFIRM_DONE
echo "confirmatory programme done"
