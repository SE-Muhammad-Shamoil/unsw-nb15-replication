# capture-agent

`flowagent.py`: Flowwatch's metadata-only capture agent. One file, Python standard library only (3.12+, also runs on 3.14).

## What it does
- **Exporter core** (parsing, flow table, 27 computed features, `ct_*` window): header parser (Ethernet, VLAN, Linux cooked, raw), classic pcap reader/writer, Argus-like status records. Offline: `python3 capture-agent/flowagent.py --pcap FILE --dry-run` prints one JSON record per flow.
- **Runtime** (S5): starts in **standby**. In standby the only socket is the control API on `127.0.0.1:5055`; no packet socket exists and nothing is captured. `POST /start` (from the UI, after the user accepts the consent dialog) opens one `AF_PACKET` socket per chosen interface with a kernel BPF filter (IPv4 truncated to 96 bytes, everything else truncated to the 14-byte Ethernet header so it can be counted and never read). Threads: capture, housekeeper (1 s: expiry, dead-man switch), sender (one POST per second to `http://127.0.0.1:8080/ingest/live`), control API.
- **Control API** (`127.0.0.1:5055`): `GET /status`, `POST /start {"ifaces":[...]}`, `POST /stop`, `POST /quit`. `Host` must be `127.0.0.1:5055` or `localhost:5055` (DNS rebinding), `Origin` must be `http://localhost:4200` or `http://127.0.0.1:4200` on every POST (and on GET if sent), POST bodies must be `application/json` (forces a CORS preflight). The UI can only choose among the interfaces the agent was started with.
- **Dead-man switch**: capture stops by itself 60 s after the last `GET /status`.
- It never writes a file, never listens anywhere else, refuses to run as root, refuses a `--server` that is not on this computer, ignores proxy environment variables.

## Run it
`scripts/live-agent.sh` (asks for sudo once, drops to your user with only `CAP_NET_RAW`). See `docs/handoff/03_live_build_B_NOTES.md` for the exact owner steps and checks. `scripts/fake_agent.py` runs this same runtime against a replayed pcap with no privileges (for UI checks).

## How to audit it
Only the first 96 bytes per packet reach user space, only IP and TCP/UDP/ICMP headers are parsed, payload length is derived from header length fields, and no payload byte is indexed. The raw socket is created in exactly one function (`open_packet_socket`). Tests: `tests/test_live_agent.py` (exporter, synthetic packets) and `tests/test_live_agent_runtime.py` (runtime, mocks, no privileges).
