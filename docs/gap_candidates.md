# Candidate gaps: prototype evidence (2026-12-11)

All numbers come from `results/gap_prototypes/*.csv` and `results/replication/*.csv`
(full 42-feature CSVs, Decision Tree + XGBoost, 3 seeds in the prototypes). These are
PROTOTYPES to help choose, not the pre-stated main experiment. Protocol A (official split)
has no data randomness, so XGBoost is deterministic there; seed differences only matter on Protocol B.

## Corrected replication baseline (context; 5 seeds, 50 runs)

- Accuracy on the official split is consistent with the paper's Table 4 (within 1 pp or its interval) for Decision Tree, MLP, XGBoost and CatBoost.
- F1 is NOT replicated for those four: ours is 2.3 to 3.7 pp higher (cause unknown; averaging differences are a guess).
- Gaussian Naive Bayes is NOT replicated with the main setting (55.6% vs 73%). Numeric-only or top-k-feature variants give 74 to 77% on the official split, so preprocessing explains most of the gap (post-hoc; not proof of what the paper did).
- False-positive rate on the official split is 0.25 to 0.29 for all models, versus 0.07 in the paper's abstract. On the official test mix (44.9% normal), the abstract's FPR 0.07 and FNR 0.12 would give about 90.3% accuracy, not the stated 87%. So the paper's numbers cannot all describe the official split. (Arithmetic from the paper's own abstract; reason unknown.)

## G1: leakage and duplicates vs distribution shift

| Official-split variant (DT / XGBoost) | Accuracy | F1 | FPR | Test attack rate |
|---|---|---|---|---|
| Official split | 86.1 / 87.5 | 88.3 / 89.6 | 0.252 / 0.258 | 55.1% |
| Remove test rows whose features appear in train | 85.2 / 86.8 | 86.9 / 88.5 | 0.249 / 0.254 | 51.9% |
| Also remove exact duplicates | 81.7 / 83.1 | 78.4 / 80.4 | 0.242 / 0.246 | 36.1% |
| Resampled, grouped, deduplicated split (Protocol B) | 89.4 / 91.9 | 88.0 / 90.7 | 0.094 / 0.062 | 44.4% |

- **For:** cleaning changes headline accuracy by up to 4 pp and F1 by up to 11 pp, far above seed noise (about 0.1 to 0.2 pp). FPR stays near 0.25 under every cleaning of the official split but drops to 0.06 to 0.09 under a resampled split: the high false-alarm rate looks like train-to-test shift, not leakage.
- **Against:** the cleaned test sets have different attack rates (55% to 36%), so accuracy and F1 are not directly comparable (base-rate confound). Duplicates and shift are already discussed in related work (Campos 2026 preprint, GitHub audits); several sources are not peer reviewed.
- **Cost:** low. **Novelty risk:** medium-high. Cleanest framing: "what causes the 25% false-alarm rate on the official split: leakage, duplicates or shift?", with a random same-size group-split control.

## G2: per-category detection

XGBoost, binary model, recall within each attack category, Protocol B, 3 seeds, vs random same-size attack subsets:

| Category | Test size (mean) | Recall | Noise SD for that size |
|---|---|---|---|
| Fuzzers | 5,853 | 0.68 | 0.003 |
| Analysis | 247 | 0.60 | 0.020 |
| Exploits, DoS, Generic, Reconnaissance, Shellcode | 442 to 7,688 | 0.98 to 1.00 | 0.003 to 0.014 |
| Backdoor | 168 | 1.00 | 0.023 |
| Worms | 48 | 1.00 | 0.045 |

- **For:** Analysis and Fuzzers are far below the overall attack recall (many noise SDs), a real difference.
- **Against:** the weak categories are not the rare ones. Fuzzers is the second largest, so "rare categories are unreliable" is not what the data shows. Worms and Backdoor are perfect but tiny, so their intervals are wide. Campos (2026) already reports that small classes are hard under a campaign-level split.
- **Cost:** low. **Novelty risk:** medium. Would need reframing as "which categories are hard, and is it size or overlap with other categories".

## G3 (narrowed): does the paper's "sttl is most important" conclusion hold?

- Permutation importance: `sttl` ranks first in all 8 model/protocol/seed combinations (Decision Tree and XGBoost, Protocols A and B).
- Effect of removing `sttl`, `dttl`, `ct_state_ttl` vs removing 3 random numeric features (5 draws, mean change in accuracy):

| | Removing TTL features | Removing 3 random features (SD) |
|---|---|---|
| Official split, Decision Tree | -0.93 pp | +0.18 pp (0.19) |
| Official split, XGBoost | -0.40 pp | -0.03 pp (0.15) |
| Resampled split, Decision Tree | -0.09 pp | -0.08 pp (0.18) |
| Resampled split, XGBoost | -0.05 pp | -0.28 pp (0.28) |

- **For:** the paper's ranking claim holds (importance rank 1 everywhere), yet removal costs under 1 pp and on the resampled split is indistinguishable from random removal. So "most important" (ranking) does not mean "needed for detection": other features compensate. This directly tests a claim of the target paper and has a built-in noise control. FPR rises 0.6 to 0.7 pp on the official split.
- **Against:** effects are small, so 3 seeds are not enough: needs at least 10 seeds and 4 model families, and Protocol A has no data randomness. The TTL shortcut itself is already published (Sarhan et al.), so the contribution is only the test of this paper's conclusion. No formal interval yet.
- **Cost:** medium (Colab for many seeds). **Novelty risk:** medium; honest framing available.

## G4: decision threshold and calibration

Threshold chosen on a validation split from train vs the default 0.5, evaluated on the official test (3 seeds):

| Model | Threshold | Accuracy | FPR | FNR | ECE |
|---|---|---|---|---|---|
| XGBoost | 0.5 | 87.4% | 25.8% | 1.9% | 0.091 |
| XGBoost | 0.67 (validation) | 90.4% | 16.5% | 3.9% | 0.091 |
| Decision Tree | 0.5 / 0.62 | 86.3% / 86.4% | 25.3% / 25.0% | 4.3% / 4.3% | 0.136 |

- **For:** one threshold moves XGBoost's false-alarm rate by 9 pp; probabilities are poorly calibrated on the shifted test set.
- **Against:** threshold tuning is standard practice, so it is weak as a "gap"; it does not help the Decision Tree; it is better used as the mitigation test (plan step 11) for G1.
- **Cost:** low. **Novelty risk:** high as a standalone gap.

## Recommendation

1. **Primary: G3 (narrowed)**, because it directly tests a claim of the paper we replicate, has a clean noise control, and the prototype already shows a non-trivial result (ranking and necessity disagree). Run on Colab with 10 seeds and 4 model families.
2. **Secondary / mitigation: G1 + G4 together** as "leakage vs shift", with threshold tuning as the mitigation tested against the standard method.
3. Not recommended alone: G2 (weak categories are not the rare ones, so the original framing fails) and G4 (standard practice).
