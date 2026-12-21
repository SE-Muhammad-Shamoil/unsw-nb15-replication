# Work log

## 2026-12-11 — setup (design assistant session)

- Identified local data as UNSW-NB15 official partition (175,341 train / 82,332 test, 45 cols).
- Counted duplicates: 67,601 (train), 26,387 (test); 940 test rows identical to a train row incl. label; 1,302 identical on features. **[STALE, corrected 2026-12-20: see the correction entry at the end of this file]**
- Chose target paper: Mohale & Obagbuwa 2025, Front. Comput. Sci. 7:1520741 (CC BY, 181 citations on Semantic Scholar). Table 4 verified against PDF text.
- Could not read (HTTP 403): Computers & Security 2026 protocol-inflation paper (PII S0167404826003949); IJCDS 2026 RF-vs-XGBoost paper; UNSWorks record.
- Dataset terms (UNSW research page): free for academic research; commercial use by agreement; 5 citations required. SharePoint download login requirement not verified.
- Switched `gh` active account to SE-Muhammad-Shamoil (user-approved).
- Installed `.venv` (Python 3.12.15): numpy, pandas 3.1.2, pyarrow, scipy 1.18.1, scikit-learn 1.10.0, xgboost-cpu 3.4.1, catboost 1.2.10, pytest (user-approved, ~230 MB).
- Wrote `src/ids/` shared module, `scripts/run_replication.py`, `docs/replication_spec.md`, `docs/PLAN.md`.
- Smoke test: Protocol A and B splits work; Protocol B dedup 257,673 → 139,280 rows, attack rate 42.6%; seed 0 reproducible, seed 1 differs.
- Fixed: Protocol B row hashing was too slow (string join) → `pd.util.hash_pandas_object`; read-only array in shuffle → sorted copy.
- Hypothesis only (1 seed): GaussianNB Protocol A accuracy 0.556 vs paper 73%. Needs 5 seeds + plan step 2.4.
- Baseline (Phase 2.1+) not run yet — user will run it in a execution assistant session.

## 2026-12-11 — literature search (execution assistant session)

- Repo created and pushed: SE-Muhammad-Shamoil/unsw-nb15-replication (public), commit 4dc1f60; 4 tests pass.
- Light-model baseline started in background (log: logs/baseline_light.log).
- Identified the Computers & Security paper via Crossref: doi:10.1016/j.cose.2026.105218 (Berhili, Chaieb, Benabdellah; vol 173, art 105218). Full text still unavailable (403, paywalled); only a secondary summary seen.
- Semantic Scholar API rate-limited (HTTP 429); used Crossref + web search instead.
- Wrote draft docs/literature.md; all non-target papers are SNIPPET/NOT READ level.
- Downloaded and read in full (pdftotext, untrusted-file handling): arXiv:2108.12732 (Sarhan et al., 3.4 MB) and arXiv:2611.36399 (Campos, 265 KB). Findings in docs/literature.md.
- Consequence for gap choice: G3 (TTL shortcut) is already published by Sarhan et al.; only a narrower test of the target paper's sttl conclusion remains. G1 is partly covered by Campos (full 2.5M set, campaign-level splits) but not on the official partition with multi-seed paired differences.
- User decision 2026-12-11: narrow G3 to a test of the target paper's sttl conclusion (TTL shortcut already published by Sarhan et al.). PLAN.md G3 row updated.
- User: cannot obtain the Computers & Security paper (stays SNIPPET level). User authorised enabling GitHub Pages: enabled via API (build_type=workflow) for SE-Muhammad-Shamoil/unsw-nb15-replication; no deploy workflow exists yet.
- User supplied notes on driving Colab from the browser (git clone of a public repo; Monaco setValue for pasted code; curl for data; files.download for results). Recorded in PLAN.md step 4.3.
- Baseline finished: 50 runs (5 models x 2 protocols x 5 seeds). Protocol A accuracy vs paper: DT, XGBoost, CatBoost consistent; MLP -3.1 pp and GaussianNB -17.4 pp not replicated. F1 not replicated for DT/XGB/CatBoost (ours +2 to +3 pp): cause unknown (hypothesis: different averaging; unverified). XGBoost and GaussianNB give identical results on every seed under Protocol A (no randomness), so their zero-width CIs are not precision; paired "distinguishable" flags on Protocol A reflect model randomness only. results/replication/vs_paper.csv written by scripts/make_vs_paper.py.
- Still to do: GaussianNB variants (plan 2.4); check paper FPR/precision consistency with official test mix (hypothesis, unverified).
- Plan 2.4 done (scripts/run_gnb_variants.py -> results/gnb_variants). GaussianNB with the main-table setting (one-hot + MinMax) gets 55.6% on Protocol A. Numeric-only MinMax 70.1%, numeric-only Standard 70.4%, top-20 mutual-information features 72.8% (paper: 73%). So the paper gap is largely explained by preprocessing: the one-hot features hurt Naive Bayes. Caveats: Protocol A is deterministic for NB (1 run); the variants were pre-stated in PLAN 2.4 but only fs20 hits the paper figure, which is a post-hoc match and is not proof of what the paper did; FPR with these settings is 0.49-0.60 vs the paper's reported 0.15, so FPR still does not match. Protocol B (5 seeds): numeric-only Standard 71.7% [71.3, 72.2].
- Gap prototypes (plan 3.1) started: scripts/prototype_gaps.py, log logs/prototype_gaps.log.

