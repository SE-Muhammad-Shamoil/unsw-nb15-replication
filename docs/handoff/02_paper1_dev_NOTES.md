# Paper 1 dev notes (steps 3-5): INCOMPLETE, session stopped by usage limit (2026-12-20)

## State
- Read: decision note, design_paper1.md, build and timing notes, p1_fit.py, pipeline/selective/metrics.
- Launched in background (resumable, skip-if-done), logs in the session scratchpad (lcB.log, lcA.log, i1a.log, i1b.log):
  - lc: xgboost multi, B seeds 100-104, A seeds 100-102, fractions 0.05 0.1 0.25 0.5 0.75 1.0
  - dev I1 chain 1 (A and B, seeds 100-102): xgboost multi, multi-sqrt, multi-balanced, multi-smote, hier, bin
  - dev I1 chain 2: decision_tree, gaussian_nb, mlp, catboost with multi and bin
- If the processes died, relaunch the same commands; finished keys are skipped. Check `ls results/paper1/{lc,dev}/preds/*.json | wc -l`.
- No gate has been applied. No decisions.md, no FROZEN.json, no tables, no library changes, no tests added.

## Not done (all of steps 3-5)
- Learning-curve table and plateau reading; I1 imbalance/hier/backbone gates (tuning runs: xgboost tune0-11 and catboost tune0-7 with the frozen imbalance, seed 100, then best config on 101-102).
- I2/I3 post-hoc analysis scripts and gates; V2 (`--inner cluster`); I4 SHAP arms, random-k, stress test.
- Stored-predictions contract (04_prevention DECISION 5.1): the engine's npz has P_cal/val/test, y, idx (row id), group but NOT p_attack_cal, calibrated type_proba, band_decision, t_lo/t_hi/tau_type, evasion arrays. Plan: post-freeze exporter script writing results/paper1/preds/{protocol}_{split}_seed{seed}.npz from raw npz + FROZEN.json, plus a test.

## Needs the hub / open points noticed
- Gate I3 "on A (dev seeds)" does not say VAL or TEST; decide before applying.
- Tuning order: imbalance gate first, tuning uses the winner (my reading).
