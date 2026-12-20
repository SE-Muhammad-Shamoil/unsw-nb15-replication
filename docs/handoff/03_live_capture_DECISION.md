# Live traffic capture: Decision note (2026-12-20)

Author: design assistant-role design session. Design only: nothing was captured, installed, run or committed; no code was changed.
The owner delegated all decisions to the hub and to this session. The only item that is truly the owner's is listed in §10.

Facts quoted from `dataset/training-set.csv` below were checked ad hoc in this session; build step S2 regenerates them into `results/live/feature_audit.csv`, and only that file may be cited in a paper.

---

## 0. Decisions in one screen

1. **Approach: B with masking made explicit, validated by D.** Live mode scores with a **second model, the "Live model", trained only on UNSW features a local exporter can compute (or closely approximate)**. It goes through the *same* Paper 1 pipeline (backbone, imbalance rule, calibrator, review band, 10 attack types) as one extra arm ("Arm L"). Option A (all 42 with computed approximations) and the plain C (impute the rest) are rejected for serving; C's damage is *measured* once (V0) to justify the choice.
2. **The excluded set is chosen by validity, not only by computability.** The TTL family (`sttl`, `dttl`, `ct_state_ttl`), the TCP base sequence numbers and the payload-parsed features are dropped even where a value could be measured, because they are testbed artefacts (sttl is rank 1 in this repo's own study; a Linux laptop sends TTL 64, a value the 2015 testbed treats as a different population).
3. **Live model = 27 features (21 in the conservative "L-core" variant).** The final choice between them is a pre-stated rule (§2.3).
4. **Agent = one stdlib-only Python file**, AF_PACKET socket, kernel snap length 96 bytes, header parsing only, run with a single privilege (`CAP_NET_RAW`) through `setpriv`, started by the user in a terminal. The UI cannot start a privileged process; it controls *consent and capture on/off* through a localhost control API, and the capture bar is driven by the agent's own heartbeat, not the UI's belief.
5. **Claim:** Live mode is a *feasibility and behaviour-under-shift demonstration*, never an accuracy claim on real traffic. Defensible numbers: offline performance of the Live model on UNSW (upper bound), feature-fidelity against Argus/tshark on lab pcaps, scripted-scan detection over repeated runs, and the measured benign alert rate of the author's laptop with cluster-bootstrap intervals.
6. **Domain shift is measured, shown and gated.** A pre-stated gate decides whether live verdicts may feed the response policy (Paper 2) at all. A per-user baseline is offered only as an opt-in "learning period" that adjusts the alert threshold, and ships only if a pre-stated experiment (V3b) shows it helps without costing scan detection.
7. **EC2: Live is disabled by configuration and by test; replay only.** Nothing capture-related is deployed there.

---

## 1. The 42 UNSW-NB15 features against a local exporter

### 1.1 What "faithful" means here
UNSW-NB15 was produced with Argus (flow records), Bro/Zeek (application layer) and 12 algorithms of the dataset authors for the connection-tracking `ct_*` counters. Tiers:

- **F (faithful):** the definition is a function of packet headers and times, and our exporter implements it exactly. Checked on the dataset where possible (`rate` equals `(spkts + dpkts − 1) / dur` to numerical precision on the training set; `sinpkt` ≈ `dur·1000/(spkts−1)` with median relative error 0.7%; `smean` ≈ `sbytes/spkts`). `sbytes` counts IP-layer bytes (minimum value 28 = 20 IP + 8 UDP header), so the exporter sums IP total length, not Ethernet frame length. `dur` is capped at 60 s in the data (max 59.99999), which is what an active timeout of 60 s produces.
- **A (approximate):** same intent, but Argus/Zeek internals are not documented to the point of exact reproduction, or the value *definition* is reproducible but its *population* differs (one vantage point, one host). Use needs the fidelity check V1 and is reported as approximate.
- **N (not at all):** needs payload (Zeek protocol analysers) or is not defined without the original tool chain. Excluded.
- **X (excluded by validity):** computable, but would import a testbed artefact or is an identifier. Excluded and reported as such.

### 1.2 Table (all 42; `L` = in the Live model, `core` = also in L-core)

| # | Feature | Tier | How the exporter computes it / why it is excluded | In Live model |
|---|---|---|---|---|
| 1 | `dur` | F | last − first packet time of the record; active timeout 60 s | L, core |
| 2 | `proto` | F | IPv4 protocol (tcp, udp, icmp, others by name; unseen levels are ignored by the one-hot encoder) | L, core |
| 3 | `service` | **X/N** | Zeek assigns it by protocol analysis (payload). Port guesses are tempting but dangerous: in UNSW, `ssl` has 56 rows, **all attacks**, and `dns` is 84% attack, so a port-443 → `ssl` mapping would label ordinary HTTPS as an attack-only service. Dropped | no |
| 4 | `state` | A | deterministic map from the TCP flag history (and UDP/ICMP direction counts) to the Argus levels {FIN, CON, INT, REQ, RST, CLO, other}; sensitivity arm drops it (§2.3) | L, core |
| 5 | `spkts` | F | packets from the initiator | L, core |
| 6 | `dpkts` | F | packets from the responder | L, core |
| 7 | `sbytes` | F | Σ IP total length, initiator | L, core |
| 8 | `dbytes` | F | Σ IP total length, responder | L, core |
| 9 | `rate` | F | `(spkts + dpkts − 1) / dur`, 0 if `dur` = 0 (checked identity) | L, core |
| 10 | `sttl` | **X** | exact value is measurable, but invalid: UNSW attacks sit at 254 and normal at 31/62, a Linux laptop emits 64 and sees remote TTLs minus unknown hop counts. A shortcut, not a behaviour | no |
| 11 | `dttl` | **X** | same | no |
| 12 | `sload` | A | `sbytes·8/dur`; Argus uses a slightly different time base (median 9% difference on the training set), so approximate | L only |
| 13 | `dload` | A | `dbytes·8/dur`, same | L only |
| 14 | `sloss` | A | TCP segments retransmitted (sequence ≤ highest seen, payload > 0) as seen at the host; Argus' notion of "lost" differs; 0 for UDP | L only |
| 15 | `dloss` | A | same, responder | L only |
| 16 | `sinpkt` | F | mean inter-arrival of initiator packets (ms) | L, core |
| 17 | `dinpkt` | F | same, responder | L, core |
| 18 | `sjit` | A | std. deviation of initiator inter-arrival times (ms); Argus' jitter estimator is not specified exactly | L only |
| 19 | `djit` | A | same | L only |
| 20 | `swin` | **X** | takes only the values 0 and 255 in UNSW (95,395 and 79,935 rows; 0 for UDP), i.e. it is a copy of "is TCP", already carried by `proto` | no |
| 21 | `stcpb` | **X** | TCP initial sequence number: random identifier, no behaviour, OS-specific | no |
| 22 | `dtcpb` | **X** | same | no |
| 23 | `dwin` | **X** | as `swin` | no |
| 24 | `tcprtt` | F | `synack + ackdat`; 0 when no handshake is seen (all UDP) | L, core |
| 25 | `synack` | F | SYN → SYN-ACK time at the host's vantage | L, core |
| 26 | `ackdat` | F | SYN-ACK → ACK time | L, core |
| 27 | `smean` | F | `sbytes / spkts` rounded | L, core |
| 28 | `dmean` | F | `dbytes / dpkts` rounded, 0 if none | L, core |
| 29 | `trans_depth` | N | HTTP pipeline depth, needs HTTP parsing (and is 0 for HTTPS anyway) | no |
| 30 | `response_body_len` | N | needs HTTP parsing | no |
| 31 | `ct_srv_src` | A→X | needs `service`; follows its exclusion | no |
| 32 | `ct_state_ttl` | **X** | needs TTL bins | no |
| 33 | `ct_dst_ltm` | A | count, among the last 100 flow records emitted by the agent (current one included, ordered by record end time), with the same destination address | L, core |
| 34 | `ct_src_dport_ltm` | A | same source and destination port | L, core |
| 35 | `ct_dst_sport_ltm` | A | same destination and source port | L, core |
| 36 | `ct_dst_src_ltm` | A | same source and destination address | L, core |
| 37 | `is_ftp_login` | N | FTP payload | no |
| 38 | `ct_ftp_cmd` | N | FTP payload | no |
| 39 | `ct_flw_http_mthd` | N | HTTP payload | no |
| 40 | `ct_src_ltm` | A | same source address | L, core |
| 41 | `ct_srv_dst` | A→X | needs `service` | no |
| 42 | `is_sm_ips_ports` | F | 1 if source address = destination address and source port = destination port | L, core |

Counts: 27 in Live model; 15 excluded (3 TTL-family, 2 window, 2 ISN, 3 service-dependent or service, 5 payload). L-core drops the six "L only" rows (`sload`, `dload`, `sloss`, `dloss`, `sjit`, `djit`): 21 features.

### 1.3 Why the `ct_*` counters are "approximate" even though the definition is exact
The definition is reproducible, but the **population is not**: UNSW records come from a testbed with many hosts, while a laptop sees one source address. After a page load `ct_src_ltm` and `ct_dst_src_ltm` can sit at 30–100 (UNSW maximum: 60 and 65). Several of them are exactly the signal for scans and floods, so they stay in; their shift is measured (V3) and shown (§6) rather than hidden.

### 1.4 What can and cannot be installed (Arch, to be confirmed by S0)
Verified in this session only: `libpcap 1.11.1` is installed; `python-scapy` and `python-psutil` are **not**; the system `python` is 3.14, the project runs 3.12 (agent code must work on both: stdlib only). Not verified (no network access in this session): availability of scapy (believed in `extra`), NFStream (PyPI only, uses nDPI, wheel for 3.12 unconfirmed), Argus and Zeek (believed AUR only), `tshark` (believed `extra`, package wireshark-cli), nmap (believed `extra`), hping3 (believed AUR; `nping` ships with nmap). S0 records the truth in a probe note. Packet capture needs `CAP_NET_RAW` (or root); `setpriv` (util-linux) is part of a base Arch install.

Library choice, decided now:
- **scapy:** rejected for the agent. Heavy memory, slow per-packet Python, a large dependency to audit, and it brings no feature we need.
- **NFStream:** rejected for serving. It computes statistics (IAT, TTL, flags) but not `tcprtt/synack/ackdat`, `sinpkt` in UNSW semantics, `state`, or the `ct_*` windows; its custom-feature path is per-packet Python anyway; it runs nDPI over payload by default (conflicts with the metadata-only claim unless disabled).
- **Own header parser over AF_PACKET (stdlib `socket`, `struct`)** — chosen: smallest attack surface, auditable in one sitting, no payload ever parsed, and the same code reads classic pcap files for tests and validation.
- **Argus/Zeek/tshark are reference tools for validation only**, run offline on lab pcaps (§3), never in the agent.

---

## 2. Approach and its interaction with Paper 1

### 2.1 Why not A, C, or an unmasked B
- **A (42 features, approximate the rest):** 15 of the 42 cannot be given meaningful values; the model would be fed invented numbers for its most important feature (sttl is rank 1 everywhere in this repo's study). No honest accuracy statement exists for it.
- **C (impute/mask at serving):** a model trained with a feature never sees "median sttl everywhere", so trees route those flows by a value that has no meaning in training. Quantify once (V0, below) and do not serve it.
- **B (retrain on computable subset):** the model is trained on exactly the inputs it will get; its UNSW accuracy is a true statement about the inputs; honest and simple. Chosen, with the validity exclusions of §1.
- **D (validate with generated ground truth):** not an alternative but the validation (§3).

### 2.2 How Arm L enters the Paper 1 pipeline
Paper 1's pre-stated design is not yet committed (build step 0), so the arm is added **before** that commit as a dated addendum to `docs/design_paper1.md` ("Addendum L, 2026-12-20"):

- `src/ids/data.py` gains `FEATURE_SETS = {"all": …, "live": LIVE_FEATURES, "live_core": LIVE_CORE_FEATURES}` using the exact lists of §1.2. Nothing else in the pipeline changes (same outer protocols A and B, same FIT/CAL/VAL, same seeds).
- Arm L is trained **once the Paper 1 backbone, imbalance rule and calibrator are frozen** (end of Iteration 3), *using those frozen choices*, for `live` and `live_core`, both protocols, the confirmatory seeds. Cost: two extra configurations of the final model (small compared with the ≈ 260 fits).
- It has its own outputs (`results/paper1/arm_L_*.csv`): 10-class macro-F1 and per-class recall, P(attack) calibration (ECE, Brier), the R95 threshold, the review band (margin band M, or conformal C if that is Paper 1's primary), review rate overall and per class, FPR at 95% recall. It is **descriptive only**: no hypothesis is added to Holm family H1–H5, and no Paper 1 headline number depends on it. This keeps the multiplicity budget intact.
- Attack types: Live shows a type only if the top-type probability is at least the frozen τ_type; otherwise "attack, type unknown". Types are less reliable on L (e.g. `service`-driven separations such as Fuzzers/Analysis vs Exploits are gone); the per-class table says which types survive.
- Calibration and band are fitted on UNSW CAL/VAL for the L features. They are **not** refitted on live data (no labels exist). Their guarantees do not transfer to a laptop; §5 measures and shows this.
- **Freeze rule, pre-stated:** ship `live_core` (21) unless `live` (27) beats it on VAL macro-F1 by ≥ 1 pp **and** fidelity gate V1 passes for the six extra features (Spearman ≥ 0.9 with the reference tool on lab pcaps, and median relative error ≤ 15%). Otherwise `live_core`. A sensitivity arm "live without `state`" and "live plus port-guessed `service` (443/QUIC mapped to `-`, never `ssl`)" are reported but never shipped by default.
- **Interim:** so that nothing blocks the build, S3 trains a **prototype** Live model (XGBoost, 50 trees, depth 4, Protocol B seed 0, binary, same recipe as `light_model.json`), labelled `live-proto` in the model version and badged "prototype model" in the UI. It is replaced by the Paper 1 Arm-L export (Paper 1 step 8) when `results/paper1/FROZEN.json` exists. Numbers from the prototype are never cited.

### 2.3 V0: what masking would have cost (one-off, offline, justifies the choice)
On the UNSW test partition (A and B), evaluate the *existing 42-feature* model with the 15 excluded features replaced by the FIT median/mode, versus the same model with all features, versus the Live model. Report accuracy, recall, FPR, macro-F1. This is the quantified damage of option C and the honest "cost of faithful features" (42-feature vs Live) in one table. No new modelling decisions.

---

## 3. What can be claimed, and the validation plan

### 3.1 Claim ladder (what is defensible, in order of strength)
1. **Offline, UNSW:** the Live model's test performance on the official partition (Protocol A) and the grouped re-split (B), reported next to the 42-feature model. This is a statement about the 27 features on 2015 data. It is an *upper bound* for what Live can do.
2. **Feature fidelity (V1):** for each Live feature, agreement between the exporter and a reference tool on the same lab pcap. This supports "the exporter computes F-tier features with the stated semantics" and nothing more.
3. **Controlled attack detection (V2):** on scripted scans and floods of our own lab target, the proportion of runs with at least one alert, time to first alert, and flow-level recall, with intervals over runs. This supports "the pipeline works end to end and notices scripted reconnaissance and flooding in a lab". It does **not** support "detects real attacks": nmap is not UNSW's attack generator and the lab is clean.
4. **Benign behaviour under shift (V3):** the fraction of an owner's normal traffic that the model calls attack or review, per flow and per hour, with a cluster-bootstrap interval (clusters = sessions). This is a *measurement of the false-alarm behaviour of this model on one person's laptop*, not an estimate of FPR on other networks.

**Never claimed:** accuracy or recall on real-world traffic; equivalence to UNSW features; any number from the prototype model; any statement that the review band or calibration holds on live data (they are measured, then shown).

### 3.2 Safe-traffic lab (no real third party, no payload files)
- **Lab network:** a Linux network namespace pair joined by a veth (`flowlab-a` attacker 10.77.0.2 ↔ host side 10.77.0.1). It exercises a real stack (non-loopback addresses, TTL, MTU) yet cannot reach anything else. Fallback: loopback (`lo`), where source = destination host. Both need root once: **owner runs** `lab/netns_up.sh` / `lab/netns_down.sh` (execution assistant writes them; they only create and delete the pair).
- **Guard:** every lab script imports `lab/guard.py`, which refuses any target outside 10.77.0.0/24 or 127.0.0.0/8, caps counts and duration, and refuses to run if an unexpected interface is given. No script takes a target from an argument, a file or the network.
- **Benign scripted (lab):** HTTP GET loops against a local `http.server`, TCP/UDP echo, ICMP ping, local `ssh` to a throw-away loopback sshd *only if* the owner already runs one (skip otherwise), DNS queries to a local stub. Pcaps are written **only** for lab traffic.
- **Benign real (owner):** the owner's own normal use (browsing, video, messaging, `pacman` update, git) in sessions of ≥ 20 minutes, **flow metadata only through the agent, no pcap ever**, on ≥ 2 networks (home Wi-Fi, phone hotspot) and ≥ 3 different days, ≥ 6 sessions; plus one deliberately "QUIC-heavy" session (video) and one "DoH on" session (browser DoH setting). These are labelled "assumed benign" in the paper, because no one can verify every flow.
- **Attack scripted (lab target only):** `nmap -sT` (no root), `-sS` and `-sU --top-ports 100` (root, inside the lab), a bounded SYN burst (`nping`/`hping3`, ≤ 20,000 packets at ≤ 2,000 pps), a bounded UDP datagram burst and a malformed-payload "fuzzer" (python, ≤ 5,000 datagrams) against local listeners; 10 runs each, spaced by ≥ 2 idle timeouts. No SSH password guessing, no exploit code, no flooding beyond the cap, nothing leaves the veth.
- **Ground truth:** by construction, not by flow content: flows whose source is the lab attacker address inside the run window are "attack"; flows from benign scripts are "benign". Documented as such.

### 3.3 Validation experiments and their pre-stated metrics

| Id | Question | Data | Metrics | Pre-stated gate |
|---|---|---|---|---|
| V0 | cost of masking vs retraining | UNSW test A/B | acc, recall, FPR, macro-F1 | report only |
| V1 | does the exporter match a reference? | lab pcaps through exporter (`--pcap`) and through Argus (flows) + `tshark -z conv` (counts, bytes, times), Zeek only for protocol sanity if installable | per feature: Spearman, median relative error, share of exact matches; flow-matching rate | F-tier: Spearman ≥ 0.95 and median relative error ≤ 5%; A-tier: ≥ 0.9 / ≤ 15%; failures are listed, and a feature failing is removed from the Live set **before freezing** |
| V2 | does it notice scripted scans/floods end to end? | 10 runs × 5 scripts | per-script: runs with ≥ 1 alert, time to first alert, flow recall, precision against benign lab flows, predicted-type distribution; AUC of p(attack) attacker-vs-benign with bootstrap over runs | report only; "demonstrated" requires ≥ 8/10 runs alerting for nmap -sS and SYN burst |
| V3 | benign alert rate on a real laptop | owner sessions | verdict mix per flow and per hour, per session; cluster-bootstrap 95% interval; top 10 sources of benign alerts by (proto, destination-port class); domain-classifier AUC and per-feature PSI between UNSW normal and live benign | **G-L1: benign flows with verdict "attack" ≤ 5% overall** → Live may feed the response policy (dry-run only); else "observe-only" (§5.3) |
| V3b | does a learning period help? | sessions 1–3 learn, sessions 4–6 test, plus V2 repeated with the adjusted threshold | benign alert rate vs scan recall change | **G-L2: alert rate falls ≥ 50% with scan run-detection dropping ≤ 1 run of 10** → ship learning period as an option; else measure-only |
| V4 | sensitivity to exporter parameters | one lab benign and one lab attack session replayed (`--pcap`) | change in p(attack) distribution and in V2 metrics when idle timeout 15/30/60 s, `ct` window 50/100/200 | report only |
| V5 | resource budget | 10 min at idle and 10 min under the SYN burst | CPU %, RSS, packets/s processed vs dropped | CPU ≤ 5% of one core at 1,000 pps, RSS ≤ 64 MB, drops reported honestly |

All gates are applied mechanically by `scripts/live_report.py`; execution assistant applies the rule and writes the result, even if it embarrasses the design.

### 3.4 Limitations text for the paper (exact wording, to be edited only by the owner)
> **Limitations of live capture.** The live mode scores traffic with a model trained on 27 of the 42 UNSW-NB15 features. The other 15 either depend on application-layer payload inspection that this system deliberately does not perform (HTTP and FTP fields, the service label), are identifiers or window fields with no behavioural content (TCP sequence numbers, window advertisements), or are testbed artefacts that a different host would reproduce differently (the time-to-live family). Six of the remaining features (loads, retransmissions and jitter) and the connection-tracking counters follow the dataset definitions but are computed by our own exporter, not by Argus, Bro or the dataset authors' scripts; we report their agreement with Argus and tshark on laboratory traffic in Table X. UNSW-NB15 was captured in 2015 on a synthetic testbed; the traffic of a current laptop (QUIC, TLS 1.3, content delivery networks, DNS over HTTPS) lies partly outside its distribution. We therefore make no claim about detection accuracy on real networks. We report (i) the model's performance on the benchmark, (ii) its behaviour on scripted scans and floods against our own laboratory target, and (iii) the fraction of one author's normal traffic that it flags, which measures false-alarm behaviour under distribution shift on one device and cannot be generalised. Calibration and the review band were fitted on benchmark data and are not guaranteed on live traffic. Benign traffic is assumed, not verified, to be free of attacks. Live capture reads only the headers of packets on the user's own machine, stores nothing on disk and sends nothing off the machine.

---

## 4. Capture agent design

### 4.1 Process model and files
```
capture-agent/
  flowagent.py          # single file, stdlib only, ~700 lines; python3.12+
  README.md             # how to audit it, how to run it
scripts/live-agent.sh   # launches it with only CAP_NET_RAW
tests/test_live_agent.py
```
One process, three threads: **capture** (reads the AF_PACKET socket, parses headers, updates the flow table; no other work), **housekeeper** (every 1 s: expiry sweep, build `ct_*`, queue finished records), **sender/control** (HTTP batch POST to the local gateway; tiny `http.server` for the control API). The capture thread never blocks on I/O: records go through a bounded queue; when full, the oldest are dropped and counted.

Modes: `--iface auto|NAME[,NAME]` (default: the default-route interface only; never docker bridges; `lo` only if named), `--pcap FILE` (offline, no privileges, used by tests and V1), `--dry-run` (parses, computes, prints JSON lines, sends nothing).

### 4.2 Privilege handling
The agent is started by the user, in a terminal, with a single capability:
```bash
sudo setpriv --reuid="$(id -u)" --regid="$(id -g)" --init-groups \
  --inh-caps=+net_raw --ambient-caps=+net_raw --bounding-set=-all,+net_raw --no-new-privs \
  python3 capture-agent/flowagent.py
```
(wrapped in `scripts/live-agent.sh`; the wrapper reads `$SUDO_UID` so it runs as the invoking user, not root, because the project and virtual environment live in the user's home). The process can open a raw socket and do nothing else privileged. It never writes a file, never reads anything but its own source, and has no network listeners except `127.0.0.1:5055`. Rejected: running as root; `setcap` on the Python binary (would grant the capability to every script); packet capture inside a container (needs `--cap-add` and host networking, and the brief forbids capture in the web containers).

### 4.3 Capture and flow semantics
- **Socket:** `AF_PACKET`, `SOCK_RAW`, `ETH_P_ALL`, bound per interface. A classic BPF filter attached with `SO_ATTACH_FILTER` accepts IPv4 only and truncates every packet in the kernel to **96 bytes** (headers only; the payload is not in the buffer beyond what fits in the snap, and is never parsed, copied or stored).
- **IPv6, ARP, non-IP:** counted (`ipv6_pkts_skipped`, `non_ip_skipped`), not scored. The UI says so ("IPv6 traffic is not scored"). UNSW is IPv4; this is a stated coverage limit of v1.
- **Flow key:** canonical 5-tuple; the **initiator** is the sender of the first packet (for TCP, the SYN sender). A TCP flow whose first observed packet is not a SYN is `partial` (started before capture): counted, not scored.
- **Timeouts:** **active timeout 60 s** (matches the dataset's `dur` ≤ 60; a long flow becomes consecutive records, as Argus status records do); **idle timeout 30 s**; **closed TCP** (FIN from both sides, or RST) is emitted 2 s later; **half-open TCP** (SYN, no SYN-ACK) after 10 s; ICMP and UDP use idle timeout. These values are sensitivity-tested in V4. They are choices, not facts about Argus; the paper says so.
- **`ct_*` counters:** a deque of the last 100 emitted records; each new record is counted against it (current record included, so the minimum is 1, as in UNSW), keyed by address and port as in §1.2.
- **Self-traffic exclusion:** packets on loopback to/from ports 8080, 5055, 5000, 4200 (gateway, control API, Flask, UI) are dropped *before* the flow table, otherwise the agent would score its own posts. Docker bridge and veth interfaces other than those named are never opened.
- **Direction label:** `out`, `in`, or `local` relative to this host's own addresses (read once at start from the socket's interface addresses, refreshed every 60 s). The model uses only the UNSW (initiator/responder) orientation; the label is for the UI.

### 4.4 Resource budget (hard limits, all reported in `stats`)
- CPU ≤ 5% of one core at 1,000 packets/s; processing ceiling 5,000 packets/s, beyond which packets are **dropped and counted** (`pkts_dropped`), and the UI shows "Overloaded: N% of packets not measured".
- Memory ≤ 64 MB RSS; ≤ 20,000 active flows (evict least-recently-seen, count `flows_evicted`); queue ≤ 5,000 records.
- Network: one POST per second, ≤ 500 records and ≤ 1 MB per request.

### 4.5 `/ingest/live` API contract
Path through the existing gateway: agent → `POST http://127.0.0.1:8080/ingest/live` → gateway forwards unchanged → Flask `POST /ingest/live` (new, in `ml-service/live.py`). Disabled unless `LIVE_ENABLED=1`; otherwise **403** `{"error":"live_disabled"}`.

Request (schema id `flowwatch.flows/1`):
```json
{
  "schema": "flowwatch.flows/1",
  "agent": {"version": "0.1.0", "session": "uuid4", "ifaces": ["wlan0"],
            "started": 1766250000.0, "mode": "live",
            "params": {"active_timeout_s": 60, "idle_timeout_s": 30, "halfopen_timeout_s": 10,
                       "closed_grace_s": 2, "ct_window": 100, "snaplen": 96}},
  "seq": 17,
  "stats": {"pkts_seen": 0, "pkts_dropped": 0, "flows_active": 0, "flows_evicted": 0,
            "partial_flows": 0, "ipv6_pkts_skipped": 0, "non_ip_skipped": 0,
            "queue_dropped": 0, "cpu_pct": 0.0, "rss_mb": 0.0},
  "flows": [{
    "id": 123456,
    "start": 1766250001.20, "end": 1766250003.45,
    "end_reason": "fin|rst|idle|active|halfopen|flush",
    "src": "192.168.1.23", "dst": "142.250.180.14", "sport": 51514, "dport": 443,
    "direction": "out|in|local",
    "features": {
      "dur": 2.25, "proto": "tcp", "state": "FIN",
      "spkts": 12, "dpkts": 15, "sbytes": 1840, "dbytes": 9200, "rate": 11.9,
      "sload": 6542.2, "dload": 32711.1, "sloss": 0, "dloss": 1,
      "sinpkt": 204.5, "dinpkt": 160.1, "sjit": 80.2, "djit": 61.0,
      "tcprtt": 0.021, "synack": 0.012, "ackdat": 0.009,
      "smean": 153, "dmean": 613,
      "ct_dst_ltm": 4, "ct_src_dport_ltm": 3, "ct_dst_sport_ltm": 1,
      "ct_dst_src_ltm": 4, "ct_src_ltm": 31, "is_sm_ips_ports": 0
    }
  }]
}
```
Rules: numbers finite and ≥ 0; at most 500 flows and 1 MB per request; `features` must contain exactly the model's feature names (the server rejects extra and missing names so a payload field can never sneak in); `proto`/`state` strings ≤ 16 chars; addresses must parse as IPv4; unknown `schema` → 400. Unknown extra top-level keys are rejected.

Response `200`: `{"accepted": n, "rejected": [{"id": …, "reason": "…"}], "model_version": "…", "live": true}`. Errors use the existing `{"error": …}` shape with 400/403/413/429.

Server-side scored record (what `GET /live/flows?since=ID` returns, newest last):
```json
{"id": 123456, "seq_id": 9981, "time": 1766250003.45, "src": "...", "dst": "...", "sport": 51514, "dport": 443,
 "proto": "tcp", "direction": "out", "dur": 2.25, "sbytes": 1840, "dbytes": 9200,
 "p_attack": 0.18, "verdict": "normal|review|attack", "band": {"lo": 0.3, "hi": 0.7},
 "type": "Reconnaissance|null", "type_p": 0.0, "types": {"Normal": 0.8, "…": 0.0},
 "top": [{"feature": "ct_src_ltm", "contribution": 0.4, "tier": "approx"}],
 "reliability": "ok|low", "reliability_why": ["ood:ct_src_ltm", "approx_top"],
 "approx_used": ["state", "ct_dst_ltm"], "level": "normal|watch|alert|critical"}
```
`reliability = low` when ≥ 3 features lie outside the training 1st–99th percentile range, or the largest contribution comes from an approximate feature. `level` is the response-policy output (existing `monitor.py`), computed **only if gate G-L1 passed**; otherwise it is `"observe"`. Other endpoints: `GET /live/status` (`{enabled, model_version, prototype, gate_l1, flows, last_seq, agent_last_seen, stats}`), `POST /live/reset`. Flows live **in memory only** (ring buffer of 2,000), never written to disk, cleared on stop, reset or service restart.

### 4.6 Control API on the agent (`127.0.0.1:5055`) and how the UI starts and stops
The browser cannot start a privileged process. Flow of use:
1. The user runs `./scripts/live-agent.sh` in a terminal (standby: the process exists, **no socket is open, nothing is captured**; it prints "standby; capture starts only when you accept in the browser").
2. The UI polls `GET http://127.0.0.1:5055/status` (every 2 s while "This PC" is selected). If unreachable, the "This PC" source shows "Capture agent not running" with the copyable start command. The consent dialog wording comes from `captureCopy()` for `kind: 'agent'` and names the interface returned by `/status`.
3. Accept → `POST /start {"ifaces": ["wlan0"]}` → the agent opens the socket(s), begins posting. Stop → `POST /stop` (closes the socket, flushes remaining records, clears its tables). `POST /quit` ends the process. Closing the tab does **not** stop capture, so the capture bar is driven by `/status.capturing` polled every 2 s (and by the heartbeat the server reports); the bar and the OS-level truth cannot disagree for more than 2 s. The agent also stops capturing by itself if no UI has polled `/status` for 60 s (dead-man switch), and it logs one line per start/stop to the terminal.
4. Protection against other web pages: the control server binds to 127.0.0.1 only; requires `Host` ∈ {`127.0.0.1:5055`, `localhost:5055`} (defeats DNS rebinding); requires `Origin` ∈ {`http://localhost:4200`, `http://127.0.0.1:4200`} on all POSTs; accepts only `Content-Type: application/json` (forces a CORS preflight); no cookie and no token. A local process of the same user can call it, which is acceptable (it already has that user's rights).

### 4.7 Safety statement (UI and paper, one text)
> **What Live capture does.** It reads connection **metadata** (addresses, ports, protocol, packet and byte counts, timing, TCP flags) from your own computer's network interface. It reads only the first 96 bytes of each packet, uses only the network-layer and transport-layer headers, and **never looks at, stores or sends the packet contents**. It resolves no names. Nothing leaves this computer: records go only to the local services on this machine and are held in memory, not written to disk, and are discarded when you stop. It is **off by default**; it starts only after you start the agent in a terminal **and** accept in the browser, and it stops when you press Stop, close the agent, or leave the page for a minute. While it runs, a red bar stays visible on every page. It never changes your firewall or blocks anything; the response layer only shows what it would do.

---

## 5. Domain shift: measuring, showing, handling

### 5.1 Measurement (V3, all pre-stated)
1. **Benign alert rate** on the owner's real sessions at the frozen operating point (verdict mix: normal / review / attack, per flow and per hour; cluster bootstrap by session), set beside the Paper 1 numbers on UNSW normal traffic (the *shift gap*).
2. **Where it comes from:** benign flagged flows grouped by protocol and destination-port class (DNS, HTTPS-TCP, QUIC-UDP/443, mDNS/SSDP, DHCP, other) — expected large contributors; and by the five features with largest contribution. This turns "false alarms" into an explanation instead of a number.
3. **Shift size:** per feature PSI against the UNSW normal test distribution on the same features, and a **domain-classifier AUC** (logistic regression/XGBoost trained to tell UNSW normal from live benign on the Live features; 0.5 = no shift, 1.0 = trivially separable; cross-validated by session). Report both.
4. **Out-of-range rate:** share of live flows with ≥ 3 features outside the training 1–99% range (this is the online "reliability" signal).

Expectation, stated in advance and not a result: the 2015 testbed has almost no QUIC, mDNS or many-parallel-connection browsing, so benign alert and review rates are expected to exceed the UNSW false-positive figure; the plan treats that as a finding to be shown, and the gates decide what Live is allowed to do.

### 5.2 Display
On the Live page a permanent "Live model" strip: model version (prototype badge), "27 measured/approximated features of 42", the validation date, and the **measured benign alert rate on the author's laptop** read from `results/live/summary.json` (via `results.json`), not typed. A running **shift gauge** (online PSI of the last 500 flows against the reference deciles shipped in `model/live_reference.json`; wording "Traffic here looks unlike the training data" at a pre-stated PSI level, e.g. > 0.25 on ≥ 5 features) and the share of low-reliability flows. If gate G-L1 failed: "Observe-only: verdicts are shown as scores; alerts are not raised and nothing feeds the response layer."

### 5.3 Observe-only mode
If G-L1 fails: the UI still shows p(attack), band and top contributions, but `level` is `"observe"`, KPI counters label "flagged by the model" not "alerts", and the prevention engine (Paper 2) never receives live events. Paper 2 may consume live verdicts only when G-L1 passed, **and only low-risk, reversible, dry-run** actions, and never when `reliability = low`.

### 5.4 Per-user baseline / learning period: justified as an opt-in, measured option
Default off. When the user presses "Learn this PC's normal traffic (30 min)" and asserts the network is trusted, the server records p(attack) for the session and sets a **local alert threshold** `t_user = max(t_hi, q99.5 of learned p(attack))`, capped at a ceiling `t_max` (0.95, so the model can never be learned into silence), stored in agent-side memory only (lost on stop; optional export is a later feature). It changes **only the threshold**, never the model or the features. Risks (poisoning by an attacker present during learning; hiding real attacks that look benign) are shown in the dialog and measured in V3b. It ships if gate G-L2 passes; otherwise the learning period is **not offered**, the numbers stay in the paper as a negative result, and Live stays "raw, UNSW-calibrated". Retraining on user data is not done (no labels; unsupervised anomaly learning is out of scope).

---

## 6. UI: approximated features and uncertainty
Changes to the existing UI (`monitor.service.ts`, `capture.ts`, `live.ts`, flow drawer):

1. **Feature trust chips** in the flow drawer, one chip per feature value: *Measured* (F), *Approximated* (A, dashed outline, tooltip "computed by Flowwatch's own exporter; agreement with Argus on lab traffic: ρ=…"), and a collapsed line "15 UNSW features are not measured on a PC" with the list and the reason (payload, window, identifier, testbed artefact). Never a feature name with a fake value.
2. **Contribution bars** carry the tier: bars for approximated features are hatched.
3. **Reliability tag** on each row and in the drawer: "Normal reliability" or "Low reliability: unfamiliar traffic (3 features outside training range)". Low-reliability attack verdicts are shown outlined, not filled, and counted separately in the KPI strip ("5 attacks, 2 of low reliability").
4. **Probability** keeps `formatP()` (never 100%) and shows the band; the type is shown only above τ_type, else "Attack, type unknown".
5. **Live model strip and shift gauge** (§5.2) above the table; the **capture bar** from `/status` (§4.6); an **agent panel** ("Agent not running" with the copyable command; "Overloaded" and "IPv6 not scored" counters from `stats`).
6. **Sources never mix:** `setSource` already resets; the "This PC" list shows only agent records. The mock stays selectable only when no agent exists and keeps the "simulated" wording (the existing `kind` mechanism).
7. **Grouping:** a scan produces hundreds of one-packet flows; the Live table groups consecutive flagged flows from the same source/destination into one expandable row ("212 flows 10.77.0.2 → 10.77.0.1, ports 1–1024, 4 s") so a scan reads as an event, not a flood. Grouping is a display feature only; counts stay per flow.
8. **Remote addresses:** shown masked to /24 (`142.250.180.x`) by default with a "Show full addresses" toggle, so screenshots do not leak browsing; no reverse DNS ever.
9. **Hosted build:** "This PC" disabled with the existing text, plus "Live capture runs only in the local app".

---

## 7. EC2 and the paper
- `LIVE_ENABLED` is **unset/0 by default in `compose.yaml` and absent from the Ansible/EC2 environment**; `/ingest/live`, `/live/*` return 403/disabled; `/live/status` returns `{"enabled": false}`; the agent is neither packaged into the images nor deployed; the security group exposes no port 5055. A CI test (`tests/test_live_service.py` and a PHPUnit test through the gateway) fails if `/ingest/live` ever returns 2xx with `LIVE_ENABLED` unset.
- The hosted UI (`HOSTED_BUILD`) disables "This PC"; Sample and Replay remain.
- Paper text: "The public deployment replays recorded UNSW-NB15 flows and cannot capture traffic; the live mode exists only in the local build, where a user-started agent reads only that user's own interfaces (§Safety)." Live results are presented in a separate "Deployment study" subsection of Paper 1, never in the abstract's headline numbers; Paper 2 uses Live only as a dry-run demonstration, with the gates of §5.3.

---

## 8. Ordered build plan for execution assistant sessions
execution assistant writes, runs unprivileged steps and waits; **steps that need `sudo` are run by the owner** (execution assistant prints the exact command and waits for the result). ▲ = hub applies a pre-stated gate. Do not commit.

**S0. Probe (≈ 0.5 h).** `docs/handoff/03_live_capture_PROBE.md`: for each of scapy, tshark, nmap, nping/hping3, argus, argus-clients, zeek, setpriv, python version: installed? in `pacman -Si`? in AUR? (read-only queries; no installs). Done: table with exact install commands for the owner; V1 reference-tool choice recorded (Argus if obtainable, else tshark plus formula checks, and say so).

**S1. Feature spec in code.** `src/ids/features_live.py` (`LIVE_FEATURES`, `LIVE_CORE_FEATURES`, `EXCLUDED` with tier and reason, copied from §1.2), `FEATURE_SETS` in `src/ids/data.py`; `scripts/live_feature_audit.py` → `results/live/feature_audit.csv` (rate/sinpkt/smean/sload identities on UNSW, categorical×label tables, ranges used for `live_reference.json`). Tests: lists partition the 42; no excluded name in the Live set; identities hold. Done: pytest passes; audit file regenerates byte-identically.

**S2. Exporter library, pure and tested.** `capture-agent/flowagent.py`: packet parser (Ethernet/IPv4/TCP/UDP/ICMP, header only), classic-pcap reader, flow table, features, `state` map, `ct_*` deque, timeouts, partial-flow handling. `tests/test_live_agent.py`: synthetic packet sequences generated in the test (handshake + data + FIN; retransmission; UDP one-way vs two-way; ICMP; SYN scan of 100 ports; half-open timeout; active timeout split at 60 s; eviction; 5-tuple canonicalisation; self-traffic exclusion; `--pcap` on a generated pcap). Done: all tests pass; no network, no root; feature identities (rate, smean, sinpkt) hold on every generated flow.

**S3. Prototype Live model and reference.** `scripts/export_live_model.py --prototype` → `ml-service/model/live_model.json` (XGBoost recipe of `light_model.json` on `live_core`, Protocol B seed 0, binary, isotonic calibrator on a CAL slice, band 0.3/0.7 placeholder flagged as such), `ml-service/model/live_reference.json` (deciles, p01, p99 per feature from UNSW normal FIT). `ml-service/scoring.py` gains a `LiveModel` loader (same tree format). V0 script `scripts/live_masking_v0.py` → `results/live/v0_masking.csv`. Done: parity test (JSON scorer equals XGBoost on 1,000 rows); V0 table exists; version string contains `live-proto`.

**S4. Service and gateway.** `ml-service/live.py` (schema validation exactly as §4.5, in-memory ring buffer, `reliability`, `approx_used`, endpoints), `ml-service/app.py` registers them behind `LIVE_ENABLED`; `compose.yaml` adds `LIVE_ENABLED: ${LIVE_ENABLED:-0}` (default 0); `start.sh --live` sets 1; PHP gateway needs no code change except a test (`backend-php/tests/…`) that `/ingest/live` passes through and that 403 is passed through unchanged. Tests: valid/invalid payloads (extra/missing feature, negative, non-finite, >500 flows, >1 MB, wrong schema), disabled → 403, no disk writes (monkeypatch `open`), reset clears. Done: pytest and PHPUnit green (PHP via Docker if not installed locally; say which was run).

**S5. Agent runtime.** Same file: capture thread (AF_PACKET + BPF snaplen 96, IPv4 only), housekeeper, sender (urllib, 1 s batches, retry with cap), control API with Origin/Host checks, standby mode, 60 s dead-man switch, stats; `scripts/live-agent.sh` (the `setpriv` command from §4.2, refuses to run as root without `SUDO_UID`). Tests: control-API security (bad Host, bad Origin, wrong content type, rebinding host, unknown route), standby opens no socket (mock), dead-man switch (fake clock), queue overflow counting. Done: tests pass; `--dry-run --pcap` end to end into a local fake server. **Owner step:** run the launcher once, press start in a terminal using `curl` with the right Origin, confirm flows appear, confirm `ss -p` shows only the control port and no other listener, `getpcaps` shows only `cap_net_raw`. execution assistant records the result.

**S6. Frontend.** `capture.ts` `AgentCaptureSource` (`kind: 'agent'`) polling `/status` and `/live/flows?since=`; `MonitorService` source `pc` uses it; consent dialog and bar from the agent state; trust chips, hatched contributions, reliability tag, live strip, shift gauge (online PSI against `live_reference.json`), grouped scan rows, masked addresses, agent panel, observe-only wording; hosted-build gating. Tests: copy for `agent`/`mock`, chip tiers, grouping, PSI helper, hosted disable, bar follows `/status` (fake poll). Done: lint, 31+ existing tests and new ones green; built-in browser check against a fake agent server (`scripts/fake_agent.py`, replays the lab pcap), both themes and 375 px; screenshots in `docs/handoff/ui_mockups/img/`.

**S7. Lab harness.** `lab/netns_up.sh`, `lab/netns_down.sh`, `lab/guard.py`, `lab/benign_*.py`, `lab/attack_*.py`, `scripts/live_validate.py` (orchestrates a run, writes `results/live/runs/<id>.jsonl` with run id, script, ground-truth window, flows, scores), `lab/README.md`. Tests for the guard (refuses 8.8.8.8, 192.168.1.1, hostnames, over-cap counts, unknown iface). Done: guard tests pass; `--dry-run` prints the plan without sending a packet. **Owner step:** review `lab/` (they are short) and run `sudo lab/netns_up.sh`.

**S8. V1 fidelity.** Owner (sudo) records lab pcaps with `tcpdump` into `results/live/pcaps/` (lab traffic only; folder ignored by git); execution assistant runs exporter and reference (Argus or tshark per S0), `scripts/live_fidelity.py` → `results/live/v1_fidelity.csv`. ▲ Apply the V1 gate: remove failing features from the Live set **before** Paper 1 freezes Arm L (tell the hub; this changes `features_live.py`).

**S9. V2 attack runs** (owner runs privileged parts, execution assistant orchestrates and waits): 10 runs × 5 scripts through the real agent and the prototype model. `scripts/live_report.py --stage v2` → `results/live/v2_attacks.csv`. Done: all runs present, run manifest complete.

**S10. V3 benign sessions** (owner at the keyboard, ≥ 6 sessions × ≥ 20 min, ≥ 2 networks, ≥ 3 days; execution assistant starts/stops nothing; it only supplies the session checklist and checks the manifest). `scripts/live_report.py --stage v3` → `results/live/v3_benign.csv`, `v3_shift.csv` (PSI, domain-classifier AUC), `v3_sources.csv`. ▲ Apply G-L1.

**S11. V3b baseline learning and V4 sensitivity.** `scripts/live_report.py --stage v3b|v4`. ▲ Apply G-L2; record the shipping decision.

**S12. Final model swap.** After `results/paper1/FROZEN.json`: export Arm-L (10 classes, calibrator, band, τ_type) from the Paper 1 pipeline into `live_model.json`; remove the prototype badge; re-run V2, V3 and V5 with the final model (V1 and V0 stand). `scripts/live_report.py` → `results/live/summary.json`; extend `make_site_data.py` to export the `live` block of `results.json` (benign alert rate, interval, gate outcomes, fidelity table) read by the UI strip. Done: the UI strip numbers equal the files; nothing typed by hand.

**S13. Documentation.** `docs/LIVE.md` (operator guide: start, stop, what is read, how to audit `flowagent.py`), `docs/handoff/01_ui_build_NOTES.md` mock table updated, `STATUS.md` and `docs/context/02_DECISIONS.md` entries, paper numbers script for the §3.4 table X. Done: a fresh reader can start the agent from the guide alone.

---

## 9. Risks and what would change the plan
- **No Argus/Zeek obtainable:** V1 uses tshark and the formula identities; sload/dload/jitter/loss cannot be validated, so the L-core set ships. Stated in the paper.
- **Live benign alert rate is very high (likely):** Live runs observe-only; the finding (shift measured, calibration does not transfer) is itself the reportable result. Do not tune thresholds on live benign data to make the demo look good without V3b's pre-stated gate.
- **Python agent too slow on bursts:** drops are counted and shown; if V5 fails, reduce to TCP/UDP only fast path or move parsing to `tshark`-style subprocess in a later iteration. Not before the numbers say so.
- **Loopback duplication:** if `lo` shows each packet twice, filter on `sll_pkttype`; a unit test and a lab check cover it.
- **Paper 1 scope creep:** Arm L is descriptive, outside Holm family, and can be dropped from the paper without touching any hypothesis.

## 10. Open items for the owner
Only one belongs to the owner: **the consent to record your own normal traffic's metadata for V3** (≥ 6 sessions, metadata only, never a pcap, stored as summary files without addresses in `results/live/`: the S10 files keep protocol, port class, features and verdicts, not IP addresses). Everything else is decided above. Needing `sudo`: the S0 installs, `lab/netns_up.sh`, the tcpdump of lab traffic, and launching the agent.
