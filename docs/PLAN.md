# Project plan — UNSW-NB15 replication, gap study, demo, Lab 13, paper

Written 2026-12-11 so cheaper sessions can execute it step by step.
**Read the "Rules" section before any step. Tick boxes as you go and add a
dated line to `docs/LOG.md` after each step (what ran, what it produced, what
failed).**

---

## 0. Where things stand (verified on 2026-12-11)

| Item | State |
|---|---|
| Dataset | UNSW-NB15 official partition in project root: `training-set.{csv,parquet}` 175,341 rows, `testing-set.{csv,parquet}` 82,332 rows, 45 columns (id, 42 features, attack_cat, label) |
| Data files (CORRECTED 2026-12-11) | Use the **CSV** files (45 columns). The `*.parquet` files are reduced (36 columns, missing `id` + 8 features incl. the 3 TTL features) and must not be used for the replication |
| Data facts | Train 68.1% attack, test 55.1% attack. 74,072 exact duplicate rows in train, 28,380 in test (42 features + label, ignoring `id`; corrected 2026-12-20, the earlier 67,601 / 26,387 came from the withdrawn 36-column parquet, see `docs/LOG.md`). 8,245 test rows identical to a train row incl. label; 8,541 identical on features. Pooled + label-aware dedup on all 42 features: 257,673 → 154,098 rows, attack rate 44.4% (an earlier 139,280 figure was computed on the reduced parquet and is retracted) |
| Dataset terms | Official UNSW page: free for academic research; commercial use needs authors' agreement; 5 papers must be cited (list in §9). Download host is a UNSW SharePoint folder — **login requirement not verified** |
| Target paper | Mohale & Obagbuwa (2025), Frontiers in Computer Science 7:1520741, DOI 10.3389/fcomp.2025.1520741, CC BY, 181 citations (Semantic Scholar, 2026-12-11). Claims in `docs/replication_spec.md` (Table 4 verified against PDF text) |
| Code written | `src/ids/{data,metrics,stats,models}.py`, `scripts/run_replication.py`, `docs/replication_spec.md` |
| Smoke test | Protocol A and B split + GaussianNB run end-to-end. Protocol B seeds reproducible (same seed → same split) and different across seeds |
| Baseline status | The first 50-run baseline was on the reduced parquet and is RETRACTED (see docs/LOG.md). Re-run on the full CSVs is in progress. No result from the first run may be reported |
| Environment | `.venv` (Python 3.12.15) with numpy, pandas 3.1.2, pyarrow, scipy 1.18.1, scikit-learn 1.10.0, xgboost-cpu 3.4.1, catboost 1.2.10, pytest. Docker 29.10, Compose 5.8, Node 26.13, npm, Chromium at `/usr/bin/chromium`. **No** LaTeX, **no** pandoc, **no** NVIDIA GPU. 12 CPU cores, 7.2 GB RAM (often only ~1.3 GB free) |
| GitHub | `gh` active account switched to **SE-Muhammad-Shamoil** (user-approved). Other accounts exist in `gh` — never use them |
| Lab 13 | Manual: `DevOps_Full_Stack_Lab13_Manual.pdf`. This project **is** the semester project for the Lab 13 exercise (user confirmed). The older `../Flask-Application` repo is separate; do not modify it |

---

## 1. Rules (from the user's brief — apply to every step)

