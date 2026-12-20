# Paper 1 design: Decision note (v2 FINAL, 2026-12-20; APPROVED by the owner in chat)

**Owner choices (2026-12-20, in chat):** D1 primary = abstaining calibrated detector; D2 target IEEE Access (`ieeeaccess` template; charges and scope still UNVERIFIED, template to be confirmed with Sir); D3 FIT-only final models (60% of train); D4 no NetFlow stretch, single-dataset limitation stated plainly.

Author: design assistant-role research-lead session. Design only; nothing was run, no code or results were changed, nothing committed.
Open owner decisions are marked **[OWNER]**; everything else is a recommendation that becomes the pre-stated design once approved.

---

## 0. Verification of the brief (what I checked, what was wrong)

| Brief claim | Verdict | Evidence |
|---|---|---|
| Official split FPR 0.25–0.29 for all models | OK | `results/replication/summary.csv`: DT 0.252, XGB 0.254, CatBoost 0.261, MLP 0.294 (GNB 0.00005 but recall 0.19, a different failure) |
| Replication 4 of 5 models by accuracy | OK | `results/replication/vs_paper.csv` (GNB 55.6% vs 73%); F1/precision/recall NOT replicated for any model |
| XGB threshold 0.5→0.67: FPR 25.8→16.5, acc 87.4→90.4 (3 seeds) | OK (prototype) | `results/gap_prototypes/g4_threshold.csv`: FPR 0.2587/0.2555/0.2587 → 0.152/0.163/0.180 (mean 0.165); acc 0.8736 → 0.9041; FNR 1.9% → 3.9%. Hurts nothing for DT. Prototype, not a finding |
| Weak classes: Fuzzers 0.68, Analysis 0.60 | OK (prototype) | `g2_rare_categories.csv`: Fuzzers 0.67–0.69, Analysis 0.58–0.625, others 0.975–1.0 (binary XGB recall per category) |
| `sttl` rank 1, removing TTL family costs <1 pp | OK | `docs/gap_candidates.md` G3 table, `results/gap/study1_runs.csv` (rank 1 in all rows) |
| "Setting sttl=31 drops attack recall 97.9% → 0.3%" | **NOT VERIFIABLE** | No result file or script contains it. Treat as folklore until the stress test in Iteration 4 reproduces it |
| Duplicates: 67,601 train, 26,387 test, 940 test rows in train | **WRONG / STALE** | Those come from `docs/LOG.md` (computed on the reduced 36-column parquet, later withdrawn). Recount on the full CSVs: **74,072 train and 28,380 test exact duplicates (features + label)**, 8,245 test rows also in train (matches `frontend/public/data/results.json`; my feature-only count gives 74,301 / 28,386 / 8,541). Pooled label-aware dedup 257,673 → 154,098 is correct. The brief and `docs/PLAN.md` must be corrected |
| Protocol B is "pooled, deduplicated, group-aware 70/30" | OK, with a consequence the brief misses | After dedup the class mix changes sharply (see §3): Generic 58,871 → 7,305, Normal 93,000 → 85,722, Worms 174 → 164. B is not a miniature of A; per-class numbers are not comparable across protocols |

Two methodology defects in the earlier prototypes that this programme must NOT inherit:

1. `scripts/prototype_gaps.py:165` and `scripts/run_gap.py:104` make the validation set with a random row split (`train_test_split`) of a training file in which 42% of rows are exact duplicates. Duplicates of fitted rows leak into validation, so validation looks easier than test, and thresholds chosen on it are biased. All inner splits here must be **group-aware** (the existing feature-hash `group`).
2. Calibration on a random validation block does not see the train→test shift, so the 0.67 threshold "worked" for XGBoost and failed for the Decision Tree. This is exactly why Iteration 3 includes a shift-aware validation arm.

---

## 1. Critique of the proposed pipeline (answers Q1, Q10 in part)

The proposal is a reasonable shopping list, not yet a paper. Problems, bluntly:

