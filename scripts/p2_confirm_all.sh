#!/usr/bin/env bash
# Paper 2 confirmatory programme (design section 15 step 9 with Deviation D9): reduced matrix, chunks A 0-4, A 5-9, B 0-9.
# Reads only results/paper2/FROZEN.json and Paper 1's TEST predictions. Resumable (finished units are skipped), at most 3 worker
# processes, RAM-aware (each unit waits for >= 1500 MB available). Writes results/paper2/CONFIRM_DONE when every unit is done.
# P2_NONCONF=1: dry run on Paper 1 VALIDATION predictions (A, seed 100) with FROZEN_DRYRUN.json -> results/paper2/confirm_dryrun (labelled).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
R=results/paper2
if [ "${P2_NONCONF:-0}" = "1" ]; then
  EXTRA=(--non-confirmatory ${P2_CONFIRM_ARGS:-})
  rm -f $R/confirm_dryrun/CONFIRM_DONE
  $PY scripts/p2_confirm.py --unit A:100 "${EXTRA[@]}"
  $PY scripts/p2_confirm.py --manifest --protocols A --units-seeds 100 "${EXTRA[@]}"
  touch $R/confirm_dryrun/CONFIRM_DONE
  echo "dry-run confirmation done (NON-CONFIRMATORY)"; exit 0
fi
[ -f $R/FROZEN.json ] || { echo "no $R/FROZEN.json: run scripts/p2_dev.py --iteration all first"; exit 1; }
git tag | grep -qx paper2-design-v1.1 || { echo "git tag paper2-design-v1.1 is missing"; exit 3; }
for p in A B; do for s in 0 1 2 3 4 5 6 7 8 9; do
  [ -f results/paper1/preds/${p}_test_seed${s}.npz ] || { echo "missing Paper 1 TEST predictions ${p}_test_seed${s}.npz (Paper 1 confirm not finished)"; exit 4; }
done; done
rm -f $R/CONFIRM_DONE
chunk() {  # protocol seeds... : units in parallel, at most 3 processes
  local p=$1; shift
  printf '%s\n' "$@" | xargs -P 3 -I{} $PY scripts/p2_confirm.py --unit $p:{} ${P2_SCEN:+--scenario-seeds $P2_SCEN}
}
chunk A 0 1 2 3 4
chunk A 5 6 7 8 9
chunk B 0 1 2 3 4 5 6 7 8 9
$PY scripts/p2_confirm.py --manifest ${P2_SCEN:+--scenario-seeds $P2_SCEN}
touch $R/CONFIRM_DONE
echo "confirmatory programme done"
