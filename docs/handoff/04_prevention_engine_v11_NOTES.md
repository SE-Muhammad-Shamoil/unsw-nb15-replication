# Prevention engine v1.1 (policy-v2.1), steps P2-4b and P2-4d, 2026-12-21

Status: done except the frontend test result (see bottom). Nothing is committed. Steps P2-4b and P2-4d of `04_prevention_pilot_DECISION.md`.

## Interface changes (the simulator imports these)
Python public API (`Engine(cfg, executor)`, `step`, `approve`, `undo`, `dismiss`, `advance`, `level_of`, `block_expiry`, `log_text`, `active_actions`, attributes `incidents`, `suggestions`, `log`, `sug_times`, `srcs`) is **unchanged**. Changes are additive or in config keys:

| Change | Detail |
|---|---|
| Config | `version` = `policy-v2.1`. `l3a.valid_min` and `l3b.valid_min` are **removed** (the schema now rejects them). `l3b.strong_min` 8 -> 4 (validated strong). |
| **Ablation switch (for A3 / A3-v1)** | new optional top-level key **`l3_gate`**: `"validated"` (default, B4), `"off"` (A3: L3a/L3b on all flows, no validated condition), `"v1"` (A3-v1: v1 gate = all-flow counts + absolute validated count). `"v1"` reads optional `l3_gate_v1: {l3a_valid_min: 2, l3b_valid_min: 4}` (defaults shown). **To reproduce the v1 rule exactly the arm must also set `l3b.strong_min = 8`** (v1.1 carries 4). `engine_adapter._v11_gate` can simply return `{"l3_gate": mode}`; there is no `ablation_keys` in the config. |
| Decision `features` | two new integer keys: `N_v` (validated flows in the short window) and `N_vL` (long window). Existing keys unchanged. |
| Reasons | unchanged names. `GATE_UNVALIDATED` now means: the all-flow L3 rule holds, the validated one does not (level 2). |
| Suggestions | new catalogue step **`verify_source`** (c_A 2, c_B 1, no approval), emitted when the gate withheld a block. `block_source` is emitted only when the validated rule passed and the cap or the breaker withheld the block. `verify_source` is NOT exempt from the per-source open cap (pilot decision section 8 row 6), see "Findings". |
| Recommender ctx | new boolean `gate_withheld` (alongside `withheld`, now "validated rule passed, cap/breaker withheld"). `features` inside `inc["rec"]["ctx"]` gain `inc_S`, `inc_strong_pm`, `inc_valid` (D7). |
| Evidence table | key `strong_edges` renamed **`strong_pm_edges`** (permille: 0, 100, 300, 600). New helper `prevention.recommender.evidence_cell(cfg, f) -> (i, j, k)`. **`src/ids/p2/recommend_eval.fit_evidence_table` still reads `strong_edges`, `strong_L`, `valid_strong_L` and must be switched to `evidence_cell`** (not touched by me). `STATIC_ORDER` / `TYPE_ORDER` there do not list `verify_source` (they sort unknown steps last: `pos.get(step, 99)`). |
| Incident dicts | `engine.incidents[i]` gain `peak_S`, `n`, `n_strong`, `n_v`, `n_vs` (D7 counters, seeded with the short window at the opening event). |
| Rubric | only `step_aliases.verify_source = investigate` added (`steps` unchanged, grades and costs untouched). |

## What changed per deviation
- **D1** `engine.py`: per-source validated counters `nv`, `nvL`; L3a/L3b evaluated on `(N_v, Sv)` / `(N_vL, Sv_L)`; `crit_max` over validated strong flows (all-flow value kept only for gate detection); probation unchanged. Gate failure = all-flow rule holds, validated rule does not -> level 2 `GATE_UNVALIDATED`. `l3_gate` modes `off`, `v1` for A3 / A3-v1.
  - **Interpretation I had to add for I9:** a *new* L3 block is decided only on a validated-flow event. An unvalidated event slides the window and can raise a ratio, so the counterfactual stream (without it) would not decide there. Removing this rule makes both I9 tests fail (checked).
  - I4 reworded in code and tests: every automatic L3 is supported by the validated sub-stream rule at its decision time.
  - Not covered by I9 (stated): analyst operations (approve/undo) and anything that is not an off-path forged flow.
