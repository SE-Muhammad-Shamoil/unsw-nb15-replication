# Replication spec (written before any model was trained)

Target paper: Mohale, V. Z., & Obagbuwa, I. C. (2025). *Evaluating machine
learning-based intrusion detection systems with explainable AI: enhancing
transparency and interpretability.* Frontiers in Computer Science, 7, 1520741.
https://doi.org/10.3389/fcomp.2025.1520741 (CC BY).

## What the paper claims (Table 4, checked against the PDF text)

| Model | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Decision Tree | 87% | 0.85 | 0.88 | 0.86 |
| MLP | 85.98% | 0.84 | 0.87 | 0.85 |
| XGBoost | 86.87% | 0.85 | 0.88 | 0.86 |
| Gaussian NB | 73% | 0.70 | 0.75 | 0.72 |
| CatBoost | 87% | 0.86 | 0.88 | 0.87 |

The paper also reports ROC-AUC, FPR and FNR (abstract: best FPR 0.07, FNR 0.12).
Single run; no seeds, intervals or tests reported.

## What the paper leaves unspecified, and the default used here

| Item | Paper says | Default used here | Why |
|---|---|---|---|
| Task | Binary label in Sec. 4.1; "attack types" in Sec. 4.6 | Binary (`label`), attack = positive class | Table 4 metrics are binary-shaped |
| Split | 175,341 train / 82,332 test | Official files as given (Protocol A) | Counts match the official files |
| Duplicates | "Removed" | Not removed in Protocol A | The reported counts equal the raw file sizes, so removal cannot have changed the data |
| SMOTE | Applied (Sec. 3.1) / imbalance ignored (Sec. 4.1) | Not applied in the main run; SMOTE is a later ablation | Contradictory; the simpler reading is kept as main |
| Feature selection | RFE + correlation, final set not given | None in main run; later ablation | The selected set cannot be reproduced |
| Encoding | One-hot / label "as appropriate" | One-hot for `proto`, `service`, `state`, fitted on train, unseen levels ignored | Standard, leak-free |
| Scaling | Min-Max | Min-Max, fitted on train only | As stated |
| `id` column | Not mentioned | Dropped | Row index, not a feature |
| Hyperparameters | Not given | Library defaults (listed in `src/ids/models.py`) | Nothing to copy |
| MLP | Architecture not given | scikit-learn `MLPClassifier`, defaults, early stopping | Nothing to copy |

## Protocols

- **Protocol A (paper protocol).** Train on `training-set`, test on
  `testing-set`. Seeds change only model randomness. This understates
  variance because the split never changes; it is reported as the direct
  replication.
- **Protocol B (resampled, leak-controlled).** Pool both files. Collapse
  exact duplicates (same 42 features and same label) to one row. Group rows
  with identical feature vectors so a group never sits on both sides of a
  split. Stratified 70/30 split of groups, a new split per seed.

## Statistics

- 5 seeds (0–4) per protocol and model; each seed sets both split (Protocol B)
  and model initialisation.
- Report mean and 95% t-interval across seeds for every metric.
- Paired differences between models on the same seed, with a 95% t-interval.
- A difference whose interval includes zero is reported as "not
  distinguishable", not as a ranking.
- Single-seed observations are labelled as hypotheses.

## Success criterion for "replicated"

A model's Protocol A accuracy is called *consistent with the paper* if the
paper's value lies within our 95% interval or within ±1 percentage point of
our mean (the paper's values are rounded to whole percents). Otherwise it is
reported as *not replicated*, with the gap.
