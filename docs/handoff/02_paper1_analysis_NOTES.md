# Paper 1 analysis notes (2026-12-21)

Nothing committed. `results/paper1/confirm/` untouched. All analysis runs after `CONFIRM_DONE` via the queued autopilot job `p1_analysis` (`scripts/p1_analysis_all.sh`, resumable, markers in `results/paper1/.analysis/`, writes `ANALYSIS_DONE`).

## Built
- `src/ids/stats.py`: `holm`, `wilcoxon_p`, `cluster_bootstrap_ratio_diff` (group resampling, paired runs on a fixed test set), `classify` (mechanical verdicts). Tests: `tests/test_p1_analysis.py` (6, incl. deletion-curve faithfulness on a synthetic model).
- `scripts/p1_tables.py`: Wilcoxon column and `lo2` added to the H1-H5 family (Wilcoxon on margin-shifted differences for the non-inferiority rows). Tested on dev seeds only.
- `scripts/p1_verdicts.py` -> `tables/h_verdicts.csv` (dev: `dev_h_verdicts.csv`): verdict per H with Holm p, Wilcoxon p, cluster bootstrap for H1 on A (FPR at the VAL-fixed R95 threshold, L2 - L1), H5 vs random-k and stress recall; H6 exploratory (dev only). Verdict words: supported / small / not distinguishable / worse / harmful / inferior / not shown. Dev smoke (3 seeds): H1_A not shown, H4_A and H4_B "worse" (band no better than max-prob selection); these are dev hypotheses, the confirmatory file decides.
- `scripts/p1_faith.py`: deletion/insertion AUC (SHAP-top vs random vs least-important), comprehensiveness and sufficiency (m=5), nearest-neighbour stability, TTL stress (sttl = 31/62/254) for S0, S1 and S2; columns are encoded features (one-hot columns separate). Tested on dev A seed 100 (VAL, 500 alerts): SHAP-top deletion AUC 0.20 vs random 0.76; stress recall at sttl=31: S0 0.46, S1 0.28, S2 0.95 on that split (single split, exploratory).
- `scripts/p1_i4_rank.py` generalised (stage, seeds, variant, out); `scripts/p1_top10.py` -> `tables/top10_features.csv` and `.tex` (tested on dev rankings).
- `scripts/p1_figures.py` -> `results/paper1/figures/*.pdf|png`: reliability before/after, risk-coverage, per-class recall, confusion, deletion curves, learning curve, FPR under shift. Tested on dev (deletion figure not rendered in the test because no dev deletion table was kept). The dev figures currently in the folder are dev-stage and get overwritten by the confirmatory run.
- `scripts/p1_site_tables.py` + `make_site_data.py` `paper1_blocks` (design note section 13: improved, per_type, calibration, coverage, pipeline). Reads confirmatory tables only; with none present the blocks are null (verified: results.json regenerated with null blocks).
- V2: `ids.inner.cluster_heldout_split` now uses `MiniBatchKMeans` (full KMeans was too slow on the loaded laptop); dated 2026-12-21, applies to the V2 arm only (never run before). `scripts/p1_v2.py` -> `tables/v2_transfer.csv` compares band/R95 learned on cluster-held-out VAL vs random VAL, transferred to TEST. Fits are step `v2_fit` in the analysis script (dev seeds, `--inner cluster`); the fit and `p1_v2.py` were NOT tested end to end.

## Not verified / caveats
- `p1_analysis_all.sh` was not run as a whole; each step was tested on dev data or smoke except `v2_fit`/`v2`, `p1_tables_all.sh` on confirm data, and the confirm-stage paths of `p1_faith.py` and `p1_i4_rank.py` (same code, different stage argument).
- A 5% `--sample` smoke of `p1_faith.py` fails by design (encoder levels differ in a sample, column counts no longer match the stored boosters); use full data.
- H1 uses two ΔFPR@R95 definitions: the t-interval row uses FPR at 95% recall chosen on TEST; the bootstrap uses FPR at the VAL-fixed R95 threshold. The note column says so.
- Memory: the machine had ~400 MB free and load ~45 during testing; data preparation needs ~1 GB. The analysis job should only start after the confirmatory fits end (the autopilot dependency does that).
