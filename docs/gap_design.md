# Pre-stated design for the main gap study

Written 2026-12-11 BEFORE any main-experiment run. The git commit of this file is the evidence of what was
planned. Changes after seeing results must be added as clearly named, separate "deviation" entries at the bottom.

Data: official UNSW-NB15 partition CSVs (45 columns, 42 features), loaded only through `ids.data`.
Protocols as in `docs/replication_spec.md`: **A** = official train/test; **B** = pooled, exact duplicates removed,
identical-feature rows kept on one side, new stratified 70/30 split per seed.

## Study 1 (primary): does the paper's "sttl is the most important feature" conclusion hold?

Target claim: Mohale & Obagbuwa (2025) name `sttl` the most influential feature and suggest attackers may manipulate TTL values.
Not our claim: that TTL features are a shortcut (Sarhan et al., arXiv:2108.12732, reported that first).

**Questions**
- Q1 (ranking): is `sttl` the top-ranked feature by permutation importance across seeds and models?
- Q2 (necessity): does removing the three TTL features (`sttl`, `dttl`, `ct_state_ttl`) hurt detection more than removing 3 randomly chosen numeric features?

**Conditions** (same split, same seed): `full` (all 42 features); `no_ttl` (drop the three TTL features); `random3` (drop 3 numeric features drawn at random from the 36 non-TTL numeric features).

**Noise control:** `random3`, repeated with fresh draws; the TTL effect is judged against it, not against zero.

**Models and seeds**
- Tier 1: Decision Tree, XGBoost: seeds 0-9, 20 random draws per seed.
- Tier 2: CatBoost, MLP: seeds 0-4, 6 random draws per seed.
- Protocols A and B. On Protocol A the split is fixed, so seeds vary only model randomness (XGBoost is deterministic there; reported as such).
- Library-default hyperparameters (as in the replication), threshold 0.5.

**Metrics:** primary = accuracy; secondary = F1 and false-positive rate (FPR). Permutation importance on a random 8,000-row test sample (3 repeats) for Q1.

**Decision rule**
- Per model and protocol, per seed: `effect_ttl = metric(no_ttl) - metric(full)`; `effect_rand = mean over draws of metric(random3) - metric(full)`; `diff = effect_ttl - effect_rand`.
- Mean of `diff` over seeds with a 95% t-interval. TTL removal "matters more than random removal" only if the interval excludes 0 (accuracy and F1: below 0; FPR: above 0).
- Primary family for multiple comparisons: accuracy over 4 models x 2 protocols = 8 tests, Holm-adjusted p-values reported next to the intervals. Secondary metrics reported unadjusted and labelled exploratory.
- Q1 is descriptive: the share of runs in which `sttl` ranks first, and its median rank.
- Models that are deterministic on Protocol A (XGBoost, Naive-Bayes-like) have zero seed variance there; their Protocol A rows are reported but not interval-tested.
- A single-seed or 3-seed prototype result (results/gap_prototypes) is a hypothesis only and will not be cited as a finding.

**Expected size (prototype hint, hypothesis only):** TTL removal costs under 1 pp accuracy; the prototype showed Decision Tree -0.93 pp vs +0.18 pp for random removal on Protocol A and no difference on Protocol B.

## Study 2 (secondary, with mitigation): is the ~25% false-alarm rate on the official split leakage, duplicates, or shift?

**Test-set variants for models trained on the official training set:** `official`; `no_overlap` (drop test rows whose 42 features appear in training); `dedup_no_overlap` (also drop exact duplicates in train and test).
**Noise control:** random group splits from the pooled, deduplicated data with the same train and test sizes as each variant (Protocol-B-style, new split per seed, 10 seeds).
**Decision rule:** leakage/duplicates explain the false-alarm rate only if FPR on the cleaned official variants falls to within the control's 95% interval; if the cleaned variants stay above the control's interval, the remaining excess is attributed to train-to-test shift (association, not proven cause).
**Models/seeds:** Decision Tree, XGBoost (seeds 0-9), CatBoost, MLP (seeds 0-4).
**Mitigation tested against the standard method:** threshold chosen on a validation split from the training data (maximising recall minus FPR) vs the default 0.5; both evaluated on every variant; reported even if it does not help.

## Limits stated in advance

- Multiple comparisons (Holm for the primary family; the rest exploratory).
- Confounds: attack rate differs across cleaned test variants (55% to 36%), so accuracy and F1 are not comparable across variants; FPR and recall are the comparable quantities. Correlated features may compensate for removed ones. Group size and base rate vary by split.
- One dataset, library-default hyperparameters, binary task only, no per-attack-category analysis.
- Importance by permutation is one explanation method; SHAP not repeated here.
- Deterministic models on Protocol A give no seed variance.
- Compute: if Colab quota runs out, finished runs are reported and the missing ones named in the paper.

## Deviations (append here, dated)

- **2026-12-11, before any main run (D1):** the Study 2 control matches each variant's test *fraction* (not its absolute sizes), because the deduplicated pool (154,098 rows) is smaller than the official training set (175,341 rows), so identical sizes are impossible.
- **2026-12-11, before any main run (D2):** in Study 2 every model is trained on 80% of its training data and the decision threshold is tuned on the other 20%; the default (0.5) and tuned thresholds are evaluated on the same fitted model, so the mitigation comparison is paired. Study 2 numbers therefore differ slightly from the replication baseline, which trains on all of the training data.
- **2026-12-11 (D3):** Study 1 is run for Protocol B first, then Protocol A, per seed. No change to hypotheses, metrics or decision rules.
- **2026-12-11 (D4, before results are analysed):** Colab runs train XGBoost on the T4 GPU (device=cuda, hist). GPU and CPU histogram training can differ numerically, so Study 1/2 XGBoost numbers are not bit-identical to the CPU replication baseline. XGBoost also warns about a device mismatch at prediction time (falls back to DMatrix) which only affects speed. Observed speed-up was small (about 77 s vs 114 s per Study 1 run).
- **2026-12-11 13:32 (D5):** the Colab runtime was recycled by Colab (idle/session limit): the VM and its Tier 1 result files (about 4 seeds of Decision Tree and XGBoost) were lost before they could be archived; no Colab numbers are used. Tier 1 was re-run locally on CPU (Decision Tree, XGBoost, seeds 0-4 first) for Study 1 only. Study 2 and Tier 2 (CatBoost, MLP) are therefore partial. MLP produced no results in time.
