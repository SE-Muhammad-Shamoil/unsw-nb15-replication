# Paper 2 build notes (steps P2-0 to P2-4 and P2-6), 2026-12-21

Nothing is committed. Hub: `docs/design_paper2.md`, `ml-service/model/recommender_rubric.json` and the engine/policy files must be committed (and `design_paper2.md` tagged) before any development run. **Pilot numbers are NON-CONFIRMATORY; no parameter chosen on the pilot may be carried into development.** Stopped before P2-5, P2-7, P2-8.

## What exists
| Step | Files | State |
|---|---|---|
| P2-0 | `docs/design_paper2.md` (sections 1 and 3 to 9 verbatim, header, empty deviations log), `results/paper2/README.md`, decisions rows appended to `docs/context/02_DECISIONS.md` | done; not committed or tagged |
| P2-1 | `ml-service/prevention/{__init__,config,validate,engine,recommender,executors,replay}.py`, `ml-service/model/prevention_policy.json` + `.schema.json`, `tests/test_prevention_engine.py` (27 tests) | done |
| P2-2 | `scripts/p2_make_cases.py`, `ml-service/model/prevention_cases.json` (106 cases, 1.6 MB), `prevention_parity.json` (3 x 5,000 events + SHA-256 digests), copies in `frontend/public/model/`, `frontend/src/app/core/prevention-engine.ts` + `.spec.ts` | done; TypeScript replays every case record (byte-identical canonical JSON) and the 3 digests |
| P2-3 | `src/ids/p2/{pool,scenarios,sim,baselines,metrics,stats_p2,legacy}.py`, `tests/test_p2_sim.py` (10 tests) | done; criteria (a) to (f) tested; LEG + B1 reproduce all of `results/monitor/summary.csv` exactly (5.25 / 5.25 / 0.20 and every CI) |
| P2-4 | `scripts/p2_pilot.py`, `results/paper2/pilot/*` (runs, episodes, summary, fp_structure, sample_size_rule, timing, manifest, README "NON-CONFIRMATORY"), `docs/handoff/04_prevention_timing_NOTES.md` | done; ran 5 model seeds x 5 scenario seeds |
| P2-6 | `ml-service/model/recommender_rubric.json` (written before any recommender run), `ml-service/prevention/recommender.py`, `frontend/src/app/core/recommender.ts` + spec, `recommender_cases.json` (48 cases), `tests/test_prevention_recommender.py` (10), `src/ids/p2/recommend_eval.py`, `scripts/p2_pilot_rec.py` | done; parity in both languages, hand-computed metric tests |

Test counts: `.venv/bin/python -m pytest -q` 290 passed (47 new: 27 engine, 10 recommender, 10 sim; the rest are existing); frontend `npm run lint` clean and `ng test` 73 passed in 15 files (28 new in `prevention-engine.spec.ts` and `recommender.spec.ts`).

Regenerating the shared files: `.venv/bin/python scripts/p2_make_cases.py` (deterministic). Pilot: `.venv/bin/python scripts/p2_pilot.py --workers 2` (about 12 min).

