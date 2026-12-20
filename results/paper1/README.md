# results/paper1

Outputs of the Paper 1 programme (design: `docs/design_paper1.md`). Produced by `scripts/p1_fit.py` and the later analysis scripts; numbers in the paper come only from files here.

| Path | Content | In git? |
|---|---|---|
| `<stage>/preds/<key>.npz` | stored probabilities (float32) for CAL/VAL/TEST, labels, row ids, groups. `<stage>` is `lc`, `dev` or `confirm` | **no** (large; archived) |
| `<stage>/preds/<key>.json` | sidecar: config hash, git commit, library versions, times, peak RAM; its existence marks the key done | yes |
| `<stage>/models/*.json` | XGBoost boosters (for `pred_contribs`) | **no** |
| `tables/*.csv`, `FROZEN.json`, `MANIFEST.json`, `timing_probe.json`, `featuresets/*.json` | small result tables and bookkeeping | yes |
| `smoke/` | smoke-test output (`--sample`) | **no** |
| `../archive/paper1_<stage>_<date>.tar.gz` (+ `.sha256`) | archive of a stage after each chunk (`p1_fit.py --archive <stage>`); keep a second copy off this disk | **no** |

Rule: anything that can be regenerated from the npz files or is larger than a few hundred KB stays out of git (`.gitignore`), everything small and needed to audit a number is tracked. `*.csv` is ignored elsewhere in the repo but un-ignored under `results/`.
Key format: `<protocol>_s<seed>_<model>_<variant>[_f<fraction>][_cl]`. Seeds: lc/dev 100-199 (development), confirm 0-9; the confirmatory stage refuses to start without a valid `FROZEN.json`.