1. **Calibration cannot reduce false alarms.** Platt, isotonic and temperature scaling are monotone maps of the score; once a threshold is tuned on the same scale, the decisions are identical. A "calibration lowers FPR" claim is vacuous. Calibration is justified only by probability quality (ECE, Brier, log-loss) and by making the review band mean something (a probability that transfers across models and is shown to the analyst). The FPR drop seen in the prototype (25.8 → 16.5%) is threshold tuning, which is standard practice and also gets worse recall (FNR 1.9 → 3.9%). If the paper presents it as the headline, a reviewer will say so in one line.
2. **No stage improves ranking quality (AUC).** The honest claim is "better operating point, better-behaved probabilities, abstention, and type information", not "better classifier". The paper must say so first, and the baseline ladder must include a **strong baseline** (base-paper model + validation-tuned threshold), so every gain is measured above standard practice.
3. **Two models (binary then multi-class) is redundant.** Use one flat 10-class model; derive P(attack) = 1 − P(Normal). One set of probabilities, one explainer, one thing to deploy, one TypeScript scorer. A hierarchical variant is tested once in Iteration 1 to justify the choice.
4. **Explanation-guided selection first is the wrong order**, and it is the least valuable stage. On 42 features with heavy redundancy and a measured <1 pp cost of dropping the three TTL features, a random subset of size 20 will probably match a SHAP-selected one. The only way it counts as a contribution is against a **random-k control** and a **shortcut stress test**. It goes last (Iteration 4) and is framed as "compact, shortcut-aware model at no accuracy cost" with the random control, not as an accuracy gain.
5. **SMOTE is a hazard for the very thing we add.** It shifts class priors, which damages calibration, and it interpolates one-hot categorical columns. Keep it as a comparator (SMOTE-NC on the FIT split only), alongside class weights; drop focal loss (no clean support in CatBoost/sklearn MLP, adds engineering for no expected gain).
6. **Threats the proposal ignores:** train→test shift on A (68% vs 55% attack rate, FPR stays 0.25 under every cleaning, so shift not leakage), so conformal's exchangeability assumption fails exactly on the headline protocol; Generic collapsing under dedup; rare-class sample sizes (Worms 164 unique rows, Analysis 836); tuning on the test set; single dataset.

**Primary contribution (my recommendation):** an *abstaining, calibrated, type-aware detector evaluated honestly under shift*. The measurable claim: at a validation-chosen operating point, the system auto-decides most flows with a lower false-alarm rate than both the replicated baselines and the tuned-threshold baseline, sends the uncertain ones to review, reports the type with a calibrated confidence, and we show where its guarantees hold (Protocol B) and where they fail (Protocol A). This is also the part Paper 2 consumes (it only acts automatically on confident alerts), and it is the part most robust to the "saturated field" objection because the contribution is the evaluation discipline, not another feature-selection accuracy table.

**[OWNER D1]** Confirm that framing (primary = abstaining calibrated detector; secondary = type classification; tertiary = explanation-guided compact model + shortcut test). Alternative: lead with shortcut-robustness. I advise against it: Sarhan et al. (arXiv:2108.12732) already reported the TTL shortcut, so novelty there is narrow.

---

## 2. Final contribution list (Q1)

C1 (primary). A calibrated, abstaining detector: probabilities that are measured to be reliable, a three-outcome decision (alert / normal / review) with a pre-stated risk-based band, and an honest abstention evaluation (risk–coverage, review burden per class, conformal validity on both protocols), including the finding of where the guarantees break under the official split's shift.
C2. Attack-type classification with an imbalance study and full per-class reporting, with a confusion analysis explaining the weak classes (Fuzzers, Analysis) and an "attack, type unknown" fallback outcome when type confidence is low.
C3. A leak-controlled evaluation procedure for all of the above: group-aware inner splits (FIT / CAL / VAL), development seeds separate from confirmatory seeds, one frozen configuration evaluated once on the test sets. (Supporting, not claimed as novel.)
C4. Explanation-guided compact feature set tested against a random-k control and a TTL stress test, plus per-alert explanations (top contributing features) with measured faithfulness. Framed as "no loss, smaller, shortcut-aware", not as an accuracy gain.

Dropped: separate binary model; focal loss; standalone "threshold tuning" contribution (it is the baseline); PHP/CPU latency claims (Paper 2 and DevOps section).

---

## 3. Data facts the design rests on (recomputed from `dataset/*.csv`)

