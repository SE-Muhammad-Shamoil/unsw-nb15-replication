# Paper 1 timing probe (step 0a), measured 2026-12-20

Source: `results/paper1/timing_probe.json`, produced by `scripts/p1_timing.py`. One run per config (no repeat, so no variance estimate), each in its own process, on Protocol A, dev seed 100, full data, FIT = 105,204 rows x 192 columns (one-hot expanded). Machine: 12 logical CPUs, 7.5 GB RAM (2.4 GB available at start), `n_jobs` = 6, load average about 2.3 at start (other sessions were running). Time = fit plus predict_proba on CAL/VAL/TEST. Peak RAM = max RSS of that process, data preparation included (the prepare-only floor is 980 MB).

| Config (10-class unless noted) | Assumed in section 7 | Measured | Peak RAM |
|---|---|---|---|
| data preparation (inner split + scaling) | not stated | 1.1 s | 980 MB |
| Gaussian NB | 1 s | 1.6 s | 982 MB |
| Decision tree | 10 s | 1.8 s | 983 MB |
| MLP (sklearn defaults, early stopping) | 2 min | 26.9 s | 982 MB |
| XGBoost binary | 5 s | 1.0 s | 984 MB |
| XGBoost default | 45 s | 7.8 s | 979 MB |
| XGBoost + sqrt class weights | n/a | 8.9 s | 982 MB |
| XGBoost + SMOTE-NC (sqrt target) | n/a | 11.9 s | 2,349 MB |
| XGBoost hierarchical (binary + type) | n/a | 7.5 s | 981 MB |
| CatBoost default | 4 min | 133.5 s | 1,067 MB |
| XGBoost tuned: lightest / median / heaviest of the 12 (depth 5, 200 trees / depth 4, 500 / depth 9, 500) | about 2 min | 19.2 / 37.3 / 61.8 s | about 980 MB |
| CatBoost tuned: lightest / median / heaviest of the 8 (depth 4, 300 it / depth 7, 300 / depth 9, 800) | n/a | 17.1 / 51.3 / 310.5 s | 1,044 / 1,080 / 1,339 MB |
| TreeSHAP (`pred_contribs`) on 5,000 rows x 10 classes | 2 min | 1.8 s | 984 MB |

## Updated compute estimate (wall-clock, one job at a time)

| Block | Assumed | Estimated from measurements |
|---|---|---|
| Learning curve (48 fits) | 40 min | 3.6 min |
| I1 (fits + 12 XGB and 8 CatBoost tuning configs) | 3-4 h | 0.76 h |
| I2, I3, V2 | 1 h | 0.9 min (fits only; analysis time not measured) |
| I4 (78 fits + SHAP) | 2 h | 0.17 h (compact fits costed at full width) |
| Confirmatory (260 fits) | 6-7 h | 1.23 h (CatBoost + MLP part 20 x 160 s = 0.9 h) |
| **Total** | **14-16 h** | **about 2.2 h** (json: 2.24 h) |

Assumptions and caveats: linear scaling with FIT rows for the learning curve; tuning blocks use the mean of the three measured tune configs per model (not all 20); Protocol B not probed (it has less data, so estimates are conservative); analysis scripts (bootstrap, calibration fitting, deletion curves on 3,000 alerts) are not included and may add an hour or so; timings come from a lightly loaded machine, and concurrency with other sessions will slow them. RAM is not the constraint at about 1 GB per job (SMOTE-NC 2.3 GB); two jobs fit, but with 2.4 GB free at start do not run more than two.
