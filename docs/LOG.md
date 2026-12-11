# Work log

## 2026-12-11 — setup (design assistant session)

- Identified local data as UNSW-NB15 official partition (175,341 train / 82,332 test, 45 cols).
- Counted duplicates: 67,601 (train), 26,387 (test); 940 test rows identical to a train row incl. label; 1,302 identical on features.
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
