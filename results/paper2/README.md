# results/paper2: layout and seed policy

Design (pre-stated): `docs/design_paper2.md`. Build notes: `docs/handoff/04_prevention_build_NOTES.md`.

| Path | Content | Status |
|---|---|---|
| `pilot/` | P2-4 pilot on the *current light model* pool, 5 seeds. **NON-CONFIRMATORY**: used only to check generator realism, size the seeds and time the engine. Numbers never go into a paper; no parameter chosen here is carried into development | build step P2-4 |
| `dev/` | development selection on Paper 1 VAL predictions (iterations 1 to 4, design section 7) | not started (P2-5) |
| `FROZEN.json` | frozen policy, hash, evidence table, rubric hash, seeds | not started |
| `confirm/`, `tables/` | confirmatory runs and statistics | not started |

## Seed policy (design section 5.6)

- Development: Paper 1 model seeds 100-102 x scenario seeds 1000-1029 (30 streams per scenario cell), on VAL predictions.
- Confirmatory: Paper 1 model seeds 0-9 x scenario seeds 0-19 (200 streams per cell, per protocol), on TEST predictions, only after `FROZEN.json` exists.
- Pilot: pseudo model seeds 0-4 (the light model is one fitted model; the "model seed" only varies which pool rows are drawn), scenario seeds 0-4. Pilot seeds are disjoint in meaning from both sets above and must not be reused to select anything.
- Every stream is a deterministic function of `(model_seed, scenario_seed, scenario_id)` via `numpy.random.default_rng([...])`; policies see identical streams (common random numbers) except the closed-loop scenario E3.

## Rules

- Safety invariants I1 to I5 are asserted on every simulated stream; one violation fails the run.
- Small CSV/JSON outputs are tracked; large arrays (`*.npz`) are ignored by git.
