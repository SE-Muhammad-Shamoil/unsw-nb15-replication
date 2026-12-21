# Paper 1 dev notes (steps 3-5), 2026-12-21

Outcome: all gates applied; `results/paper1/FROZEN.json` written; decisions with numbers in `results/paper1/decisions.md`. Nothing committed. The confirmatory autopilot (`p1_confirm`) started on its own after FROZEN.json and `scripts/p1_confirm_all.sh` appeared (hub's arrangement); this session did not run the confirm stage (only a 5% `--sample` smoke into the git-ignored smoke dir, deleted).

## Frozen configuration
XGBoost flat 10-class, sqrt class weights, tune6 params, Dirichlet calibration (CAL), R95 on calibrated P(attack), margin band M (FNR<=3%, FPR<=7%, thresholds per run on VAL), tau_type target accuracy 90%, compact feature set S1 (10 features, includes sttl), Arm L ships live_core.

## Surprises / what the data say (dev seeds only, hypotheses)
- Learning curve not flat (A +0.54 pp, B +1.14 pp macro-F1 for 75->100%).
- Dev I3 gate failed: band auto-FPR on A VAL 6.9% vs R95 FPR 4.8%; on A TEST the band's FPR is 22.5% (shift). Conformal coverage fails on A (0.70 vs 0.90 nominal), holds on B.
- Mondrian conformal on 10 classes cannot reach 90% singleton coverage (max 77%/88%).
- Dev ladder hints (`tables/dev_holm_family.csv`, unadjusted-looking, 3 seeds): 10-class backbone has worse FPR@R95 on A TEST than binary XGBoost (+2.5 pp, H1 A fails the margin); calibration improves ECE/NLL on A; band is not better than max-prob selection at equal coverage (H4 fails on both). Headline H1/H4 look unlikely to hold on A; to be tested only by the confirmatory run.
- TTL stress: recall at sttl=31 falls from 95% to 35% (S0) and 17% (S1); S2 immune but 1.8 pp lower macro-F1, so rule gave S1. Brief's "0.3%" not reproduced.

## Fixes and additions
- `src/ids/data.py`: `LIVE_CORE_FEATURES`, `LIVE_FEATURES`, `FEATURE_SETS` (Addendum L); `results/paper1/featuresets/live*.json`.
- `src/ids/export.py` + `tests/test_p1_export.py`: stored-predictions export (04 note 5.1): row_id, y10, p_attack_raw, p_attack_cal, type_proba (calibrated), band_decision, t_lo, t_hi, tau_type, thr_r95, type_top, type_top_conf, type_known. `scripts/p1_export_preds.py` writes `results/paper1/preds/{protocol}_{split}_seed{seed}.npz` and `{protocol}_evasion_{S0,S1,S2}_seed{seed}.npz` (p_attack of attack rows after sttl=31/62/254, key `p_attack_sttl<v>`); tried on dev A seed 100. The raw run npz (engine) already holds raw probabilities, labels, row ids, groups; calibrated fields are derived post-freeze because the calibrator/band are frozen choices (engine left unchanged; backward compatible). Evasion files carry a protocol prefix (contract names omit it).
- `tests/test_p1_engine.py`: frozen-guard test made independent of the real FROZEN.json (monkeypatch RESULTS).
- New scripts: `p1_common.py`, `p1_i1.py`, `p1_i2.py`, `p1_i3.py`, `p1_i3b.py`, `p1_i4_rank.py`, `p1_i4_sets.py`, `p1_i4_eval.py`, `p1_confirm_plan.py`, `p1_confirm_all.sh`, `p1_tables.py`, `p1_tables_all.sh`.

## Needs the hub / not done
- NOT done: V2 held-out-cluster arm (`--inner cluster` k-means step was too slow under load; killed); faithfulness measures (deletion/comprehensiveness/sufficiency/NN-stability), interventional SHAP check; cluster bootstrap over test rows and Wilcoxon column in `p1_tables.py` (column empty); figures; Arm L fidelity gate V1 (needs lab pcaps) so live_core ships by default.
- CatBoost tuned (tune5) had 5 of 6 splits finished at the gate; the sixth (B seed 102) may still be running or finished; outcome is not sensitive (+3.1 pp XGBoost on every pair).
- `p1_confirm_all.sh` uses 3 parallel processes (n_jobs 2). The confirm plan includes S2 fits (needed for evasion arrays) and 5 random-k draws. Tables script tested on dev stage only.
- Dirichlet calibrator hits lbfgs max_iter=500 on some splits (warnings); unchanged.
- FROZEN.json `git_commit` is HEAD (9ffe399...) while src/scripts hold uncommitted Paper 1 work; commit before final paper.
- Design deviation notes: none edited in design_paper1.md. Interpretive choices are dated in decisions.md (tuning order, conformal matched-coverage reading).