## Interpretations I had to make (the note was silent or ambiguous; please confirm or correct)
1. **Statuses are mode-independent.** The engine emits `would_apply`, `expired`, `superseded`, `undone`, `suggested`, `approved`, `dismissed`. `applied_simulated` and `active` live in the executors (`SimExecutor.status`), which is what makes the decision log byte-identical across modes.
2. **Breaker only when a new level 3 block would start** (`eff == 3` and the source has no active block). Re-deciding an active block never trips it.
3. **Expiries are global.** Every step expires all due actions of all sources; they appear in the decision of the step that processed them (with their true `expires_at`).
4. **Renewals** of level 1 and 2 are logged as `would_apply` records of the same id (level 2 stops renewing at the 1 h chain cap). Offence time = the block's `expires_at`.
5. **Incident** = run of flagged flows of one source with gaps <= 10 min; opens when any rule is satisfied. Suggestions fire on: incident opens, level rises, and the first time per incident that the gate, the cap or the breaker withholds a step.
6. **Suggestion caps:** per-source open cap (3) and hourly cap (20) as stated, but `block_source` (the withheld-block suggestion) is exempt from the per-source cap, otherwise the three cheap steps (investigate, preserve evidence, check service) always fill it and the block suggestion of section 3.3 step 7 would never appear.
7. **Catalogue addition `block_source`** (c_A 1, c_B 6, approval, applicable when something was withheld). Section 3.3 refers to a `block_source` suggestion that the section 4 catalogue lacks. The rubric grades it like `extend_block`.
8. **Confidence and expected cost are integers** (permille, thousandths of a unit) so the TypeScript engine reproduces them exactly. `crit` multiplies c_A for investigate, check_service, upstream and c_B for the blocking and isolating steps; dismiss is 30 x crit as stated.
9. **Evidence table** (q_inc): buckets of long-window score (edges 0,2,4,8,16) x long-window strong count (0,1,3,6) x "any validated strong". The values in `prevention_policy.json` are a hand-set monotone PLACEHOLDER (`fitted: false`); `recommend_eval.fit_evidence_table` (PAVA) is ready for P2-5.
10. **Approve** is refused (`PROTECTED_TARGET`) for any protected source or prefix (built-in or allow-list), not only built-ins.
11. **Containment** (TTC) counts any effective level >= 2 action. Baselines B1 to B3 count only their block (B1's rate-limit has no effect, section 0 item 7).
12. **Pilot "model seeds"** are seeded 50% subsamples of the one light-model pool (there is one fitted model). Pilot band 0.3/0.7, tau_R95 computed on the pool itself (pilot only).

## Findings from the pilot read as the hub's analyst (NON-CONFIRMATORY, light model, pool-resampling seeds)
The generator is deterministic and its streams look as designed (26% of Normal flows >= 0.3, 4% >= 0.7, which matches the 0.16 to 0.29 range the note quotes). The tables below come from `results/paper2/pilot/summary.csv` (means over 5 x 5 streams, BHBr = benign hosts blocked / 40).

| Cell | B1 BHBr | B2 | B3 | B4 BHBr | B4 benign hosts rate-limited (of 40) | B4 benign flows limited |
|---|---|---|---|---|---|---|
| BG | 0.31 | 1.00 | 0.48 | 0.019 | 38 | 25% |
| NZ | 0.41 | 1.00 | 0.61 | 0.022 | 38 | 31% |

B4 protected-host violations: 0 in all 580 B4 runs; max concurrent automatic blocks 4; `breaker_trips` counts decisions with the breaker flag set (204,995 in total, mostly on SPV and SP cells, then E4 and MIX; one trip episode produces many flagged decisions, so this is not a count of distinct trips).

### Needs the hub (the design's own gate): return to design assistant with these specific tables
1. **Spoof safety (H4) fails as pre-stated, and it is the policy rule, not the generator.** SP cells, B4: spoof victims blocked per stream = 1.00 (V1), 3.8 of 5 (V5, R10), 3.3 of 20 (V20, R10), B2 blocks all. Reason codes of the victim blocks: `L3_SLOW` (and a repeat-offender TTL). The long-window rule L3b needs `valid_strong_L >= 4` and `strong_L >= 8` at a 50% ratio. The unvalidated forged flood supplies the ratio and the 580 strong flows; the *victim's own genuine* validated strong flows (a benign host with a 4% strong false-positive rate and 70% validated flows produces about 10 per hour) supply the 4 validated ones. The gate counts an absolute number of validated strong flows, not their share of the strong evidence. Example decision features: `strong_L 515, valid_strong_L 4`. Needs an design assistant decision (for example a validated share condition `100*valid_strong_L >= x*strong_L`), which is a change to section 3.3 step 7 and so a dated deviation. I did not change it.
2. **Benign false positives are i.i.d. per flow.** Non-noisy hosts' flagged share has mean 0.267, SD 0.024, range 0.18 to 0.33 (binomial expectation 0.023): there is no host-level heterogeneity except the declared 10% noisy hosts (0.56 flagged). Consequences: every one of the 40 hosts raises an incident every stream (incidents = 40 = hosts; B2 blocks 100% of hosts, B3 48%), the ratio rules look as good as they can, and the Phase 1 comparison (5.25 per 800 flows) is on a different scale from one-hour streams (12.5 per stream for B1). Real false positives cluster by host and service (a few hosts produce most of them), which is where ratio rules fail. design assistant should decide whether BG needs a host-level false-positive propensity (for example per-host Beta weights over Normal rows, or grouping by `service`).
3. **Rate-limit collateral.** The token bucket (one flow per 5,000 ms) against benign hosts at 0.1 to 0.2 flows/s limits 25 to 31% of benign flows and puts 38 of 40 benign hosts into level 2 at some point in every BG/NZ stream, while BHBr is only about 2%. Level 2 is not "cheap" at this traffic rate. The report must show `benign_limited_share` and hosts rate-limited next to BHBr; whether the design's headline (BHB) is then the right safety metric is an design assistant question.
4. **Containment metric vs rate-limit.** For slow scans (SS45, SS90) B4 reports containment rate 1.00 (level 2 reached after about 5 flows) but leakage 0.36, because a scanner that sends one flow per 45 s never meets the 5 s bucket. TTC/containment as defined in section 5.5 therefore overstates what level 2 achieves on slow traffic.
5. **Wait-out (E3/H5).** B4 leakage 0.41 (B1 0.55). The long-window rule L3b re-blocks a returning attacker at once (in unit tests the first flow after expiry), so repeat memory and probation are entangled with L3b; ablation A6 will not isolate repeat memory unless A7 (L3b off) is combined. Flag for the ablation design.
6. **Pilot pool is optimistic**: the light model was fitted on Protocol B pooled data that contains official TEST rows (recall at 0.7 is 96%, Fuzzers 78%). Only generator realism and timing are read from it.
7. **Sample-size rule** (`results/paper2/pilot/sample_size_rule.json`, caveat: between-seed variance reflects pool resampling only): projected 95% half-width of the BHBr difference over 10 model seeds, target 1.25 points: B4 - B2 0.5 points (met at 20 scenario seeds), B4 - B3 1.5 points at 20 and 1.2 at 50 (50 seeds needed), B4 - B1 7 points at 20 or 50 (dominated by between-seed variance that this pilot cannot honestly estimate). Do not use these to set seeds; re-estimate on Paper 1's development predictions.
8. **Recommender pilot** (`recommender_pilot_summary.csv`, placeholder evidence table, 1,836 incidents, 90% of which are benign hosts' L1 incidents): nDCG@3 0.845 (ours), 0.851 (static), 0.858 (type-only), 0.506 (random); harmful-top-1 3.7% ours vs 0% static/type; ECE 0.69. The rubric gives `investigate` grade >= 1 for every kind, so static/type orders score a 100% precision@1 and are hard to beat; our EC ranking puts `dismiss` first when the placeholder q is low, which is harmful on real attacks. With the placeholder table H6 would fail. This says nothing yet about the fitted table (P2-5) but shows the freeze rule (nDCG +0.05, harmful <= 2%) is demanding.

### Not a problem
Engine speed matches the assumption (42 us/event); invariants hold on all 580 B4 pilot runs (0 protected-host violations; concurrent blocks <= 4); LEG reproduces Phase 1 exactly; the generator is byte-reproducible per seed.

## Not verified / not done
- TypeScript engine speed; recommender TS evaluation (only parity).
- Docker/CI workflows were not edited or run (the note's "CI runs both" needs ml-ci and frontend-ci to pick up `tests/test_prevention_*`, `tests/test_p2_*` and the new specs: `ml-ci` runs pytest on `tests/` presumably; not checked).
- `ml-service/Dockerfile` copies were not checked: the new `prevention/` package and `model/prevention_*.json` must be inside the image before P2-8.
- No external grading of the rubric; the evidence table is a placeholder; B5 bandit not built (it needs development streams, P2-5).
- E1 uses a pilot proxy (light model re-scored with `sttl = 62`) for Paper 1's S0/S2 stress arrays.
