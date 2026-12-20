# Hand-off to design assistant: Live traffic capture from the user's PC

(Paste `docs/context/00_PROJECT_BRIEF.md` above this.)

## The question
The app must switch from mock/replay traffic to **real traffic captured on the user's own PC**, scored live by the same models. The models are trained on UNSW-NB15, whose features come from Argus/Zeek-style flow records plus connection-tracking counters (`sttl`, `dttl`, `sload`, `ct_srv_src`, `ct_state_ttl`, `ct_dst_ltm`, and so on; 42 features). A local exporter cannot reproduce all of them identically. Decide how to do this honestly and make the live demo actually work.

## Options to evaluate
A. Capture with scapy/pyshark/NFStream, compute as many UNSW features as possible (approximations of the `ct_*` counters over a sliding window), score with the existing model.
B. Retrain a second model on the subset of UNSW features that a local exporter can compute faithfully; use it only in Live mode; report its accuracy separately.
C. Hybrid: A for features that match, B-style imputation or masking for the rest; quantify the damage.
D. Replay real captured flows through the same exporter to validate against ground truth we generate (benign browsing + a scripted port scan/hping/nmap on localhost or a lab VM).

## Hard constraints
- Capture only the user's own machine; flow metadata only (no payloads, no content); never send captured data off the machine; Live is opt-in with a visible indicator.
- Capture needs privileges (CAP_NET_RAW) and runs as a small separate agent, not inside the web containers. On the EC2 deployment Live mode is unavailable (replay only); say so.
- Domain shift is real: UNSW-NB15 testbed traffic (2015, synthetic attacks) vs a modern laptop (QUIC/TLS 1.3, CDNs, DNS-over-HTTPS). The model will likely flag benign traffic. The design must include a way to measure and show this honestly (and possibly per-user baseline calibration or a "learning" period).
- Linux (Arch) laptop; Python 3.12; Angular front end talks to PHP; PHP forwards to the ML service; the agent posts flows to an ingest endpoint.

## Questions
1. Which UNSW features can be computed faithfully, approximately, or not at all? Give a table.
2. Pick A, B, C or D with justification; what accuracy claim is defensible?
3. Agent design: process model, window length, flow timeout, privilege handling, packaging (one script + systemd-less run command), CPU/memory budget.
4. How to validate: scripted benign and attack traffic against a safe target (own localhost / a VM), metrics, what to put in the paper's limitations.
5. Privacy and safety statement for the paper and the UI.
6. How should the UI show uncertainty when features are approximated?

## What I need back
A **Decision note**: chosen approach, feature-mapping table, agent architecture and API contract with `/ingest`, validation plan, caveats text for the paper, and a build order for the assistant (execution assistant).
