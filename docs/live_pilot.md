**Limited live lab pilot (measured, 2026-12-21; descriptive, not a validation).** One machine, an isolated network namespace with no route out, synthetic lab traffic (attacker 10.77.0.2, benign client 10.77.0.3, ground truth by construction), 3 short runs per script, the *prototype* live model `live-proto-xgb-core21-b0` (not the paper's frozen model). No real attacks, no real network. 21 runs were started for 7 scripts; 5 scripts produced scored flows (6178 flows: 6165 attack, 13 benign).

| script | truth | runs | flows | flagged | review | any feature out of range |
|---|---|---|---|---|---|---|
| nmap connect scan | attack | 3 | 6144 | 1 | 30 | 6137 |
| UDP burst | attack | 3 | 3 | 3 | 0 | 3 |
| UDP fuzz | attack | 3 | 18 | 15 | 3 | 18 |
| benign HTTP | benign | 3 | 3 | 0 | 0 | 3 |
| benign UDP echo | benign | 3 | 10 | 10 | 0 | 10 |

Negative results, stated plainly:
- **The per-flow model misses the connect scan.** Of 6144 nmap-connect flows (thousands of tiny flows) only 1 was flagged (0.02%) and 30 sent to review; 0.5% were flagged or reviewed, the rest were scored as normal. Fuzz (15 of 18 flagged) and the UDP burst (3 of 3) were caught, but on very few flows.
- **All benign UDP-echo flows were flagged as attack** (10 of 10); the 3 benign HTTP flows were not (0 flagged). Overall 10 of 13 scored benign flows (77%) were flagged.
- **Feature ranges.** 6171 of 6178 flows (99.9%) have at least one feature outside the training range of the prototype model, so its scores here are extrapolations.
- **Gaps.** nmap_syn, nmap_udp and syn_burst were not run (they need raw sockets, which the unprivileged lab wrapper does not grant). benign_ping ran 3 times of at most 0.1 s each (the ping utility needs a raw-socket capability), and its runs started after the capture ended. benign_dns produced no scored flows because the packet capture had already ended: the capture stopped 1453 s after it started (a time limit sized for 45 s per run, while the runs were longer), and the first DNS run started 146 s after the last captured packet. The last benign UDP-echo run was cut off by the same limit (1 run truncated), so it contributes fewer flows.
- **Benign pilot on the owner's own PC (aggregate counts only, `results/live/benign5h/aggregate.json`, pre-stated in `docs/design_live_benign_5h.md`):** about 3.5 h of ordinary use (planned 5 h, ended early by the owner), 773,069 packets seen, 0.46% dropped, 7,303 flows scored: 52.0% attack, 18.6% review, 29.3% normal; 94.9% marked low reliability. Negative result: the prototype model needs recalibration on local benign traffic. The 3-day, two-network study is future work.