Official class counts (train / test): Normal 56,000 / 37,000; Generic 40,000 / 18,871; Exploits 33,393 / 11,132; Fuzzers 18,184 / 6,062; DoS 12,264 / 4,089; Reconnaissance 10,491 / 3,496; Analysis 2,000 / 677; Backdoor 1,746 / 583; Shellcode 1,133 / 378; Worms 130 / 44.
Pooled after label-aware dedup (Protocol B pool, 154,098 rows): Normal 85,722; Exploits 25,806; Fuzzers 19,393; Reconnaissance 8,646; Generic 7,305; DoS 4,190; Shellcode 1,453; Analysis 836; Backdoor 583; Worms 164. Expected B test (30%): Worms ≈ 49, Backdoor ≈ 175, Analysis ≈ 250.
Consequences: per-class intervals for Worms are wide whatever we do; Generic is no longer a trivially large class under B; B and A per-class tables are reported separately and never merged.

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

## 9. Reference areas for 30–35 verified references (Q8)

Rule: nothing below is a citation yet. Each item is an area plus candidate anchors **from my memory only, unverified**. execution assistant adds them to `scripts/verify_refs.py`, which fetches each record from Crossref or arXiv; anything that does not resolve is dropped. The Berhili et al. (Computers & Security) record may be cited only as a record (not read in full, per `docs/literature.md`).