## 2026-12-11 — RETRACTION: earlier baseline ran on a reduced dataset

- **What went wrong:** `training-set.parquet` / `testing-set.parquet` have 36 columns; the official CSVs have 45. The parquet files lack `id` and 8 features: `sttl`, `dttl`, `ct_state_ttl`, `ct_srv_src`, `ct_dst_ltm`, `ct_dst_src_ltm`, `ct_src_ltm`, `ct_srv_dst`. All shared columns are identical to the CSV (checked row by row). My loader preferred parquet, so the 50-run baseline, the Naive Bayes variant check and the gap prototypes G1/G2 all ran WITHOUT the TTL features. I only noticed when the G3 prototype crashed looking for `sttl`.
- **Second bug found at the same time:** in Protocol B the `group` id column (a hash of the feature vector) was being passed to the models as a numeric feature. Fixed (`DROP` now excludes it) with a regression test.
- **Retracted (do not cite):** every number in `results/replication_34feat_parquet/`, `results/gnb_variants_34feat_superseded/`, `results/gap_prototypes_34feat_superseded/`, including "Decision Tree/XGBoost/CatBoost accuracy consistent with the paper", "MLP -3.1 pp", "GaussianNB -17.4 pp" and "Naive Bayes reaches 72.8% with the top-20 features", and the earlier Protocol B dedup count (139,280 rows, which was computed on 34 features).
- **Fix:** `src/ids/data.py` now reads the full CSVs and raises an error if a file does not have 45 columns (override only with IDS_ALLOW_REDUCED=1). New tests: 42 features incl. TTL, `group` never a feature. 6 tests pass.
- **Corrected facts:** Protocol B on the full 42 features: 257,673 pooled rows -> 154,098 after exact-duplicate removal; attack rate 44.4%.
- **Re-running:** full baseline (logs/baseline_full.log), then NB variants and gap prototypes G1-G4 on the correct data.
- **Kept on purpose:** the 34-feature runs are a useful labelled "no TTL features" variant for G3, but only as such.
- **For Colab (plan 4.1):** the public mirror must provide all 45 columns. Verify column count and checksums against the local CSVs after download; the parquet copy here must not be used.
- Colab data (plan 4.1): public mirror Mireu-Lab/UNSW-NB15 on Hugging Face is not gated; its test.csv/train.csv are byte-identical in size to our official training-set.csv/testing-set.csv (names swapped). scripts/fetch_data.py downloads and verifies SHA-256 (hashes of local copies). Mirror license tag is gpl-3.0 (mirror-level); dataset terms remain UNSW academic-use. Hash match in Colab still to be confirmed when the notebook runs.
- User asked to use Colab for heavy jobs (CPU too slow).
- Corrected baseline (50 runs) and NB variants and gap prototypes G1-G4 finished locally on the full 42-feature data. Summary in docs/gap_candidates.md. Colab notebook skeleton written (notebooks/colab_train.ipynb), models.py now honours IDS_XGB_DEVICE for GPU XGBoost. Main gap experiment will run on Colab.
- Colab T4 runtime set up; data hashes verified identical to local files. Tier-1 gap job (scripts/run_gap.py --study all --tier 1) launched on Colab (xgboost device cuda). Mistake: launcher guard used pgrep on JOB_TAG which is an env var, not in the command line, so the guard could not see the job and a second copy was started by a re-run; I stopped the duplicate (kill, newer pid). Both copies write the same deterministic result files; no results had been written yet. Fixed guard in notebook (pattern from script args with [x] bracket trick).
- Backend (Flask + pure-Python scorer + exported 50-tree light model + 200 golden rows) built and tested: 18 tests pass; Docker image builds, container healthy, /predict output equals the golden probability. Request limit raised to 1 MB after a test showed 500 flows did not fit in 256 KB. Colab Tier 1: first seed ~8 min for 5 result files; expect about 90 min total.
- Frontend built (Angular 22.2, hash routing, 4 pages, light/dark, quiet motion, offline service worker); 5 frontend tests + 13 backend tests pass. Compose stack verified locally (backend healthy, site calls API, answers equal). CI run 48740857934 green on all four jobs; Pages deployed; live data files match local by SHA-256. docs/lab13_report.md written. Colab Tier 1 at 15/60 result files after ~20 min.
- 13:1x: live monitor (policy.json, monitor.py, /ingest, /events, TS engine, Live page), start.sh, richer animations, README, paper pipeline (scripts/paperlib.py, build_papers.py, verify_refs.py), monitor evaluation (scripts/eval_monitor.py) added. Local Tier 2 slowed by CPU oversubscription (load 28 on 12 cores); MLP process restarted with thread caps. Colab Tier 1 continues.
- 13:32: Colab runtime recycled; Tier 1 Colab results lost (not archived). Tier 1 Study 1 rerun locally on CPU. See gap_design.md D5.
- 13:46 final assembly: Study 1 analysed on finished runs (Decision Tree 6 seeds, XGBoost 5 seeds per split; CatBoost and MLP partial, exploratory). Study 2 not completed (Colab runtime lost). Papers, site data and FINAL_SUMMARY regenerated from results.

