# Hand-off to design assistant: Paper 1 experiment design (detection)

(Paste `docs/context/00_PROJECT_BRIEF.md` and `docs/context/04_PAPER_GUIDELINES.md` above this. The repo is readable at the project folder.)

## The question
Design the full experimental programme for Paper 1: an improved intrusion detector built on Mohale & Obagbuwa (2025) on UNSW-NB15. It must be (a) real work that holds up under questioning, (b) honest, (c) shaped to the instructor's guidelines (four iterations, sample-size justification, Table 1, top-10 features, model-choice justification).

## Proposed pipeline (challenge it, improve it)
1. **Stage 1, explanation-guided feature selection:** SHAP ranking -> compact feature set; drop or down-weight shortcut features (TTL family).
2. **Stage 2, calibrated binary detector:** XGBoost/CatBoost, probability calibration (isotonic/Platt), tuned threshold, an "uncertain / needs review" band (conformal or margin).
3. **Stage 3, attack-type classifier:** 10 classes (Normal + 9 attacks), class weighting vs SMOTE, per-class results.
4. **Stage 4, per-alert explanation:** top contributing features for each alert.
Evaluation: baseline = the base paper's five models, already replicated (5 seeds, protocols A and B). Ablation: each stage on/off; headline metrics = false-alarm rate, macro-F1, recall on weak classes, calibration error (ECE), coverage vs error when abstaining.

## Facts already measured (do not re-derive; verify in `results/` and `docs/gap_candidates.md`)
- Official split: all models show FPR about 0.25-0.29 vs 0.07 claimed in the base paper; the paper's abstract numbers cannot all hold on that split.
- XGBoost threshold 0.5 -> 0.67 (chosen on validation) cut FPR 25.8% -> 16.5%, accuracy 87.4% -> 90.4% (3 seeds, prototype).
- Weak attack classes (Protocol B, XGBoost recall): Fuzzers 0.68, Analysis 0.60; others 0.98-1.00.
- `sttl` ranks first by permutation importance everywhere, but removing the three TTL features costs under 1 pp.
- Probe (single run, hypothesis only): setting `sttl` to 31 on test attack rows drops XGBoost attack recall from 97.9% to 0.3%.
- Protocol A = official split; Protocol B = pooled, exact duplicates removed, group-aware stratified 70/30 split per seed. Duplicates: 67,601 train and 26,387 test exact duplicates; 940 test rows identical to a train row.
- Compute: laptop CPU plus occasional Colab; a Colab VM was lost once, so runs must be resumable and archived.

## Questions for you
1. Is this the right set of contributions for a credible paper? What is missing or redundant? Which single stage is the primary contribution?
2. Define "four iterations" (instructor wants four) as experimental stages with distinct purposes.
3. Sample size: should we use the full 257k rows or a subsample? Give the justification the instructor demands (learning-curve evidence is an option).
4. Statistics: seeds, intervals, paired tests, multiple-comparison handling, what counts as improvement. Pre-stated decision rules.
5. Calibration and the review band: conformal vs margin vs both; how to evaluate abstention honestly; what to do about the train-to-test shift on the official split.
6. Multi-class imbalance: class weights vs SMOTE vs focal loss; which metrics.
7. Explanation-guided selection: SHAP vs permutation; how to avoid selecting on the test set; how to validate that the explanations are faithful.
8. Related work: which 30-35 reference areas must be covered (verify each reference exists; do not invent citations).
9. Target journal and template (IEEE Access, Elsevier, Springer...) for a student paper with a DevOps section.
10. What would make this paper look weak, and how do we pre-empt it?

## Constraints
Repo conventions: pre-stated design committed before runs; deviations logged dated; numbers only from `results/` files; models in `src/ids/`; scripts in `scripts/`. Use the existing leak-free split code.

## What I need back
A **Decision note** with: the final contribution list, the four iterations, the experiment matrix (models x protocols x seeds x variants) with estimated compute, metrics and decision rules, the paper outline mapped to the instructor's guidelines, a reference-area list, risks, and a build order for the assistant (execution assistant) to implement.