| # | Area | Share | Candidate anchors (verify) |
|---|---|---|---|
| 1 | Dataset and base paper | 3 | Moustafa & Slay 2015 (MilCIS) and 2016 (Inf. Sec. J.), already in `verify_refs.py`; Mohale & Obagbuwa 2025 (Front. Comput. Sci. 7:1520741) |
| 2 | UNSW-NB15 critiques, duplicates, TTL shortcut, evaluation practice | 4 | Sarhan et al. arXiv:2108.12732; Campos arXiv:2611.36399; Berhili et al. (record only); Engelen et al. 2021 (CICIDS2017 troubleshooting); Arp et al. 2022 (Dos and Don'ts of ML in security) |
| 3 | Closing the gap: ML-IDS surveys and prior UNSW-NB15 work | 4 | Ahmad et al. 2021 (ETT survey); Kasongo & Sun 2020 (J Big Data, feature selection on UNSW-NB15); Sommer & Paxson 2010; Axelsson (base-rate fallacy) |
| 4 | Explainable AI in IDS | 4 | Marino et al. 2018; Mane & Rao 2021; Warnecke et al. 2020 (explanations for security); one more recent XAI-IDS study found by search |
| 5 | SHAP, TreeSHAP, LIME | 3 | Lundberg & Lee 2017; Lundberg et al. 2020 (Nat. Mach. Intell.); Ribeiro et al. 2016 |
| 6 | Explanation faithfulness and stability | 3 | DeYoung et al. 2020; Alvarez-Melis & Jaakkola 2018; Hooker et al. 2019 or Adebayo et al. 2018 |
| 7 | Gradient-boosted trees vs deep learning on tabular data | 3 | Chen & Guestrin 2016; Prokhorenkova et al. 2018; Grinsztajn et al. 2022 |
| 8 | Class imbalance | 2 | Chawla et al. 2002 (SMOTE); a survey on imbalanced learning (e.g. He & Garcia 2009) |
| 9 | Probability calibration | 4 | Guo et al. 2017; Niculescu-Mizil & Caruana 2005; Zadrozny & Elkan 2002; Kull et al. 2019 |
| 10 | Calibration and uncertainty under shift | 2 | Ovadia et al. 2019; Saerens et al. 2002 (prior-shift EM) |
| 11 | Selective classification and conformal prediction | 4 | Chow 1970 or El-Yaniv & Wiener 2010; Geifman & El-Yaniv 2017; Angelopoulos & Bates (gentle introduction); Sadinle et al. 2019; Tibshirani et al. 2019 (covariate shift) |
| 12 | Feature selection | 2 | Guyon et al. 2002 (RFE); Meinshausen & Bühlmann 2010 (stability selection) |
| 13 | Statistics | 2 | Demšar 2006; Bouthillier et al. 2021 (variance in ML benchmarks); Holm 1979 optional |
| 14 | MLOps and DevOps for ML | 2 | Sculley et al. 2015; Kreuzberger et al. 2023 (IEEE Access) |
Total ≈ 42 candidates, so about 8 can be dropped; target 33. The Related Work table (Table 1) compares 8–10 of the closest studies on: dataset, task (binary/type), calibrated probability, abstention, explanation, protocol (leak control, seeds), reported FPR. Section 1 area 3 + 4 supply most rows. Add a line in the paper that the 2026 items are preprints/recent where applicable.

---

## 10. Target journal and template (Q9) **[OWNER D2]**

I cannot verify live journal facts offline (scope text, article-processing charges, current template). Everything here is **UNVERIFIED** until checked on each journal's site.
Recommended order:
1. **IEEE Access** (open access, broad applied-systems scope, numbered IEEE references, accepts a systems/DevOps section, no hard page limit that would fight the instructor's section word counts). Use IEEE's `ieeeaccess` LaTeX template.
2. **Journal of Information Security and Applications** or **Computers & Security** (Elsevier, `elsarticle`), if the instructor prefers Elsevier; the replication literature sits in Computers & Security, so reviewers will know the evaluation-practice papers.
3. Frontiers in Computer Science (base paper's venue) as a fallback.
Instructor requirement check needed: does Sir specify a template? The roadmap lists "IEEE/Elsevier". The structure in §11 is template-neutral. Student papers should check any APC before choosing.

---

## 11. Paper outline mapped to the instructor's rules (Q10)

Word budgets are per section (check with a script, not by eye). No bullet lists anywhere in the body. Numbers come from `results/paper1/` by script.

| § | Title | Words | Content | Instructor rule met |
|---|---|---|---|---|
| — | Abstract | ~200 | Problem, method, 3 numbers, one limitation | — |
| 1 | Introduction | 800–1000 | Problem (25% false alarms on the official split vs 7% claimed; type unknown; no confidence); gap (no calibrated, abstaining, type-aware evaluation under shift on this base paper); motivation; contributions C1–C4 in prose; **Fig. 1 framework diagram** (data → inner splits → backbone → calibration → band → explanations → serving) | Intro length, gap, contributions, diagram |
| 2 | Related Work | 1200–1800 | Areas 2–6, 9–11; **Table 1** comparison; closing paragraph "how we differ" | Table 1, how we differ |
| 3 | Methodology | ~1500 | Dataset, preprocessing, protocols A/B, FIT/CAL/VAL, models and why each (DT interpretable baseline, GNB probabilistic baseline, MLP neural baseline, XGBoost/CatBoost tabular state of the art), imbalance, calibration (ECE, Brier, NLL, temperature scaling, isotonic, Dirichlet), band (margin, conformal quantile, selective risk), SHAP, faithfulness measures; every formula cited | Paragraphs, cited formulas, justify decisions |
| 4 | Dataset and Experiments | ~1000 | **Sample-size justification with the learning-curve table**; seeds and statistics; the four iterations, each with purpose and how it differs; matrix | Sample size, four iterations |
| 5 | System Architecture, DevOps Pipeline and Reproducibility | ~700 | The serving path of the detector: ml-service (Python), PHP backend, Angular client; Docker Compose; the three GitHub Actions workflows (what each checks); Python↔TypeScript scorer parity (200 outputs within 1e-5, already tested); resumable runs, manifests, hashes, frozen config; measured numbers from the DevOps modules (AWS EC2 deployment, Ansible idempotence) added once measured. Placed **after §4 and before Results** so that Results → Discussion → Limitations → Conclusion run unbroken. Paper 2 gets its own version of this section about the prevention service; describe differently and cross-cite Paper 1 to avoid self-similarity flags | DevOps heading and placement |
| 6 | Results and Model Evaluation | ~1800 | Table 3 (baseline replication, corrected, A/B), Table 4 (10-class models), Table 5 (ladder L0–L5, paired intervals), **Table 6 (top-10 features)**, per-class table, calibration, risk–coverage figure, ablation, faithfulness; why the chosen backbone wins; model-choice justification | Tables 3–5 corrected, top-10 table, why best, justification |
| 7 | Discussion | ~900 | Prose only, **no citations, no subheadings, no bullets**; significance, practical implications (operating point vs ranking, review workload, shift), what the negative results mean | Discussion rules |
| 8 | Limitations and Future Work | ~350 | Shift on A, rare classes, single dataset, live-feature gap (Argus/Zeek counters), conformal under shift, SHAP is model-faithful only; future: cross-dataset (NetFlow versions), temporal splits, Paper 2 | Separate heading |
| 9 | Conclusion | ~300 | Expanded contributions, strong ending | Conclusion |
| — | References | 30–35 | verified by `scripts/verify_refs.py` | References |
Total ≈ 8,800 words.

---

## 12. What would make the paper look weak, and the pre-emption (Q10)

1. **"Your gain is just threshold tuning."** Pre-empt: L1 is a named strong baseline; calibration is not credited with FPR; the paper says up front that AUC does not move.
2. **Single dataset, synthetic testbed, TTL artefacts.** Cannot be fixed inside scope; stated first in Limitations; the TTL stress test shows we know. Optional stretch (not promised): a NetFlow-version dataset check, which also bears on live mode.
3. **Selection on the test set.** Pre-empt: dev seeds vs confirmatory seeds, `FROZEN.json`, group-aware VAL; the prototypes' random validation splits are not reused.
4. **Overclaiming under shift.** Calibration and conformal guarantees are reported failing on A if they fail; V2 shows whether shift-aware validation helps.
5. **Rare-class overinterpretation.** Per-class bootstrap CIs, Worms flagged as unreliable, A and B tables never merged.
6. **Explanation-guided selection no better than random.** Quite likely; the random-k control makes this a reportable result rather than an embarrassment, and the stress test is the real value.
7. **A crowded field (XAI on UNSW-NB15 is saturated).** Pre-empt in Related Work by leading with evaluation discipline and abstention rather than "we add SHAP".
8. **Failed replication of the base paper.** F1 and GNB are not replicated; Table 3 shows this plainly. It strengthens credibility if paired with the corrected 25% FPR finding.
9. **Hyperparameter fairness.** I1's tuning budget is the same for XGBoost and CatBoost and defaults are shown beside tuned.
10. **Two papers recycling text.** Paper 2 cites Paper 1 for detection numbers; no result tables repeated; the DevOps section is written separately per component.

---

## 13. Results to export for the website (`frontend/public/data/results.json`)

Produced by extending `scripts/make_site_data.py` to read only `results/paper1/tables/*.csv` (never typed). Keys follow `frontend/src/app/core/data.service.ts`; extra fields are optional and ignored by the current UI.

| Key | Shape | Source |
|---|---|---|
| `improved` | `[{model, metric, baseline, improved, lo, hi, retracted?}]` | Table 5: rows for false-alarm rate (official split, L0 baseline vs L5 auto-decided), false-alarm rate (resampled split), macro-F1 (baseline 10-class XGBoost default vs pipeline), ECE, recall on weak classes (Fuzzers, Analysis). `lo`/`hi` = 95% interval of the improved value over seeds 0–9. Put the protocol in the `metric` string (the current type has no protocol field); suggest adding an optional `protocol` field in the UI |
| `per_type` | `[{type, precision, recall, f1}]` | Per-class table of L5, one protocol per list (A recommended); extra fields `n`, `recall_lo`, `recall_hi`, `review_rate` |
| `calibration` | `{ece, points:[{confidence, accuracy, n}]}` | Final model, 15 equal-mass bins pooled over seeds, official split test; extra `ece_raw`, `points_raw` for the before/after view |
| `coverage` | `{points:[{coverage, false_alarm}]}` | Margin-band sweep of the final model, `false_alarm` = FPR among auto-decided flows, mean over seeds 0–9, ≥ 20 points from coverage 0.5 to 1.0; extra `conformal` and `random` curves |
| `generated`, `pipeline` | provenance | date, git commit, FROZEN hash |
Also (not in `results.json`): `ml-service/model/` gets a 10-class scorer with per-class probabilities, calibrator parameters, band thresholds, and per-flow top-3 contributions (`pred_contribs`), with golden parity cases, so the Try and Live pages show the same numbers.

---

## 14. Decision note

**Contributions.** C1 (primary) calibrated, abstaining detector evaluated honestly under shift; C2 attack-type classification with imbalance study and per-class reporting; C3 leak-controlled evaluation procedure; C4 explanation-guided compact model with random-k control, shortcut stress test, measured per-alert faithfulness.
**Iterations.** I1 type classification and backbone; I2 probability quality and operating point; I3 review band and abstention; I4 explanation-guided compact model and shortcut robustness; final confirmatory run on frozen config.
**Data.** Full official partition; no subsample; learning curve as evidence; FIT 60 / CAL 20 / VAL 20 group-aware inner split; FIT-only final models.
**Experiment matrix.** Protocols A and B; dev seeds 100–102, confirmatory seeds 0–9; ladder L0–L5 plus leave-one-out; ≈ 260 confirmatory fits; ≈ 14–16 h estimated CPU time, resumable, archived.
**Metrics and rules.** Macro-F1 primary for type; FPR at 95% recall and auto-decided FPR/FNR for detection; ECE, Brier, NLL for probability; risk–coverage and per-class review rate for abstention; deletion AUC and stress-test recall for explanations; Holm over H1–H5; practical margins δ; non-inferiority margins fixed.
**Paper outline.** §11 table; DevOps section is §5, between Experiments and Results.
**Reference areas.** §9, 14 areas, ≈ 33 verified.
**Journal.** IEEE Access first choice (UNVERIFIED), Elsevier second; owner and instructor to confirm.
**Top risks.** §12.

### Ordered build plan for execution assistant sessions
Gates marked ▲ require the hub (main chat) to apply a pre-stated rule; escalate to design assistant only if a rule is ambiguous.

0. **Preparation (≈ 2 h).** Timing probe (fit times, RAM) to replace §7 estimates; pin library versions; write `docs/design_paper1.md` from §4–§8 verbatim (pre-stated design); correct the duplicate counts in `docs/PLAN.md`/`LOG.md`. Owner commits this file and tags it before any run.
1. **Library + tests (≈ 4 h).** `src/ids/inner.py` (FIT/CAL/VAL group-stratified split; cluster-held-out split), `calib.py` (temperature, isotonic OvR, Dirichlet, Platt; ECE, Brier, NLL), `selective.py` (margin band, Mondrian LAC conformal, risk–coverage, review rates), `explain.py` (`pred_contribs`, deletion/insertion, comprehensiveness, stability), per-class metrics in `metrics.py`. Tests: no group crosses FIT/CAL/VAL; calibrators monotone; ECE known cases; conformal coverage on synthetic exchangeable data; SMOTE-NC applied to FIT only.
2. **Run engine.** `scripts/p1_fit.py --stage {lc,dev,confirm} --protocol --seed --model --variant`, atomic npz, skip-if-done, manifest, archive helper; smoke test on 5% data.
3. **Learning curve and I1 dev runs** in the background (≈ 5 h). Report tables; ▲ freeze imbalance, hierarchical/flat, backbone by rule.
4. **I2 and I3 analysis scripts** (post-hoc, ≈ 1–2 h). Report; ▲ freeze calibrator, operating threshold rule, primary band.
5. **I4 dev** (SHAP, arms, faithfulness, stress, ≈ 2–3 h). ▲ freeze feature set. Write `results/paper1/FROZEN.json`; owner commits.
6. **Confirmatory runs** in resumable chunks: A seeds 0–4, A 5–9, B 0–4, B 5–9 (≈ 6–7 h total), archive after each; CatBoost/MLP chunk may go to Colab (Drive output).
7. **Tables, figures, statistics.** `p1_tables.py` (Holm, paired intervals, cluster bootstrap), figures (reliability, risk–coverage, confusion, deletion curves), the §6/§11 tables.
8. **Site export and serving.** Extend `make_site_data.py` for §13; export 10-class scorer with calibrator, band, contributions; parity tests; update `ml-service` and the TypeScript scorer.
9. **Paper drafting** to the owner's section-by-section instructions (separate session); `verify_refs.py` extended and run; word-count script; instructor checklist from `04_PAPER_GUIDELINES.md`.

### Open items for the owner
Decided: D1–D4 (see top). Still open: whether Sir mandates a template other than IEEE Access; the owner's final approval of this note.
