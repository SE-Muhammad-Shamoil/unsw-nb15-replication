# Live capture build notes: S0, S1, S2, S3 and unprivileged S7 (2026-12-21)

Built by a execution assistant session from `03_live_capture_DECISION.md` section 8. Nothing was committed by this session, nothing needing sudo was run, no lab script was run for real, no raw socket was opened, no traffic was captured. (The commit `d377494` that already contains `03_live_capture_PROBE.md` was made by someone else.)

## Built, per step
**S0 probe** `docs/handoff/03_live_capture_PROBE.md`. Installed: tshark 5.0.1, setpriv, yay. Missing: nmap/nping (extra 7.993), tcpdump (extra), hping (extra, optional), python-scapy (extra, optional). Network-flow **Argus is not obtainable**: the AUR package called `argus` is an unrelated monitoring tool; no `argus-clients`. Zeek exists on the AUR (source build, flagged out of date). V1 reference decision: **tshark plus formula identities; `live_core` (21) ships** (decision note section 9).

**S1** `src/ids/features_live.py` (`ALL_FEATURES`, `LIVE_FEATURES` 27, `LIVE_CORE_FEATURES` 21, `L_ONLY`, `TIER`, `EXCLUDED` 15 with tier and reason, `FEATURE_SETS`), `scripts/live_feature_audit.py` -> `results/live/feature_audit.csv` (486 rows, regenerates byte-identically), `tests/test_live_features.py` (19 tests).
**Hub: wire it into `src/ids/data.py` later:** `from ids.features_live import FEATURE_SETS` (the dict has exactly the three keys of Addendum L). I did not touch `data.py`.

**S2** `capture-agent/flowagent.py` (stdlib only; no sockets, no threads): header parser (Ethernet, VLAN, Linux cooked, raw IP; 96-byte snap safe), classic pcap reader and writer, `FlowTable` (canonical 5-tuple, initiator = first packet, active 60 s / idle 30 s / closed grace 2 s / half-open 10 s, LRU eviction, partial TCP flows counted and not scored, continuation after an active split), `state` map, `ct_*` deque of 100 (current record included), self-traffic exclusion, direction label, `--pcap FILE --dry-run` CLI (prints JSON lines; `--iface` refuses: S5). `tests/test_live_agent.py` (21 tests, synthetic packets, a test that forbids `socket.socket`). Identities (`rate`, `sload`, `smean`, `dmean`, `tcprtt`, `sinpkt`) are asserted on every generated record.

**S3** `scripts/export_live_model.py --prototype` -> `ml-service/model/live_model.json` (version `live-proto-xgb-core21-b0`, `prototype: true`, 21 features, isotonic calibrator fitted on a 20% group-wise CAL slice, band 0.3/0.7 flagged `placeholder`), `live_reference.json` (p01, p99, deciles per numeric feature, category shares, from UNSW **normal FIT** rows), `live_golden.json` (1,000 test rows with XGBoost probabilities). `LiveModel(LightModel)` added to `ml-service/scoring.py` (calibrate, verdict, out_of_range; existing code untouched). `tests/test_live_model.py`: JSON scorer vs XGBoost max |diff| < 1e-5 on 1,000 rows. `scripts/live_masking_v0.py` -> `results/live/v0_masking.csv` (threshold 0.5, descriptive):

| Protocol | all42 acc / FPR | masked42 acc / FPR | live_core21 acc / FPR |
|---|---|---|---|
| A | 0.872 / 0.267 | 0.638 / 0.792 | 0.869 / 0.280 |
| B (seed 0) | 0.911 / 0.071 | 0.516 / 0.743 | 0.906 / 0.081 |

Masking (option C) destroys the model; retraining on the 21 features costs about 0.3 to 0.6 pp accuracy. Prototype numbers, never cited.

**S7 (unprivileged)** `lab/guard.py`, `lab/netns_up.sh`, `lab/netns_down.sh` (not run, `bash -n` checked), `lab/benign_{http,udp_echo,dns,ping}.py`, `lab/attack_{nmap_connect,nmap_syn,nmap_udp,syn_burst,udp_burst,fuzz}.py`, `scripts/live_validate.py` (`--dry-run` default; `--execute` is the owner step; `--score PCAP` is offline and tested on a synthetic pcap), `lab/README.md` (sudo scripts marked), `tests/test_live_lab.py` (59 tests: guard refuses 8.8.8.8, 192.168.1.1, host names, over-cap counts, unknown interfaces; every script dry-runs with sockets and subprocess forbidden; running in the host namespace is refused).

## Deviations and findings (please read)
1. **Decision-note facts that the audit contradicts** (results/live/feature_audit.csv is the citable source): `swin`/`dwin` are 0 or 255 in all but 11/21 rows, not strictly two values (conclusion unchanged); `sinpkt` equals `dur*1000/(spkts-1)` almost exactly (median relative error 4e-9), not 0.7%; `sload = sbytes*8/dur` has median relative error 0.33 and the ratio is exactly 2 for half the rows, so `sload`/`dload` are not that formula (they are L-only, outside `live_core`, but the exporter's definition for them is unvalidated; V1 cannot check them without Argus).
2. **`sinpkt`/`dinpkt` definition:** the exporter uses the true mean inter-arrival of that direction's packets ((last - first of that direction)/(n-1)), as the note's table says, not the dataset's `dur`-based identity. They differ slightly when a direction does not span the whole flow. Hub: say if you prefer the `dur`-based identity (one-line change).
3. **State map details** (chosen by me, the note only lists the levels): TCP RST -> RST; FIN both ways -> FIN; FIN one way -> CLO; established -> CON; SYN with no reply -> REQ; UDP/ICMP/other two-way -> CON, one-way -> INT. ICMP does not use `ECO`.
4. **Prototype recipe:** trained on 80% of the training groups (FIT) so the isotonic calibrator has a held-out CAL slice; `light_model.json` uses all of the training data. Proto levels (133) are one-hot encoded as in the recipe, so rare protocols (igmp, ospf...) carry attack-skewed weights; harmless for the prototype, relevant for Arm L.
5. **Lab:** second benign address 10.77.0.3 added in the namespace (so ground truth by source address works); scripts default to dry run and need `--execute`; `lab/` scripts run with system `python3` (3.14) inside the namespace, stdlib only.
6. `FEATURE_SETS` lives in `features_live.py`, not `data.py` (instruction).

## Open questions for the hub
- Wire `FEATURE_SETS` into `data.py` (when the Paper 1 runs allow).
- Keep `sinpkt` as true IAT or switch to the dataset identity? (item 2)
- Should the final Arm L keep `sload/dload` at all, given that the dataset's own definition is not simply bytes*8/dur? (`live_core` ships by the freeze rule anyway.)
- S4, S5, S6 are not started (other sessions' files).

## Owner steps next (sudo, not run by me)
```bash
sudo pacman -S --needed tcpdump nmap
sudo lab/netns_up.sh
.venv/bin/python scripts/live_validate.py --dry-run
sudo lab/netns_down.sh
```
Review `lab/` first (short files). Recording lab pcaps and running scripts with `--execute` is S8/S9.

## Not verified
Nothing was run in the namespace; the netns scripts, `nmap`/`nping` command lines, `ping -I`, `ip netns exec` + system python, the benign servers and clients over real sockets are untested (dry-run only). `flowagent` has never seen a real pcap (only generated ones; no tshark comparison yet: S8). The AF_PACKET runtime does not exist. State and `ct_*` semantics are my reading of the note, unvalidated against Argus. Full-repo pytest result is stated in the final report.
