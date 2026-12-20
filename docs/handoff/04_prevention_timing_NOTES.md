# Paper 2: timing probe (replaces the assumed numbers of section 12; the approved note is NOT edited)

Measured 2026-12-21 by `scripts/p2_pilot.py` (output `results/paper2/pilot/timing.json`, `timing_runs.csv`). **NON-CONFIRMATORY pilot context**, light-model pool, 24 scenario cells x 5 pilot model seeds x 5 scenario seeds x policies B0, B1, B1b, B2, B3, B4 = 3,480 stream-runs. Measured while another session was running Paper 1 on the same CPU (load average 15 to 19 on 12 cores); this session used at most 2 processes. Expect the numbers to be pessimistic; a quiet machine should be faster.

| Quantity | Assumed in section 12 | Measured |
|---|---|---|
| Python engine step | 30 to 60 microseconds | **42 microseconds** per event, 23,700 events/s (pure `Engine.step`, 15,679-event BG stream, best of 3) |
| Events per stream | about 14,000 benign + attacks | 15,700 (BG) to 18,900 (SP, 10 flows/s spoof); mean 16,750 |
| Stream generation | not stated | 0.19 s mean (numpy, includes the Poisson draws and sorting) |
| One stream-run, B4 (engine + sim executor + metrics) | 0.5 to 1 s | **0.98 s** mean (max about 1.5 s) |
| One stream-run, B0 / B2 / B3 | not stated | 0.05 / 0.04 / 0.04 s |
| One stream-run, B1 / B1b (Phase 1 Monitor) | not stated | 0.16 / 0.17 s |
| Whole pilot (3,480 runs, 2 workers) | not stated | 691 s wall |

TypeScript engine throughput was **not measured** in this build (the parity spec replays 106 cases and 3 x 5,000 events in about 1 s of test time; a proper number belongs to step P2-12, `p2_latency.py`).

## Projection of the confirmatory run (design section 12 recomputed)
Unit costs above, B4-type run = 1.0 s, baseline runs = 0.4 s per stream for B0+B1+B1b+B2+B3.
- Policies per stream: 5 baselines (0.4 s) + B4 (1.0 s) + 10 ablations A1 to A10 (about 1.0 s each; A4 and A10 are demonstrations on one cell each) + generation 0.2 s = about 11.6 s per stream if every ablation ran on every cell.
- 24 cells x 200 streams x 2 protocols x 11.6 s = **about 31 CPU-hours** (the note assumed 8 to 16). Restricting the ablations to the cells where they are meaningful (A1, A2: BG/NZ/B30/MIX; A3: SP; A5: modelled analyst, no engine rerun; A6: E3; A7: SS/E2A) gives roughly 5 to 6 B4-type runs per stream on average, about **16 CPU-hours** with all 24 cells, which is inside the note's range. Both numbers are for the contended pilot machine.
- Development (about 60 configurations x 30 streams x 5 scenarios, B4 only): 9,000 runs x 1.0 s = **about 2.5 CPU-hours** (note: 1 to 2 h).
- With 8 workers: confirmatory 2 to 4 h wall (restricted ablations) or about 4 h (all ablations everywhere). Still CPU only; no Colab.
- Memory is negligible (the engine keeps at most one hour of records per source).

## Honest caveats
- The pilot machine was heavily loaded; wall times are upper bounds, CPU time per event is a better guide.
- The pilot used 40 benign hosts at 0.1 flows/s; denser traffic costs more per event only through the per-source window (the engine slides its counters incrementally, so cost per event is flat in the window length).
