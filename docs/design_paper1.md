# Paper 1 pre-stated design (sections 4 to 8 of the approved decision note)

- **Date written:** 2026-12-20
- **Comes from:** `docs/handoff/02_paper1_design_DECISION.md` (v2 FINAL, approved by the owner in chat on 2026-12-20), sections 4 to 8, copied without changes to rules, thresholds or numbers. Cross-references such as "section 3", "section 7" or "Iteration 3" refer to that note; section 3 (data facts) is not repeated here.
- **Written before any Paper 1 experiment run**
- Nothing below contains results. The time estimates in section 7 are the assumed ones; measured times are in `docs/handoff/02_paper1_timing_NOTES.md` and `results/paper1/timing_probe.json`, and do not change the design.
- Later changes to this file are deviations: record each one dated in `docs/LOG.md`, never silently. The confirmatory stage of `scripts/p1_fit.py` refuses to run unless `results/paper1/FROZEN.json` records the sha256 of this file and the file is unchanged since its commit.

---

## 4. Sample size policy (Q3)

**Policy: use the full official partition (257,673 rows: 175,341 + 82,332). No subsampling.** Justification the paper can state:

1. Comparability: the base paper and our replication use exactly this partition; changing the sample would break "measured against the replicated baselines". The 2.5M-row full UNSW-NB15 is a different protocol (flow files, different campaign structure; Campos 2026 uses it) and is future work.
2. The binding constraint is rare classes, not compute. Worms (164 unique rows) and Analysis (836) set the per-class precision of every estimate; any subsample shrinks exactly the classes we most want to report. 175k × ~57 columns trains in seconds to minutes on a laptop, so subsampling saves nothing that matters.
3. Learning-curve evidence (a run, not an assertion): train XGBoost on 5, 10, 25, 50, 75 and 100% of FIT (group- and class-stratified, proportional; Protocol B seeds 100–104; Protocol A seeds 100–102), evaluate on VAL. Report macro-F1, recall for Worms/Analysis/Backdoor/Shellcode, ECE, FPR at 95% recall. **Pre-stated reading:** "plateau" means the 75% → 100% gain in macro-F1 is < 0.5 pp and the rare-class recall interval includes 0. If it plateaus, the paper says the full set is not strictly needed for aggregate metrics but is retained for rare classes; if rare-class recall has not plateaued, that is the justification. Either way the full set is used; the curve is what the instructor's "why this sample size" asks for.
4. Test-set size: report row-level bootstrap intervals (cluster bootstrap by feature group) for every per-class number so that the reader sees how few Worms there are.

Inner split used by every stage (computed on the outer training set, group-aware on the 42-feature hash, stratified by `attack_cat`): **FIT 60% / CAL 20% / VAL 20%**. The final model is trained on FIT only (calibrators and band thresholds need clean data; no refit). Cost: the pipeline sees 60% of the training data. To keep the comparison fair, the paired reference is **L0′ = base-paper XGBoost trained on the same FIT**, and the replicated full-data results are shown separately as L0. (A pipeline that wins while seeing less data is a conservative claim; the learning curve says how much that costs.)

---

## 5. Evaluation protocols, seeds and statistics (Q4)

**Outer protocols:** A = official split (test fixed; seeds change only the inner FIT/CAL/VAL split and model randomness, so A intervals measure procedure variability, not test-sampling variability); B = pooled, deduplicated, group-aware 70/30 outer split per seed (existing `ids.data.make_split`). Both always reported; A is the shifted setting, B the exchangeable one.

**Seeds:** development seeds **100–102** (all choices are made here, on VAL only). Confirmatory seeds **0–9**, never used for selection; the test sets are touched only by `p1_confirm` after `results/paper1/FROZEN.json` is written and committed.