1. Ask the user only when a decision is genuinely theirs. Otherwise state the default, apply it, continue.
2. Check facts before relying on them. Write "I could not verify X" instead of guessing.
3. **Never** enter passwords/tokens, accept terms or rules, or delete things without asking. Ask before: large downloads (> ~100 MB), creating the GitHub repo, making it public, enabling Pages or any repo/cloud setting, the first push.
4. Use only GitHub account **SE-Muhammad-Shamoil**. Before any push: `gh api user --jq .login` must print `SE-Muhammad-Shamoil`.
5. Cheap work locally. Ask before long or heavy jobs (> ~15 min or > ~2 GB RAM). Start long jobs in the background and wait for the notification; do not poll.
6. Do not overclaim. Report what did not replicate. Any single-seed finding is a hypothesis. If a result changes with more seeds, retract it **visibly** (strike-through + dated note in `docs/LOG.md` and in the paper's text if already written).
7. Every number in the paper, README and site comes from a results file via a script. No hand-typed results.
8. Data files (`*.csv`, `*.parquet`) and heavy weights never go into git (already in `.gitignore`).
9. Run Python as `.venv/bin/python`. Untrusted downloads go into their own new directory; run Python that reads them with `-I`.

---

## 2. Target repository layout

```
Research Project/                  (git root, repo: SE-Muhammad-Shamoil/unsw-nb15-replication)
├── src/ids/                       shared: data, metrics, stats, models, export
├── scripts/                       run_replication.py, run_gap_*.py, export_model.py,
│                                  make_figures.py, make_tables.py, build_paper.py, fetch_data.py
├── tests/                         pytest: splits, metrics, stats, golden parity, API
├── results/
│   ├── replication/               one JSON per (protocol, model, seed) + summary CSVs
│   ├── gap/                       one JSON per run + summary CSVs
│   └── colab/                     per-seed outputs copied back from Colab
├── notebooks/colab_train.ipynb    clones repo, fetches data, launches jobs in background
├── backend/                       Flask API (+ Dockerfile, .dockerignore, requirements.txt)
│   └── model/                     light model JSON + golden.json (committed); heavy weights (ignored)
├── frontend/                      Angular app (+ Dockerfile, .dockerignore, nginx.conf)
├── paper/                         paper.md / paper.tex / paper.docx sources, figures/, build/paper.pdf
├── docs/                          PLAN.md, LOG.md, replication_spec.md, gap_design.md,
│                                  literature.md, lab13_report.md
├── compose.yaml                   Lab 13: backend + frontend
├── .github/workflows/             ci.yml, pages.yml
├── requirements.txt               research deps
└── ASSISTANT.md                      handoff rules (short)
```

---

## Phase 1 — Repo bootstrap (cheap, ~15 min)

- [ ] **1.1** `git init -b main` in project root. Add `DevOps_Full_Stack_Lab13_Manual.pdf` to `.gitignore` (course material, not ours to publish).
- [ ] **1.2** Create `docs/LOG.md` with the §0 facts as the first entry.
- [ ] **1.3** Add `tests/test_data.py`:
  - Protocol A sizes are 175,341 / 82,332.
  - Protocol B: no `group` in both train and test; same seed → identical index sets; seeds 0 and 1 differ; attack rates of train/test differ by < 0.5 pp.
  - `metrics.binary_metrics` on a hand-made confusion matrix gives known FPR/FNR.
  - `stats.mean_ci` on `[1,2,3,4,5]` gives mean 3 and half-width `2.776*1.5811/sqrt(5)` ≈ 1.963.
  - Tests that need the data files are skipped (`pytest.mark.skipif`) when files are missing, so CI without data still passes.
- [ ] **1.4** `.venv/bin/python -m pytest -q` passes. Commit: "Bootstrap shared data/metrics module and replication spec".
- [ ] **1.5 STOP — ask user:** create GitHub repo `SE-Muhammad-Shamoil/unsw-nb15-replication`, **public** (needed for free Pages and for Colab to clone without a token). Default name above if user has no preference. After yes:
  `gh repo create SE-Muhammad-Shamoil/unsw-nb15-replication --public --source . --remote origin` then `git push -u origin main`.

---

## Phase 2 — Replication with honest statistics

**Design is fixed in `docs/replication_spec.md`. Do not change defaults after seeing results; if a change is needed, add it as a separately named variant.**

- [ ] **2.1 Light models locally.** Decision Tree, GaussianNB, XGBoost, MLP on Protocols A and B, seeds 0–4:
  `.venv/bin/python scripts/run_replication.py --protocols A B --models decision_tree gaussian_nb xgboost mlp --seeds 0 1 2 3 4`
  Run in background. Expected: a few minutes for DT/GNB/XGB; MLP possibly 5–15 min total. Close memory-heavy apps first (free RAM ~1.3 GB).
- [ ] **2.2 CatBoost.** Try one fit locally first (`--models catboost --seeds 0 --protocols A`) and time it. If < 3 min, run all 10 locally in background. If slower or memory-bound, run in Colab (Phase 4).
- [ ] **2.3 Summarise.** `scripts/run_replication.py --summarise` → `results/replication/{all_runs,summary,paired_differences}.csv`.
- [ ] **2.4 GaussianNB check (pre-stated, because the single-seed hint differs from the paper by ~17 pp).** Add variant `gaussian_nb_std` (StandardScaler instead of Min-Max, numeric features only, no one-hot) and `gaussian_nb_fs` (top-k features by mutual information, k = 10, 20). Report all variants honestly; the main table keeps the pre-stated default.
- [ ] **2.5 Comparison table** `results/replication/vs_paper.csv`: model, paper value, our Protocol A mean [95% CI], verdict per the spec's success criterion ("consistent" / "not replicated (gap = x pp)"), same for F1, precision, recall. Protocol B shown alongside.
- [ ] **2.6 Paired differences.** List which model pairs are distinguishable (CI excludes 0). Anything with CI including 0 is written as "not distinguishable". Paper's 87% vs 86.87% ranking claims get explicitly checked here.
- [ ] **2.7 Optional multiclass (attack_cat) run** for DT and XGBoost only, Protocol A, macro-F1 + per-class recall — only if time allows; label it as an extension, not replication.
- [ ] **2.8** Commit results + `docs/LOG.md` entry. Write `docs/replication_findings.md` (5–10 bullets, every number read from CSV via a tiny script, not typed).

**Done when:** every cell of the paper's Table 4 has a matched cell with mean, CI and verdict.

---

## Phase 3 — Gap: prototype, choose, test properly

### 3.1 Candidate gaps (prototype each cheaply: 3 seeds, DT + XGBoost only, < 10 min each)

| ID | Gap | Cheap prototype | Evidence that would support it | Evidence against |
|---|---|---|---|---|
| **G1** | **Duplicate & split leakage inflate the paper's reported numbers**, and change the model ranking | Same models: official split vs official-split-with-test-rows-seen-in-train-removed vs Protocol B | Accuracy/F1 drop beyond seed noise; ranking flips | Drop within noise; already fully covered in literature (see C&S 2026 paper) |
| **G2** | **Per-attack-category detection is unreliable for rare categories** (Worms n=44 test, Shellcode 378, Backdoor 583, Analysis 677) — aggregate accuracy hides it | Per-category recall with across-seed CIs; compare to a **noise control**: random pseudo-categories of the same sizes drawn from attack rows | Rare-category recall CIs much wider than / different from same-size random groups | Category differences no larger than random-group noise |
| **G3 (narrowed 2026-12-11)** | **Does the target paper's XAI conclusion ("`sttl` is the most important feature") survive removing the TTL features (`sttl`, `dttl`, `ct_state_ttl`)?** The TTL shortcut itself is already published (Sarhan et al., arXiv:2108.12732) and is NOT our claim. We test only the target paper's conclusion, across seeds and model families | (a) Importance stability (permutation importance and SHAP for tree models) across 5 seeds × DT/XGBoost/CatBoost/MLP on Protocols A and B; (b) retrain without the three TTL features and measure accuracy, F1 and FPR changes with paired differences; (c) noise control: remove 3 random features of the same type (numeric) and compare | Importance ranking of `sttl` stable across seeds/models, and removing TTL features changes performance by more than removing 3 random features (CI of paired difference excludes 0) | Removal changes performance no more than random removal; importance rankings unstable across seeds or models |
| **G4** | **Distribution shift between official train (68% attack) and test (55%) makes the 0.5 threshold miscalibrated**; FPR/FNR claims depend on threshold | Calibration curves, Brier score, FPR/FNR at threshold chosen on a train-only validation set vs 0.5 | Threshold transfer changes FPR/FNR beyond noise | No change beyond noise |

- [ ] **3.1a** Write `scripts/prototype_gaps.py`; outputs to `results/gap_prototypes/`.
- [ ] **3.1b** Write `docs/gap_candidates.md`: for each gap, evidence for, evidence against, cost, novelty risk (from a quick search), recommendation.
- [ ] **3.1c STOP — user chooses the gap** (this is genuinely their decision). Default recommendation is the one with the strongest prototype evidence *and* lowest literature overlap. Combining G3 (narrowed) with G1 is allowed if the user wants. G3 must be written up as a test of the target paper's conclusion, never as discovery of the TTL shortcut (see `docs/literature.md`).

### 3.2 Pre-stated design for the chosen gap (write **before** running)

- [ ] `docs/gap_design.md` contains: hypothesis, primary metric, exact conditions, **noise control** (random group splits of the same sizes / random feature drops of the same count / label-permuted null — whichever fits the gap), ≥ 2 model families (at least one tree ensemble and one non-tree: XGBoost + MLP minimum; DT, CatBoost optional), seeds (≥ 5, ≥ 10 if Colab allows), decision rule (CI of paired difference vs control excludes 0), and list of limits (multiple comparisons → report Holm-adjusted p-values alongside CIs; confounds: group size, base rate, duplicate share per category).
- [ ] Commit `gap_design.md` **before** running the main gap experiment (the commit timestamp is the pre-registration evidence).

### 3.3 Run, analyse, report

- [ ] `scripts/run_gap.py` — one JSON per (condition, model, seed); skip existing; same shared split module.
- [ ] Local for light models, Colab for heavy runs (Phase 4).
- [ ] `results/gap/summary.csv`, `results/gap/vs_control.csv`.
- [ ] **Mitigation (step 11 of brief):** if the gap has a natural mitigation (G1: dedup + group split; G2: class weighting / SMOTE on train only; G3: drop TTL features or train on behaviour-only features; G4: threshold tuning on validation / Platt or isotonic calibration), test it vs the standard method on the same seeds. Report honestly if it does not help.

### 3.4 Literature check (step 10)

- [ ] Search (WebSearch, extended mode, several queries in one turn) for the chosen gap + UNSW-NB15; also Semantic Scholar API: `https://api.semanticscholar.org/graph/v1/paper/search?query=...&fields=title,year,venue,abstract,citationCount,openAccessPdf`.
- [ ] Read abstracts or full texts of the 8–15 closest papers (use the `web-fetch` agent; for PDFs extract text with `pdftotext`). Must include:
  - "How evaluation protocol choices inflate intrusion detection accuracy" (Computers & Security, ScienceDirect PII S0167404826003949) — **ScienceDirect returned 403 to automated fetch**; try Semantic Scholar / DOI / author copy; otherwise mark "read partially (abstract only)" or "not read".
  - arXiv 2611.04660 (leakage-free evaluation of residual GCNs, NF-UNSW-NB15-v2).
  - Moustafa & Slay 2015 / 2016 dataset papers.
  - Any paper on TTL/`sttl` artefacts in UNSW-NB15 (if G3).
- [ ] Write `docs/literature.md`: table with columns *paper | venue/year | read level (full / abstract / partial) | what it shows | overlap with our gap*; then three lists: **what exists**, **what is left**, **what we must NOT claim** (e.g., "first to show duplicates in UNSW-NB15" — false).

---

## Phase 4 — Compute on Colab (user's Colab is logged in in the built-in browser)

- [ ] **4.1 Data URL.** Find a public, no-login, no-terms mirror of the two parquet/CSV partition files. Check via API: Hugging Face `https://huggingface.co/api/datasets/<id>` → `gated: false`, license field, file list; verify row counts after download (175,341 / 82,332) and compare SHA-256 with local files. **If no such mirror exists, STOP and ask the user** (options: upload files to Google Drive and mount; attach files to a GitHub Release on the repo — redistribution allowed? check UNSW terms first; do not decide this alone). Put the chosen URL + checksums in `scripts/fetch_data.py`.
- [ ] **4.2 Notebook** `notebooks/colab_train.ipynb`, cells in this order:
  1. **Setup** (idempotent): `!git clone https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication.git repo || (cd repo && git pull)`, `%cd repo`, `!pip install -q -r requirements.txt`, `!python scripts/fetch_data.py` (verifies checksums).
  2. **Launcher** (run once per job): checks no copy is already running, then launches in background with a log and per-seed outputs:
     ```python
     import subprocess, pathlib
     JOB = "gap_main"                       # change per job
     running = subprocess.run(["pgrep", "-f", f"JOB_TAG={JOB}"], capture_output=True, text=True).stdout.strip()
     if running:
         print("already running, not launching:", running)
     else:
         pathlib.Path("logs").mkdir(exist_ok=True)
         subprocess.Popen(f"JOB_TAG={JOB} nohup python scripts/run_gap.py --seeds 0 1 2 3 4 5 6 7 8 9 > logs/{JOB}.log 2>&1 &", shell=True)
         print("launched", JOB)
     ```
     The `JOB_TAG=...` env prefix makes `pgrep -f` match the job command line, not the checking cell.
  3. **Status** (separate cell; safe to re-run; cannot match itself): `!ps -eo pid,etime,args | grep "[J]OB_TAG=" ; tail -n 5 logs/*.log ; ls results/gap | wc -l` (the `[J]` bracket trick stops grep matching its own line).
  4. **Save out**: zip `results/` and download, or `git` commit from Colab is **not** allowed (no tokens in notebooks). Copy back into `results/colab/` locally and commit from the laptop.
- [ ] **4.3 Driving Colab from the built-in browser.** Methods that worked for another session (user-supplied notes, 2026-12-11; not yet tried here): (1) the repo is public, so a cell with `!git clone https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication.git` is the primary method, with no pasting; (2) if a small file must be pasted, set a cell's text through the browser JavaScript tool (`monaco.editor.getModels()[…].setValue(code)`), because typing into Colab's editor auto-indents and auto-closes brackets and corrupts code; print an MD5 per file and compare with the local copy; (3) data: a cell runs `curl` on a public URL (Colab downloads it itself); (4) results back: `from google.colab import files; files.download("results.zip")` saves into the browser's download folder. Did NOT work for that session: serving files from a local web server (blocked by the page's security policy) and base64 blobs (error-prone). Ask the user before the first browser download. Open `https://colab.research.google.com/github/SE-Muhammad-Shamoil/unsw-nb15-replication/blob/main/notebooks/colab_train.ipynb`. Select runtime (CPU is enough for the paper's models; GPU only if a PyTorch model is added). Run Setup, then each Launcher **exactly once**, then only the Status cell. Never re-run launcher cells to "check". If a Colab dialog asks to accept terms or authorise Drive/GitHub, **stop and ask the user** to click it.
- [ ] **4.4 Disconnects/quota.** Keep each job ≤ ~45 min; outputs are per seed so a disconnect loses at most one run. If the runtime disconnects, re-run Setup, then Launcher (it skips finished runs). If quota is exhausted, tell the user immediately and report what finished; the paper must say which seeds/conditions are missing.
- [ ] **4.5** Record in `docs/LOG.md`: runtime type, start/stop times, which runs finished, any disconnects.

---

## Phase 5 — Demo (Flask API + Angular), also satisfies Lab 13 §1–6

### 5.1 Model export and golden outputs

- [ ] Light model for the browser: **logistic regression** or a **small depth-limited decision tree / shallow XGBoost (≤ 50 trees, depth ≤ 4)** trained on Protocol B seed 0. Default: shallow XGBoost (it is one of the paper's families). Export with `scripts/export_model.py` to `backend/model/light_model.json` containing: preprocessing (one-hot vocab per categorical, min/max per numeric, feature order), trees (feature index, threshold, left/right, leaf values), base score, version + training metadata. Target size < 500 KB.
- [ ] `backend/model/golden.json`: 200 rows (stratified across attack_cat, from the **test** side) with raw inputs and the original library's `predict_proba` output.
- [ ] Optional heavy model (CatBoost full) saved to `backend/model/heavy.cbm` — **git-ignored**; the API loads it only if the file exists.

### 5.2 Re-implement scoring and test parity

- [ ] Python scorer `backend/scoring.py` (pure numpy/stdlib, reads JSON). Test `tests/test_golden.py`: max |p_ours − p_golden| < 1e-6 for all 200 rows.
- [ ] TypeScript scorer `frontend/src/app/core/scoring.ts`. Test `frontend/src/app/core/scoring.spec.ts` with the same `golden.json` (copied into `frontend/public/model/` by a build script, or imported) and the same tolerance (use 1e-6; float32 vs float64 differences may require 1e-5 — if so, document why).

### 5.3 Flask API (`backend/app.py`)

- [ ] Endpoints:
  - `GET /health` → `{status, model_version, heavy_available}`
  - `POST /predict` → body: one flow (dict of 42 raw features) or `{"flows": [...]}` (max 500); response: probability, label, engine used, top-5 feature contributions (tree path or SHAP-like for the tree model).
  - `POST /probe` → what-if: one flow + `{feature, values[]}` → probability per value (for the UI slider).
  - `?engine=light|heavy` query param; heavy returns 503 with a clear message if weights are absent.
- [ ] Validation: required keys, numeric types and ranges (≥ 0 where physical), categorical values from known vocab (unknown → allowed but flagged), payload size limit (e.g., 256 KB), JSON errors → 400 with field-level messages.
- [ ] CORS: allow `http://localhost:4200` and the Pages origin `https://se-muhammad-shamoil.github.io`.
- [ ] `tests/test_api.py` (Flask test client): health, valid predict, batch predict, probe, each validation error, heavy-missing 503, CORS header present.
- [ ] `backend/requirements.txt`: Flask 3.1.3, Flask-Cors 6.0.5 (versions from the Lab 13 manual — verify on PyPI), numpy, gunicorn; catboost only in an optional `requirements-heavy.txt`.

### 5.4 Angular app (`frontend/`)

- [ ] Create with Angular CLI 22 (npm reports 22.3.1): `npx -y @angular/cli@22 new frontend --routing --style=css --ssr=false --skip-git` (static site; **no SSR** because GitHub Pages is static — this differs from the manual's SSR choice; note it in the Lab 13 report).
- [ ] Hash routing: `provideRouter(routes, withHashLocation())`.
- [ ] Engines: **local** (default, `scoring.ts` + `model/light_model.json`, works offline after first load) and **server** (calls Flask; base URL configurable in a settings panel, default `http://localhost:5000`). Show which engine produced each answer.
- [ ] Offline: register Angular service worker (`ng add @angular/pwa`) so the light model and data files are cached. Verify by toggling offline in DevTools.
- [ ] Pages:
  1. **Home** — one-sentence summary, the headline replication finding (number from results JSON), 3 animated stat tiles, links.
  2. **Try it** — pick a sample flow (preset chips per attack category from golden rows) or edit fields; probability gauge; top contributions bar list; what-if slider (local `probe` equivalent in TS, server `/probe` when server engine).
  3. **Results** — replication table vs paper with CIs (dot-and-whisker chart), paired-difference chart, gap result vs noise control. Data from `frontend/public/data/*.json` generated by `scripts/make_site_data.py` from `results/`.
  4. **Method** — protocols A/B diagram, dataset facts, limitations, link to paper PDF and repo.
- [ ] Charts: hand-written SVG components (no heavy chart library) so animation and theming stay under control. Follow the `dataviz` skill for colours/marks.
- [ ] Unit tests: scoring parity, a component smoke test per page. `npm test -- --watch=false --browsers=ChromeHeadless` (set `CHROME_BIN=/usr/bin/chromium`).

### 5.5 Design spec — "animated yet minimal, neat and clean, smoothly animated"

Before building, run the `ui-consistency:finding-patterns` → `planning` → `implementing` → `verifying` skills (session hook requires it) and the `frontend-design` + `modern-web-guidance` skills.

- **Layout:** single centered column, max-width 1040px, generous whitespace (8-pt spacing scale: 4, 8, 12, 16, 24, 32, 48, 64, 96). Top bar with wordmark + 4 nav links + theme toggle. No sidebars, no cards-in-cards.
- **Type:** system font stack (`ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`) and `ui-monospace` for numbers — no web-font download, so offline works. Scale: 14 / 16 / 20 / 28 / 40 / 56. Tabular numerals for all metrics.
- **Colour:** tokens on `:root`; neutral greys + **one** accent (e.g., indigo `#4f46e5` light / `#818cf8` dark) + semantic attack (red) / normal (green-teal) used only in data. Dark mode via `prefers-color-scheme` plus a manual toggle (`data-theme`), stored in `localStorage` in try/catch. All text ≥ 4.5:1 contrast.
- **Motion (the "animated" part, kept quiet):**
  - Durations 150–400 ms; easing `cubic-bezier(0.2, 0, 0, 1)` (enter) and `cubic-bezier(0.4, 0, 1, 1)` (exit). Only `transform` and `opacity` animate (GPU-friendly, no layout thrash).
  - Route changes: View Transitions API (`withViewTransitions()` in Angular router) — cross-fade + 8px rise.
  - Scroll reveal: sections fade/rise once on entering viewport (IntersectionObserver or CSS `animation-timeline: view()` with fallback), 40 ms stagger for list items.
  - Numbers count up once (≤ 600 ms) when first visible; CI whiskers draw from the mean outward; bars grow from 0.
  - Probability gauge animates smoothly between predictions (spring-like, ≤ 300 ms); what-if slider updates live (debounced 16 ms).
  - Hover: 1–2 px lift + shadow change on interactive elements; focus ring always visible (2px accent outline, 2px offset).
  - **`prefers-reduced-motion: reduce` → all of the above off** (instant state changes, no count-up, no view transitions).
- **Accessibility:** semantic HTML, every input labelled, keyboard reachable in logical order, skip link, charts have text/table alternatives, target size ≥ 24px.
- **Browser check (built-in browser, `built-in browser tools`):** desktop 1280px, phone 375px, light + dark, no horizontal overflow (`document.documentElement.scrollWidth <= innerWidth`), Tab through every page, reduced-motion emulation, offline reload with local engine. Screenshot each and note issues in `docs/LOG.md`.
- **Content to hide:** if the user asks to hide anything, remove it from source, built output, data JSON and service-worker cache — then grep the deployed site for it.

---

## Phase 6 — Lab 13: Docker, Compose, Git/GitHub, CI (+ CD to Pages)

Lab 13 exercise requirements → where they are satisfied:

| Lab 13 requirement | Where |
|---|---|
| 1. Use existing project; add interface + API | Phase 5 (this project is the semester project) |
| 2. Run locally | `python backend/app.py` + `npx ng serve`; screenshots in `docs/lab13_report.md` |
| 3. Integrate frontend ↔ backend request/response | Try-it page with **server** engine → `POST /predict`; screenshot + network log |
| 4. Dockerfiles + .dockerignore; keep secrets/data/deps out | `backend/Dockerfile`, `frontend/Dockerfile`, both `.dockerignore` (exclude venv, node_modules, dist, .angular, `*.csv`, `*.parquet`, heavy weights, `.git`) |
| 5. Docker Compose, services start and app works | `compose.yaml`; `docker compose up --build -d`; `docker compose ps`; curl `/health`; browser test |
| 6. One root repo, commit, push to GitHub | Phase 1.5 |
| 7. GitHub Actions: checkout + build images on push/PR, plus tests | `ci.yml` job `docker-build` runs `docker compose build`; plus test jobs |
| 8. Verify and report (local run, compose status, repo, CI result, issues fixed) | `docs/lab13_report.md` with screenshots/log excerpts |
| Paper: reproducibility/deployment subsection, state exactly what CI does and does not prove | Paper §"Reproducibility and deployment" |

- [ ] **6.1 `backend/Dockerfile`** — `python:3.11-slim` (manual's version), `pip install --no-cache-dir -r requirements.txt`, copy `app.py`, `scoring.py`, `model/` (light JSON only), non-root user, `EXPOSE 5000`, run with `gunicorn -b 0.0.0.0:5000 app:app`. Healthcheck hitting `/health`.
- [ ] **6.2 `frontend/Dockerfile`** — multi-stage: `node:26-alpine` builds (`npm ci && npx ng build`), then `nginx:alpine` serves `dist/frontend/browser` on port 80 (mapped to host 4200). (Manual uses the dev server; a production build is closer to the deployed Pages site — note the deviation and reason in the report.)
- [ ] **6.3 `compose.yaml`** — services `backend` (5000:5000, healthcheck) and `frontend` (4200:80, `depends_on: backend: condition: service_healthy`). Browser calls `http://localhost:5000` (as the manual explains, `backend` hostname is not resolvable from the browser).
- [ ] **6.4** Local verification: `docker compose up --build -d`, `docker compose ps` (both Up/healthy), `curl localhost:5000/health`, open `http://localhost:4200` in the built-in browser, run a server-engine prediction. Capture outputs into `docs/lab13_report.md`. `docker compose down` afterwards.
- [ ] **6.5 `.github/workflows/ci.yml`** (on push + PR to main):
  - `python-tests`: setup-python 3.12, install `requirements.txt` + backend reqs, `pytest -q` (data-dependent tests skip; golden + API tests run).
  - `frontend`: setup-node 26 (check availability on runner; fall back to 24 and note it), `npm ci`, `npm test` headless, `npx ng build --base-href /unsw-nb15-replication/`, upload Pages artifact.
  - `docker-build`: `docker compose build` (Lab 13 requirement).
- [ ] **6.6 `.github/workflows/pages.yml`** — on push to main only; `needs`/gated on ci jobs (put deploy as a final job in `ci.yml` with `needs: [python-tests, frontend, docker-build]` and `if: github.ref == 'refs/heads/main' && github.event_name == 'push'` — simpler than cross-workflow gating). Uses `actions/configure-pages`, `actions/upload-pages-artifact`, `actions/deploy-pages`; permissions `pages: write`, `id-token: write`.
- [x] **6.7 DONE 2026-12-11 (user authorised):** Pages enabled with build_type=workflow; live URL will be https://se-muhammad-shamoil.github.io/unsw-nb15-replication/ once the first deploy runs. Command used: `gh api -X POST repos/SE-Muhammad-Shamoil/unsw-nb15-replication/pages -f build_type=workflow`.
- [ ] **6.8** Push (check `gh api user --jq .login` first), watch the run with `gh run watch` in background, then verify live: `https://se-muhammad-shamoil.github.io/unsw-nb15-replication/` loads; `.../data/*.json` and `.../model/light_model.json` return 200 with correct content (compare SHA-256 with local); open site in built-in browser and repeat the design checks on the live URL.
- [ ] **6.9** `docs/lab13_report.md`: architecture diagram, tech table with versions actually used, container config, repo URL, CI run URL + result, issues met and fixes, and the "does / does not do" table (CI build success ≠ model accuracy, Pages = static frontend only, Flask is not publicly hosted unless the user later chooses a host).

---

## Phase 7 — Paper (IEEE conference format)

- [ ] **7.1 Numbers by script only.** `scripts/make_tables.py` and `scripts/make_figures.py` read `results/**` and write `paper/generated/*.tex`, `*.md` snippets and `paper/figures/*.svg|pdf|png`. `scripts/build_paper.py` assembles. Add a test that fails if `paper/` contains a percentage or decimal not present in `paper/generated/` (simple regex check on the main text, with an allow-list for years, citations, section numbers).
- [ ] **7.2 Structure:** Abstract · I Introduction · II Related work (from `docs/literature.md`) · III Dataset (facts + duplicate analysis) · IV Replication method (protocols, models, stats) · V Replication results (vs paper; what did not replicate) · VI Gap: design (pre-stated, with commit hash), results vs noise control, mitigation · VII Reproducibility and deployment (Lab 13 subsection: architecture, Docker, Compose, repo, CI workflow, verification evidence, what CI does not prove) · VIII Limitations · IX Ethics (dual-use of IDS models, dataset is synthetic testbed traffic, no personal data) · X Data and code availability (repo URL, commit hash, dataset terms + 5 required citations) · XI What was not done and why · References.
- [ ] **7.3 Build.** No LaTeX locally:
  - Primary: HTML with IEEE two-column CSS (Times-like serif, 10pt, 0.25in column gap, letter paper) → PDF via `chromium --headless --print-to-pdf=paper/build/paper.pdf --no-pdf-header-footer paper/build/paper.html`.
  - Also produce `paper/paper.tex` using `IEEEtran` (compile on Overleaf by the user, or in CI with a TeX action if wanted — ask before adding).
  - Word: `python-docx` (pip, small) generating `paper/build/paper.docx` from the same sources (pandoc is not installed; ask before installing it).
- [ ] **7.4 Inspect** the PDF: render each page to PNG (`pdftoppm -r 80`), look at every page for overlaps, cut-off tables/figures, orphan headings, empty gaps. Fix and rebuild.
- [ ] **7.5 References:** every reference checked against a source (DOI resolves via `https://api.crossref.org/works/<doi>` or arXiv/Semantic Scholar record); store the check result in `paper/references_check.csv`. Nothing marked "to be completed" / "TODO" anywhere (`grep -ri "todo\|to be completed\|tbd" paper/` must be empty).

---

## Phase 8 — Final deliverables and hand-in checklist

- [ ] Repo on GitHub, CI green on main (link to the run).
- [ ] Live demo URL works on phone + desktop, light + dark.
- [ ] `results/` files committed; `docs/literature.md`; `docs/lab13_report.md`; `paper/build/paper.pdf` (+ `.tex`, `.docx`).
- [ ] `docs/FINAL_SUMMARY.md`: **verified** (with how), **not verified** (with why), **did not replicate**, **retracted**, and **check before showing instructor** list, e.g.:
  - dataset licence wording and whether redistribution via the data URL is acceptable;
  - that Lab 13's Node/Angular/Flask versions match what the instructor expects;
  - that the Pages site does not expose anything the user wants hidden;
  - the paper's claims match `docs/literature.md` "must NOT claim" list;
  - any paper read only partially.

---

## 9. Reference facts to reuse

**UNSW-NB15 required citations (from the official page):**
1. N. Moustafa, J. Slay, "UNSW-NB15: a comprehensive data set for network intrusion detection systems (UNSW-NB15 network data set)," MilCIS 2015, IEEE.
2. N. Moustafa, J. Slay, "The evaluation of Network Anomaly Detection Systems: Statistical analysis of the UNSW-NB15 dataset and the comparison with the KDD99 dataset," Information Security Journal: A Global Perspective, 2016.
3. N. Moustafa et al., "Novel geometric area analysis technique for anomaly detection using trapezoidal area estimation on large-scale networks," IEEE Trans. Big Data, 2017.
4. N. Moustafa et al., "Big data analytics for intrusion detection system: statistical decision-making using finite Dirichlet mixture models," Springer, 2017, pp. 127–156.
5. M. Sarhan, S. Layeghy, N. Moustafa, M. Portmann, "NetFlow Datasets for Machine Learning-Based Network Intrusion Detection Systems," BDTA/WiCON 2020 (arXiv:2011.09144).
(Verify DOIs via Crossref in Phase 7.5.)

**Target paper reproducibility gaps (verified from the PDF text):** "duplicates removed" yet counts equal raw sizes; SMOTE stated (§3.1) vs imbalance "ignored" (§4.1); binary vs multiclass ambiguous; 49 vs 39 features; no hyperparameters, MLP architecture, seeds, CIs or code; abstract says XGBoost 87% while Table 4 says 86.87%.

---

## 10. Suggested order and model to use

| Order | Phase | Model | Why |
|---|---|---|---|
| 1 | 1 (bootstrap) | execution assistant | mechanical |
| 2 | 2.1–2.3 (runs) | execution assistant | follow commands |
| 3 | 2.4–2.6 (interpretation) | execution assistant, then **design assistant review** | statistics judgement |
| 4 | 3.1 prototypes | execution assistant | scripted |
| 5 | 3.1c + 3.2 design | **design assistant** | design of the study |
| 6 | 3.3–3.4 + 4 | execution assistant | execution; Colab via browser |
| 7 | 5 + 6 | execution assistant | engineering |
| 8 | 7 paper draft | execution assistant; **design assistant review** of claims vs literature | overclaim risk |
| 9 | 8 final summary | **design assistant** | honesty check |