- **D2** `verify_source` step; `block_source` only for cap/breaker withholds of a validated-rule pass (`block_withheld = cand[3] and eff < 3`). Before, any cap flag (even for an L2 rule) set `withheld`.
- **D7** incident counters (seeded with the short window at the opening event, then +1 per flow while the incident is current): `peak_S`, strong share permille, validated flag = (validated strong >= 1 and 2*validated strong >= validated flows). Evidence table 5x4x2, values left as the hand-set placeholder (`fitted: false`), key renamed `strong_pm_edges`. "Validated strong share" is read as share of the incident's *validated* flows (the note does not say which denominator).
- **P2-4d** `ml-ci.yml`: explicit step `pytest -q tests/test_prevention_*.py tests/test_p2_*.py` before the full run. `frontend-ci.yml`: explicit `ng test --include` of the two specs before the full run. The Dockerfile needed no change (`COPY . .`, `.dockerignore` excludes only csv, heavy models, tests); `docker build` of `ml-service` succeeded and the image holds `/app/prevention/*.py` and `model/prevention_{policy,policy.schema,cases,parity}.json`, `recommender_{rubric,cases}.json`; `Engine(load_config())` runs inside it (`policy-v2.1`). `act` not installed: workflow commands run locally instead.

## Tests
- Python full suite: **321 passed, 1 xfailed** (before: 290; includes the other session's new tests). Engine tests 35 (was 27): new gate, `valid_min` rejection, validated-only L3, forged-flood (validated / v1 / off), crit over validated flows, D7 incident features, cap behaviour of `verify_source`, I9 property test (1,000 seeds, >300 blocks, >10,000 injected flows) and a probation/repeat-memory I9 test. Recommender tests: D7 table, `verify_source`, alias-only rubric.
- The xfail is `test_rankers_and_fit_table`: `recommend_eval.fit_evidence_table` (simulator session) still uses pre-D7 features.
- Fixtures regenerated by `scripts/p2_make_cases.py`: 112 cases (new: gate_v1_arm, verify_source, spoof_victim_flood (+v1 arm), crit_validated_only, validated_dilution; random cases draw `l3_gate`), 3 parity streams (8 / 0 / 11 blocks), 48 recommender cases.
- Frontend: lint clean on the changed files; new specs: D7 monotone table, `verify_source`, seeded I9 (150 seeds), forged flood. `ng test` result: see the line at the bottom.

## Findings / not verified
- (RESOLVED by D10 below, hub decision) `verify_source` was not exempt from the per-source open cap (decision section 8 row 6), so with the default cap 3 it was starved by investigate / preserve_evidence / check_service opened earlier in the same incident (test `test_verify_source_is_not_exempt_from_the_per_source_cap`). Hub may want to exempt it like `block_source`.
- The new parameter `l3b.strong_min = 4` makes four validated strong flows an hour enough to block when they are the dominant validated evidence; tests that need L3b off now pass `l3b.strong_min = 10**6`.
- Not verified: TypeScript speed; `act`; CI on GitHub; the placeholder evidence-table values were not re-derived for the new features (to be fitted at P2-5).

## Final frontend result
`npm run lint` clean; `npx ng test --no-watch`: **15 files, 76 passed** (was 73; the earlier full run that appeared to hang was a stuck runner that I killed, a rerun finished in 9 s). The two prevention specs alone: 12 passed, including every shared case and the three digests.

## Deviation D10 (hub decision; text for `docs/design_paper2.md`, to be appended verbatim)

> **Deviation D10, 2026-12-21, before any development or confirmatory run**, because the engine tests showed that `verify_source` (D2) was starved by the per-source cap of 3 open suggestions: the three cheap steps (investigate, preserve evidence, check service) are opened at the first flagged flow, so the gate-withhold suggestion never appeared on a spoofed victim. Change: `verify_source` is exempt from the per-source cap of open suggestions, exactly as `block_source` is. The hourly cap (20) and the duplicate rule (one open suggestion per source and step) are unchanged. This supersedes the words "`verify_source` is not exempt" in section 8 row 6 of `docs/handoff/04_prevention_pilot_DECISION.md`.

Implemented in `engine.py` and `prevention-engine.ts` (`step not in (block_source, verify_source)`); test `test_verify_source_is_exempt_from_the_per_source_cap` (spoof victim with the three cheap steps open still gets `verify_source`, no block suggestion) replaces the old starvation test; TypeScript spec "a forged unvalidated flood ..." now uses the default cap. Cases, parity and recommender fixtures regenerated (digests changed; Python and TypeScript agree). Engine tests 35 -> unchanged count, recommender 10. Frontend `ng test` 76 passed, lint clean. Full pytest result: see the last line.

Full pytest after D10: **322 passed, 1 xfailed**.