**Statistics:**
- Per metric, mean over seeds and 95% t-interval (n = 10, t9). Paired differences on the same seed (same split, same FIT).
- Because A's test never changes, add a paired **cluster bootstrap over test rows** (groups = feature hash, 2,000 resamples) for A; report both intervals; they answer different questions (procedure vs test sampling).
- Robustness check: Wilcoxon signed-rank on the seed-paired differences (min two-sided p = 0.002 at n = 10).
- **Primary confirmatory family** (Holm–Bonferroni across all of it, m = 9): H1 non-inferior multi-class binary detection (A, B); H2 ECE lower after calibration (A, B); H3 NLL lower after calibration (A, B); H4 band lowers auto-decided error at matched coverage (A, B, tested as one combined statement per protocol = 2); H5 compact set non-inferior on macro-F1 vs full (pooled over A, B counted as one = 1). Count after final wording may differ; the rule is fixed: every test in the pre-stated list is in the family, Holm-adjusted p reported next to the interval; everything else is labelled exploratory and unadjusted.
- **What counts as improvement:** the Holm-adjusted interval excludes zero in the favourable direction **and** the interval's near end exceeds a practical margin δ: FPR/auto-decided error 2 pp; macro-F1 1 pp; ECE 0.01 absolute. Detectable but below δ is reported as "small". Non-inferiority claims use margin −1 pp (macro-F1, recall) and −0.005 (AUC), judged on the interval's lower end.
- A model difference whose interval includes zero is "not distinguishable", never a ranking (carried over from `docs/replication_spec.md`).
- Single-seed or dev-seed results are hypotheses and are never cited as findings.

---

## 6. The four iterations (Q2)

Each iteration has its own question, variables, data and output table; each ends with a freeze rule applied mechanically on dev seeds / VAL. Test results appear only in the confirmatory run (§8), cut into per-iteration tables so the paper can present them iteration by iteration. In the paper each iteration is described in §4 (Dataset and Experiments) with "purpose" and "how it differs" in prose.

### Iteration 1: Attack-type classification and backbone
**Question:** what do the base paper's model families do on the 10-class task, which imbalance treatment helps the weak classes, flat or hierarchical, and which backbone carries the rest?
**Variables:** models DT, GNB, MLP, XGBoost, CatBoost (defaults, as replicated) in 10-class form; imbalance on XGBoost: none, sqrt-inverse-frequency class weights, balanced class weights, SMOTE-NC (FIT only; categories handled by SMOTE-NC, never plain SMOTE on one-hot); flat vs hierarchical (binary then type on predicted attacks) on XGBoost; a small random-search tune (12 configs XGBoost, 8 CatBoost, one dev seed, VAL macro-F1) so that "improvement" is not just tuning versus library defaults.
**Freeze rules (pre-stated):** imbalance strategy = highest VAL macro-F1 averaged over dev seeds and both protocols; ties within 0.5 pp resolved toward the simplest (none < sqrt-weights < balanced < SMOTE-NC). Flat unless hierarchical beats flat by ≥ 1 pp macro-F1 *and* does not lower binary AUC. Backbone = higher VAL macro-F1 of tuned XGBoost vs tuned CatBoost; within 0.5 pp the one already exportable to the browser scorer (XGBoost) wins. Report why the winner wins (capacity vs imbalance vs speed) with per-class evidence.
**Outputs:** `i1_multiclass_models.csv` (macro-F1, macro-recall, balanced accuracy, MCC, per-class P/R/F1), `i1_imbalance.csv`, row-normalised confusion matrices, learning-curve tables (§4). Also the replicated binary table (Table 3) refreshed from existing `results/replication/`.

### Iteration 2: Probability quality (calibration) and operating point
**Question:** are the probabilities trustworthy, how far does calibration on clean validation data survive the shift on A, and what is the right operating threshold?
**Variables:** all five models (post-hoc on stored predictions, nearly free); calibrators: none, temperature scaling (Guo et al. 2017), isotonic one-vs-rest renormalised, Dirichlet calibration (Kull et al. 2019) for the 10-class output; for P(attack): none, Platt sigmoid, isotonic. Calibrators fit on CAL only. Operating threshold rule **R95**: smallest FPR on VAL subject to VAL attack recall ≥ 95% (security-first); secondary rule Youden J. Exploratory single arm: label-shift correction by EM prior re-estimation (Saerens et al. 2002) on the unlabelled test features, reported as exploratory because it uses test inputs.
**Metrics:** ECE (15 equal-mass bins, top-label for multi-class and P(attack) for binary), classwise ECE for the 10 types, Brier, NLL, reliability curves, plus the same on TEST for A and B so the VAL → TEST degradation under shift is visible (prototype hint: ECE 0.09 on A for default XGBoost).
**Freeze rule:** calibrator with lowest VAL NLL per backbone (ties within 0.002 → the simpler). Operating rule R95 is fixed in advance; the threshold value itself is learned on VAL.
**Also stated:** because calibration is monotone, the confirmatory comparison "calibrated vs uncalibrated at the same tuned threshold" is expected to show **zero** FPR change; the table shows it anyway so nobody can think we hid it.