## 2026-12-20 — CORRECTION: duplicate counts in PLAN.md, LOG.md and literature.md were stale

- **What was wrong:** the early entry (first lines of this file) and `docs/PLAN.md` (data facts row) gave 67,601 train / 26,387 test exact duplicates, 940 test rows identical to a train row incl. label, 1,302 identical on features. Those were computed on the reduced 36-column parquet, which was withdrawn on 2026-12-11 (see the retraction entry above); the retraction fixed the pooled dedup figure but not these four numbers.
- **Recount on the full official CSVs (45 columns, 42 features), by `ids.data` hashing, 2026-12-20:** train 74,072 exact duplicates (features + label; 74,301 on features only); test 28,380 (28,386 on features only); 8,245 test rows identical to a train row incl. label (8,541 on features only). Pooled label-aware dedup 257,673 -> 154,098 is unchanged and correct. These match section 0 and 3 of `docs/handoff/02_paper1_design_DECISION.md` and `frontend/public/data/results.json`.
- **Edited:** the numbers in `docs/PLAN.md` and `docs/literature.md` replaced with a pointer to this entry; the original line in this file is kept and marked stale (history not rewritten).
- Not yet checked: any paper text or generated summary built before this date may still quote the old figures (`scripts/build_papers.py`, `docs/FINAL_SUMMARY.md`, `paper/`); grep before use.

## 2026-12-21: Paper 1 development stage frozen (no deviation from design_paper1.md)
Gates applied on dev VAL (seeds 100-102); see `results/paper1/decisions.md` and `docs/handoff/02_paper1_dev_NOTES.md`. Interpretive readings (design sections 6 Iteration 1 tuning order and Iteration 3 "at 90% coverage" when conformal cannot reach it) are recorded in decisions.md; V2 arm and faithfulness measures not run.
