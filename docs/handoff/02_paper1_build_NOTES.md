# Paper 1 build notes: steps 0, 1, 2 (2026-12-20)

Nothing committed. No learning-curve, dev or confirmatory run was made (only timing probe and 5% smoke runs; smoke output is git-ignored and was deleted). The approved decision note was not edited.

## Built, file by file
Step 0
- `scripts/p1_timing.py`, `results/paper1/timing_probe.json`, `docs/handoff/02_paper1_timing_NOTES.md`: measured times and RAM; total estimate about 2.2 h instead of 14-16 h.
- `docs/paper1_versions.txt`: `uv pip freeze` of the venv (numpy 2.5.5, pandas 3.1.2, scikit-learn 1.10.0, xgboost-cpu 3.4.1, catboost 1.2.10, imbalanced-learn 0.14.2, Python 3.12.15).
- `docs/design_paper1.md`: sections 4-8 of the note copied verbatim (checked by string containment) plus a header with date, source, "Written before any Paper 1 experiment run".
- Duplicate counts: recounted on the CSVs (train 74,072, test 28,380, 8,245 test rows in train incl. label; feature-only 74,301 / 28,386 / 8,541; pooled dedup 154,098; per-class counts match section 3). Corrected `docs/PLAN.md` and `docs/literature.md` (which had the same stale numbers), marked the old line in `docs/LOG.md` stale and appended a dated correction entry. Not checked: `paper/`, `docs/FINAL_SUMMARY.md`, `scripts/build_papers.py` text (grep showed no hits for the old numbers outside docs/handoff and a results csv).

Step 1 (`src/ids/`)
- `inner.py`: `group_stratified_split` (FIT/CAL/VAL 60/20/20, groups dealt out within the majority attack_cat stratum by row share), `cluster_heldout_split` (V2), `assert_no_group_overlap`.
- `calib.py`: ECE (equal-mass 15 bins; top-label, binary, classwise), Brier, NLL, reliability points; Identity, TemperatureScaler, IsotonicOvR, DirichletCalibrator, PlattScaler, IsotonicBinary.
- `selective.py`: margin band (`fit_margin_band`, `apply_band`, `decision_metrics`, `review_rates`), Mondrian LAC conformal, risk-coverage, AURC with oracle and random references.
- `explain.py`: `pred_contribs`, aggregate importance, per-alert order, deletion/insertion curves and AUC, comprehensiveness, sufficiency, top-k Spearman/Jaccard stability, NN stability, Kendall agreement.
- `metrics.py` (appended): multiclass metrics, per-class table, normalised confusion, R95 threshold, FPR at recall, AUPRC.
- `data.py`: `make_split` refactored into `outer_frames` (returns frames with `group`) plus the same preprocessing; behaviour unchanged (original 23 tests pass).
- `pipeline.py` (new, not in the note's list): `prepare` (outer split, inner split, scaler/encoder fitted on FIT only), SMOTE-NC on FIT only (one-hot blocks collapsed to ordinal for SMOTE-NC, expanded back), class weights, variant grammar, tune spaces, model fitting incl. hierarchical.
Step 2
- `scripts/p1_fit.py`: stages lc/dev/confirm, per-stage seed rules, atomic npz + json sidecar (json last marks done), skip-if-done, stale tmp cleanup, MANIFEST.json, `--archive` (tar.gz + sha256, optional second copy), FROZEN guard for confirm, `--sample` smoke mode.
- `.gitignore` (appended 7 lines) and `results/paper1/README.md`: npz, models, smoke and Paper 1 archives ignored; sidecar json, tables, manifest tracked.
- Tests: `tests/test_p1_lib.py` (22), `tests/test_p1_engine.py` (11). Full suite: see end of report.

## Verified by running
Full pytest passes (see report). Resume: the test kills the engine between tmp write and rename (hook) and relaunches; separately I SIGKILLed a real run after 2 of 5 keys, relaunch fitted the other 3 and skipped 2, no tmp files left. Resumed outputs equal an uninterrupted run (allclose).

## Not verified
Protocol B not run through the engine at full scale (only 5% sample in a test); cluster-held-out split not run on real data; `shap` interventional robustness check not built (shap not installed; not in the step 1 list); Dirichlet calibrator and MLP/CatBoost via the engine only tested through the timing probe / synthetic data; the FROZEN guard was tested only for the refusal path; the archive helper only on a toy dir.

## Questions for the hub
1. `imbalanced-learn` was missing; I installed it in the venv (0.14.2) but did not edit `requirements.txt`. Add `imbalanced-learn>=0.12`?
2. Estimate is about 2.2 h, not 14-16 h. Fits are cheap; the design is unchanged, but the hub may want to use the slack (e.g. more tuning configs) only via a dated deviation.
3. Auto-decided FNR/FPR are defined among auto-decided flows (attacks auto-passed / auto-decided attacks); the note is not explicit. I added `min_coverage=0.05` to the band search because otherwise "send everything to review" trivially satisfies both limits and infeasibility could never occur.
4. FROZEN.json: the note says its hash must equal "the committed `docs/design_paper1.md` freeze section", but the file has no freeze section. I check `design_sha256` of the whole file and that git shows it unmodified. Adding a freeze section later would change the hash, so the freeze content must go in FROZEN.json, not in design_paper1.md.
5. Seeds are enforced per stage (lc/dev 100-199, confirm 0-9); note says dev 100-102 and lc 100-104 only. Range is wider on purpose; say if you want it tight.
6. Hyperparameter search spaces for the 12 XGBoost / 8 CatBoost tune configs are not in the note; I chose them (`pipeline.tune_params`, deterministic by index). Tune is not "one seed on VAL" enforced by code; that is for the step-3 runner.
7. Hierarchical variant composes P(Normal)=1-p_att and P(type)=p_att*P(type|attack); the type model is fitted on FIT attack rows only.
8. Preprocessing (MinMax, one-hot) is fitted on FIT only, not the whole outer train as in `make_split`; the replicated L0 results used the latter (unsupervised, trees unaffected).
9. ECE with many identical confidences depends on tie order in equal-mass bins (stable sort); immaterial for continuous scores.
10. sklearn 1.10 warns that `LogisticRegression(C=...)` is deprecated (removal in 1.14); calib.py still uses `C` to stay compatible with `>=1.5`.
11. The 5% smoke sample uses at least 12 groups per class so Worms exist; FIT split of Worms/Analysis in Protocol A could have very few groups at full scale because Worms rows are heavily duplicated: not inspected.