### Iteration 3: Review band (selective decision) and honest abstention
**Question:** can the system say "I am not sure" usefully, and does the band's promise survive shift?
**Variables (all post-hoc on stored predictions, so cheap):**
- M: margin band on calibrated P(attack): two thresholds (t_lo, t_hi) chosen on VAL to maximise coverage subject to auto-decided FNR ≤ 3% and auto-decided FPR ≤ 7% (the base paper's own claimed 0.07). If infeasible, the closest feasible pair and the shortfall is reported.
- C: class-conditional (Mondrian) split conformal with the LAC score (Sadinle et al. 2019 / Vovk et al.) on CAL; prediction sets of size ≠ 1 go to review; α ∈ {0.01, 0.05, 0.10}.
- Type decision inside the band: if P(attack) is confident but the top-type probability < τ_type (τ chosen on VAL to give ≥ 90% type accuracy among typed alerts), output "attack, type unknown" rather than review.
- V2 validation arm: VAL built from held-out feature clusters (k-means, 20 clusters, scaled features, whole clusters withheld) instead of random groups, as a shift-aware way to choose t_lo/t_hi; compared against default VAL for how well the chosen thresholds transfer to the A test.
**Metrics (honest abstention evaluation):** coverage; auto-decided FPR/FNR/error; **review rate overall and per attack type and per true class** (a band that dumps all Fuzzers into review is not a win); risk–coverage curve and AURC against three references: random abstention at equal coverage, a max-probability score, and an oracle (upper bound); end-to-end bounds counting review as "alert" and as "pass"; empirical conformal coverage versus nominal on B and on A.
**Freeze rule:** M and C both reported; the *primary* band is M if its auto-decided error at 90% coverage is no worse than C's (CI includes ≤ 0 difference), else C. The band passes the dev gate if on A (dev seeds) auto-decided FPR is ≥ 5 pp below tuned-threshold FPR at recall_auto ≥ 95% and review ≤ 20% of flows; if it fails the paper says so and keeps the band as a documented, measured mechanism.

### Iteration 4: Explanation-guided compact model, per-alert explanations, shortcut robustness
**Question:** do explanations pick features better than chance, can they shrink the model at no cost, are the per-alert explanations faithful, and does the shortcut matter under perturbation?
**Leak-free selection:** importance computed on VAL only (never TEST): mean |SHAP| of the class-probability contributions, aggregated over classes after per-class normalisation, with **TreeSHAP via XGBoost `pred_contribs`** (the same estimator used for serving, so selection and deployment agree; interventional `shap` runs on a 3,000-row subsample as a robustness check). Compute on dev seeds 100–102 and both protocols; **stability selection**: a feature qualifies if it is in the top-k in ≥ 80% of the six (seed × protocol) rankings; correlated groups (|Spearman| > 0.9 on FIT) are collapsed to one representative (the highest mean importance). k = smallest value whose VAL macro-F1 is within 1 pp of the 42-feature model (one-standard-error spirit).
**Arms (same FIT, same seeds):** S0 all 42; S1 SHAP-guided top-k; S2 SHAP-guided top-k with the TTL family (`sttl`, `dttl`, `ct_state_ttl`) removed; S3 random-k, 10 draws per seed (the noise control; random-k that happens to contain `sttl` is also reported); S4 permutation-importance top-k (is SHAP better than the cheap method?).
**Faithfulness and quality of per-alert explanations (on VAL alerts, 3,000 sampled):** (1) deletion curve and AUC: replace the top-m SHAP features by the FIT median/mode background and track the drop in predicted probability, against random-m and least-important-m; faithful if SHAP-top drops faster than random with a CI that excludes zero (deletion AUC; Petsiuk et al. 2018 / Samek et al. 2017 style); (2) comprehensiveness and sufficiency (DeYoung et al. 2020); (3) stability: Spearman of top-10 explanations between seeds and between each alert and its nearest FIT neighbour with the same prediction (Alvarez-Melis & Jaakkola 2018); (4) agreement between SHAP and permutation rankings (Kendall τ) and between path-dependent and interventional SHAP; (5) a **TTL stress test**: shift `sttl` of attack rows to benign-like values (a grid including 31, 62, 254) and report recall for S0, S1, S2 (reproduces or refutes the brief's single-run claim; any single-value result is labelled exploratory). Faithfulness here means faithful to the *model*, not correct about the attack; the paper says so.
**Freeze rule:** final feature set = S2 if its VAL macro-F1 is within 1 pp of S0 and it beats S3 (random-k) by a CI that excludes zero on macro-F1 *or* on the stress-test recall; else S1 if within 1 pp of S0; else S0 (compact set dropped, reported as a negative result). Top-10 feature table = mean |SHAP| of the final model with rank-stability across the six rankings and permutation rank beside it.

---

## 7. Experiment matrix, metrics and compute (Q4, Q6)

### Runs
| Stage | What is fitted | Protocols × seeds | Fits (approx.) |
|---|---|---|---|
| Learning curve | XGB 10-class at 6 fractions | B × 5, A × 3 (seeds 100+) | 48 |
| I1 | DT, GNB, MLP, XGB (4 imbalance + hier.), CatBoost; tuning (12 XGB, 8 CatBoost configs on one seed) | A, B × 100–102 | ≈ 6 × 9 + 20 tune ≈ 75 |
| I2, I3 | none (post-hoc on stored predictions), + 6 extra XGB for V2 validation | | 6 |
| I4 | S1, S2, S4 + 10 random-k per split | A, B × 100–102 | 6 × 13 = 78 |
| Confirmatory | L0′ (binary XGB, 42), L2 (10-class XGB, 42), binary compact, 10-class compact; random-k 5 draws; DT/GNB/MLP/CatBoost 10-class for the model table | A, B × 0–9 | 20 × (4 + 5) + 20 × 4 ≈ 260 |

### Time estimates (assumptions stated; to be replaced by the step-0 timing probe)
Assume 12-core laptop, 175k × ~57 columns: DT 10 s, GNB 1 s, XGBoost binary ≈ 5 s, XGBoost 10-class default ≈ 45 s (tuned deeper ≈ 2 min), CatBoost 10-class ≈ 4 min, MLP ≈ 2 min, SHAP on 5k rows × 10 classes ≈ 2 min.
| Block | Estimate |
|---|---|
| Learning curve | ≈ 40 min |
| I1 (fits + tuning) | ≈ 3–4 h |
| I2, I3 post-hoc, V2 | ≈ 1 h |
| I4 (selection arms, SHAP, faithfulness, stress) | ≈ 2 h |
| Confirmatory (XGBoost-only parts ≈ 3 h; CatBoost 20 × 4 min ≈ 1.4 h; MLP 20 × 2 min ≈ 0.7 h; random-k ≈ 1.2 h) | ≈ 6–7 h |
| **Total** | **≈ 14–16 h of CPU wall-clock**, run as resumable chunks; CatBoost/MLP confirmatory (~2 h) can move to Colab |
RAM is the real limit (≈ 7 GB total, ≈ 2–3 GB free at last check): run at most two jobs at once, `n_jobs ≤ 6`, float32, no SHAP on > 5,000 rows.

### Resumability and archiving (Colab VM lost once)
- Unit of work = one (stage, protocol, seed, model, variant) → one `results/paper1/<stage>/preds/<key>.npz` holding y, class labels, row ids, and float32 probabilities for CAL/VAL/TEST, plus `<key>.json` (config hash, git commit, library versions, wall time). Written to a temp name then atomically renamed; finished keys are skipped on relaunch.
- All post-hoc analysis (calibration, bands, ablation ladder, tables) reads only the stored npz files, never refits; this is what makes the iterations cheap and restartable.
- After every chunk: `tar` + SHA-256 into `results/archive/paper1_<stage>_<date>.tar.gz` (the repo ignores `*.csv`; keep the npz and tar out of git; keep one copy on a second disk or cloud drive). On Colab write directly to Drive, never to the VM disk.
- `results/paper1/MANIFEST.json`: every file, size, SHA-256, producing script and commit.
- The confirmatory stage refuses to start unless `FROZEN.json` exists and its hash equals the committed `docs/design_paper1.md` freeze section.

### Metrics
Binary (derived from the 10-class model and for baselines): accuracy, precision, recall, F1, ROC-AUC, AUPRC, FPR, FNR, **FPR at 95% recall**.
Multi-class: **macro-F1 (primary)**, macro-recall, balanced accuracy, MCC, per-class P/R/F1/support, weighted-F1 (secondary only), row-normalised confusion matrix.
Probability: ECE (equal-mass 15 bins, bootstrap CI), classwise ECE, Brier, NLL, reliability curves.
Selective: coverage, auto-decided FPR/FNR/error, review rate per class, AURC, risk–coverage curve, conformal coverage vs nominal.
Explanation: deletion AUC, comprehensiveness, sufficiency, stability, rank agreement, stress-test recall.

### The cumulative ladder (what gets compared, confirmatory, seeds 0–9, A and B)
| Rung | Meaning |
|---|---|
| L0 | Replicated base-paper model, defaults, full data, threshold 0.5 (existing `results/replication/`, extended to seeds 0–9 on request) |
| L0′ | Same on FIT only (paired reference) |
| L1 | + validation-tuned threshold (R95): the **strong baseline**, standard practice |
| L2 | + 10-class flat model, imbalance strategy and backbone from I1; binary decision from 1 − P(Normal) |
| L3 | + calibration (I2) |
| L4 | + review band (I3) |
| L5 | + compact explanation-guided set (I4) = **full pipeline** |
Leave-one-out ablation from L5 (no band, no calibration, binary instead of multi-class, 42 features) is derived from the same stored predictions apart from the binary and 42-feature fits already in the matrix. Other base-paper models (DT, GNB, MLP, CatBoost) appear in the 10-class model table (C2) and in the calibration table; the full pipeline is built only on the I1 backbone.

---

## 8. Pre-stated hypotheses, decision rules and what failure looks like

| ID | Statement | Rule | If it fails |
|---|---|---|---|
| H1 | 10-class backbone does not harm detection | L2 vs L1: ΔAUC lower end ≥ −0.005 and ΔFPR@R95 upper end ≤ +1 pp (A and B) | Keep a separate binary detector; report |
| H2, H3 | Calibration improves ECE and NLL | L3 vs L2: Δ < 0, Holm-adjusted, ≥ margin 0.01 (ECE) | State that calibration is unnecessary for this backbone (XGBoost is already near calibrated: prototype ECE 0.09 on A) |
| H4 | Band lowers auto-decided error at matched coverage | L4 vs L3 at 90% coverage, both protocols, lower than random-abstention and max-prob references | Report AURC only, no practical claim |
| H5 | Compact set is non-inferior | L5 vs L4 macro-F1 lower end ≥ −1 pp; and beats random-k by CI excluding 0 or has higher stress-test recall | Report compact set as "no better than random"; keep 42 features |
| H6 (exploratory) | Weak-class recall improves with imbalance handling | Fuzzers/Analysis recall vs "none" | Report that weak classes are overlap, not imbalance |
Everything not in H1–H5 is exploratory (unadjusted). A negative result is written up with the same prominence as a positive one (rule carried over from `docs/PLAN.md`).

---

## Addendum L (2026-12-20, before any Paper 1 experiment run): Arm L, the Live-capture model

Source: `docs/handoff/03_live_capture_DECISION.md` section 2.2 (approved by the hub on behalf of the owner, who delegated decisions). Written before the first run, so it is part of the pre-stated design rather than a deviation. Nothing here changes hypotheses H1 to H6, the Holm family, the seeds or the splits.

- `src/ids/data.py` gains `FEATURE_SETS = {"all": ..., "live": LIVE_FEATURES, "live_core": LIVE_CORE_FEATURES}` with the exact lists of section 1.2 of the live-capture note. Nothing else in the pipeline changes (same outer protocols A and B, same FIT/CAL/VAL, same seeds).
- Arm L is trained once the Paper 1 backbone, imbalance rule and calibrator are frozen (end of Iteration 3), using those frozen choices, for `live` and `live_core`, both protocols, the confirmatory seeds. It is two extra configurations of the final model.
- Outputs go to `results/paper1/arm_L_*.csv`: 10-class macro-F1 and per-class recall, P(attack) calibration (ECE, Brier), the R95 threshold, the review band, review rate overall and per class, FPR at 95% recall.
- Arm L is descriptive only: no hypothesis is added to the Holm family H1 to H5 and no Paper 1 headline number depends on it.
- Attack type is shown only if the top-type probability is at least the frozen tau_type; otherwise "attack, type unknown".
- Calibration and band are fitted on UNSW CAL/VAL restricted to the L features. They are not refitted on live data (no labels exist).
- Freeze rule: ship `live_core` (21 features) unless `live` (27) beats it on VAL macro-F1 by at least 1 pp and the live-capture fidelity gate V1 passes for the six extra features (Spearman at least 0.9 against the reference tool on lab pcaps, median relative error at most 15%). Otherwise ship `live_core`.
- Sensitivity arms ("live without `state`", "live plus port-guessed `service`") are reported but never shipped by default.
- Interim: a prototype Live model (binary, same recipe as `light_model.json`, labelled `live-proto`) is used for building the demo; its numbers are never cited. It is replaced by the Arm L export after `results/paper1/FROZEN.json` exists.
