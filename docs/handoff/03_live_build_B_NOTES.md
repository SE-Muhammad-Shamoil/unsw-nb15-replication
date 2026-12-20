# Live capture build notes B: S4, S5, S6 (2026-12-21)

Built by a execution assistant session from `03_live_capture_DECISION.md` section 8, after `03_live_build_NOTES.md` (S0-S3, S7). **Nothing was committed. No raw socket was opened, nothing was captured, no sudo was used.** Everything that needs privilege is tested with mocks and listed as an owner step below.
Test state at the end: `.venv/bin/python -m pytest -q` 291 passed; PHPUnit 27 tests OK and PHPStan level 6 clean (PHP 8.3 in Docker `php:8.3-cli`, project mounted, no local PHP); frontend `npm run lint` clean, `npx ng test --no-watch` 73 passed (15 files), `npx ng build` and `npx ng build --base-href /unsw-nb15-replication/` both complete with no warnings.

## What was built
### S4 service and gateway
- `ml-service/live.py`: `POST /ingest/live`, `GET /live/flows?since=`, `GET /live/status`, `POST /live/reset`. Closed schema `flowwatch.flows/1` (top-level keys, flow keys, `features` must be exactly the model's names, finite numbers 0..1e12, IPv4 addresses, string length 16, 500 flows, 1 MB). Ring buffer of 2,000 in memory only (no file is ever opened for writing; a test monkeypatches `open` and `socket`). Disabled (default) every endpoint except `/live/status` answers `403 {"error":"live_disabled"}` and the model is not even loaded; `/live/status` returns `{"enabled": false}`.
- Registered in `ml-service/app.py` (`live.register(app, MODEL_DIR)`, reads `LIVE_ENABLED`). `compose.yaml` has `LIVE_ENABLED: ${LIVE_ENABLED:-0}`, `.env.example` documents it, `start.sh --live` exports 1.
- PHP gateway: **no code change and no route entry.** `Kernel::proxy` forwards every non-`/api` path unchanged, which is the simplest faithful option. `backend-php/tests/LiveGatewayTest.php` (+ `fixtures/live_stub.php`, added to `phpunit.xml`) proves: body forwarded byte for byte (sha256 of an odd-spaced unicode body), method, path, query, content type; cookie and Authorization not forwarded; a stub `403 live_disabled` reaches the client untouched; with the service disabled no POST to `/ingest/live` or `/live/reset` is ever 2xx (the CI guard of section 7); gateway 1 MB limit gives 413.
- `tests/test_live_service.py` (35 tests): valid payload, 17 invalid-flow cases, wrong schema, extra top-level key, non-JSON, >500 flows (413), >1 MB (413), rate limit 429, disabled 403 (also through the real `app.py` with the variable unset), no disk writes/sockets, reset clears the buffer, ring bound, low reliability, frontend/service `live_reference.json` copies identical.

### S5 agent runtime (`capture-agent/flowagent.py`, 1,124 lines, stdlib only)
- `Agent` (state, queue, sender), capture thread (select + recvfrom on non-blocking AF_PACKET sockets), housekeeper (`tick()` every second: dead-man, sweep, cpu/rss), sender (1 POST per second, batches of at most 500 flows and 900 kB, exponential back-off to 30 s, requeue with a 5,000 record cap, 400/403/413 answers drop the batch), `ControlServer`/`ControlHandler` on 127.0.0.1:5055.
- Standby opens no packet socket; `/start` opens one per allowed interface; the raw socket is created in exactly one function (`open_packet_socket`), BPF attached **before** bind. Interfaces are `--iface auto` (default-route interface) or names; the UI can only pick among those; docker/br-/virbr names are refused; only Ethernet-like links (types 1, 772).
- Safety: refuses to run as root (`--allow-root` exists for tests only), refuses a `--server` that is not http on 127.0.0.1/localhost, ignores proxy environment variables, 60 s dead-man switch, packet ceiling 5,000/s with `pkts_dropped`, queue overflow drops oldest and counts, loopback `PACKET_OUTGOING` duplicates ignored.
- `scripts/live-agent.sh`: asks for sudo once, then `setpriv --reuid --regid --init-groups --inh-caps=+net_raw --ambient-caps=+net_raw --bounding-set=-all,+net_raw --no-new-privs env PYTHONDONTWRITEBYTECODE=1 python3 -I flowagent.py ...`; refuses root without `SUDO_UID` (or with `SUDO_UID=0`); `--print-command` prints the command without running anything.
- `--pcap FILE --server URL` replays a pcap to a local server without privileges (mode `replay`); `--pcap FILE --dry-run` prints the old record lines; `--dry-run --server` prints envelopes.
- `tests/test_live_agent_runtime.py` (48 tests): BPF program and its tiny interpreter, `attach_filter` bytes, filter-before-bind order, route/capability parsers, standby opens nothing, start/stop/permission/unsupported link, capture thread over a socketpair, non-IPv4 counting, dead-man with a fake clock, packet ceiling, queue overflow, retry/drop/batch cap/heartbeat, control API (rebinding hosts x 7, bad origins x 5, missing origin, content types, preflight, unknown route, wrong method, bad bodies, 413), end-to-end `--pcap` replay into a local fake server whose batches are validated by the real `live.py` validator, launcher refusals with shimmed `id`/`sudo`. Real standby run (as my user, not root): only `127.0.0.1:5055` listening, `/status` answers, `/quit` ends it; `/start` was deliberately **not** called.

### S6 frontend
- `core/capture.ts`: `AgentCaptureSource` (`kind: 'agent'`, signals `status`/`service`/`reachable`/`capturing`, `refresh`, `start`, `stop`, `attach`, `pull`), types for `/status`, `/live/status`, scored records, agent copy (consent names the interface from `/status`).
- `core/agent.service.ts`: `AgentService` (polls only while somebody `watch()`es; 2 s with an agent, 5 s searching; plain `fetch` with `credentials: 'omit'`, so no cookie or CSRF header ever goes to the agent; disabled when `HOSTED_BUILD` or `!usePhpBackend()`: no request to this computer from the hosted build).
- `MonitorService`: `startPc()` (agent if reachable, else the labelled mock), `stopCapture()`, `pcMode`, `usingAgent`, `capturing` and `captureStartedAt` **follow the agent's `/status`** (the bar shows even if the capture was started from a terminal; if the agent stops or vanishes while attached, the UI leaves "This PC" and says why), scored records mapped to `LiveFlow` with `live` extras; `flagged` is now its own list (a scan of normal flows used to push every flagged flow out of the 500-flow window).
- Live page: consent dialog and capture bar from agent state, live strip (model version, prototype badge, "21 of 42", benign alert rate "not measured yet", placeholder band), observe-only banner and KPI wording, agent panel (not running + copyable command, standby, capturing, replay badge, IPv6/non-IPv4 counters, overload %, queue drops, send errors, service-disabled hint), grouped scan rows (`core/flow-groups.ts`), masked remote addresses with a "Show full addresses" toggle (`core/addr.ts`; only on "This PC"), reliability tag and outlined low-reliability verdicts, "Attack, type unknown", flow drawer with reliability text, hatched approximated contribution bars, feature chips (Measured / dashed Approximated) and the collapsed "15 UNSW features are not measured on a PC" list (`ui/feature-chips.ts`, `core/live-features.ts`), shift gauge (`core/shift.ts`, `ui/live-panels.ts`, reference copy `frontend/public/model/live_reference.json`).
- Specs: `core/live-agent.spec.ts` (25 tests: source follows `/status`, start/stop/errors, cursor, copy for agent/mock, tiers, exclusion list, masking, grouping, PSI incl. ties, shift flag at 5 features, MonitorService with a scripted agent, hosted gating makes no request, bar follows the agent including dead-man).
- `scripts/fake_agent.py`: the real agent runtime fed by a socketpair that replays a generated pcap (web, DNS, QUIC, a SYN scan and a UDP sweep); `--make-pcap`, `--pcap`, `--speed`, `--fast` (3x, short timeouts). Status says mode `replay` and the UI shows "Replay of a recorded pcap, not a real capture".
- Screenshots (fake agent, built-in browser): `docs/handoff/ui_mockups/img/live_agent_1280_{dark_top,dark_group,dark_drawer,dark_notrunning,dark_preview_dialog,light_top,light_table}.png`, `live_agent_375_{light_top,light_table,dark_table,dark_agent}.png`. No horizontal overflow at 375 px (checked `scrollWidth`).

## Deviations and findings
1. **21 features, not 27.** The shipped model reads the 21 core features and the server requires exactly the model's names, so the agent sends `CORE_FEATURES` (21), a constant at the top of the runtime section. When Arm L replaces the model, change that list with it (the agent library still computes all 27).
2. **Contract additions** (additive): scored records also carry `start`, `end_reason`, `p_raw`, `features` (the drawer needs them); `/live/status` also returns `features`, `approx_features`, `band`, `agent`, `accepted_total`, `rejected_total`; stats accept `self_skipped`, `parse_errors`.
3. **Validation granularity:** envelope problems are 400/413 for the whole request; a bad flow (wrong feature names, negative, non-finite, bad IP...) is listed in `rejected` with a reason and the rest is accepted; if nothing is valid the answer is 400 with the same body. Rate limit: more than 20 requests in one second gives 429.
4. `level` is `"observe"` unless `LIVE_GATE_L1=1`; no gate result exists yet, so it is always observe. The UI says "Flagged as attack", not "Attacks", and hides the response count.
5. **Reliability rule:** low if at least 3 numeric features are outside the UNSW normal 1st-99th percentile (or an unseen protocol/state level), or if the largest contribution is an approximated feature. Contributions are Saabas margin contributions of the existing scorer.
6. **BPF:** non-IPv4 frames are truncated to the 14-byte Ethernet header instead of being dropped, so the IPv6/non-IP counters work without the agent ever seeing their contents. VLAN-tagged IPv4 counts as non-IP.
7. Timestamps are `time.time()` at user-space receive, not `SO_TIMESTAMP`. While capturing, an empty heartbeat batch is posted every second so the service sees the agent and the stats.
8. GET `/status` without an `Origin` header is allowed (curl); with an `Origin` it must be one of the two UI origins. POSTs always need an allowed `Origin`.
9. **Browser check used Flask directly on port 8080** (`LIVE_ENABLED=1`), not the PHP gateway: Docker Desktop was stopped when I got there (it was active earlier; I did not start or stop it; PHPUnit ran while it was up). Consequence: `/api/auth/me` gave a CORS console error (Flask has no `/api`), irrelevant to Live. The gateway pass-through is proven by `LiveGatewayTest`, not by the browser.
10. The mock preview copy now says "The capture agent is not running" (was "not installed"); `capture.spec.ts` updated. Mock addresses and the sample/replay sources are never masked; only "This PC".
11. `LiveFlow.time` is the receive time (so the volume chart and "new" highlight behave), not the flow end time. A scan arriving in one second reads "<1 s" in a group title.
12. Agent flows are not sent to `FlagIngest` (the PHP alert store scores with the 42-feature light model, and observe-only means no alerts).
13. One S2 test was edited: `--iface eth0` used to be refused as "not implemented"; it is now `--iface no-such-iface0` refused as unknown.
14. `frontend/public/model/live_reference.json` is a copy of `ml-service/model/live_reference.json` (a test fails if they differ).

**Finding (not tuned, not citable):** the prototype model scores a TCP SYN scan (RST replies or no replies) as *normal* (about 98% of probe flows), flags about 6% of 1-packet UDP probes of 8 bytes and most 400-byte UDP probes, and flags ordinary HTTPS/DNS from the fake laptop as attack or review, almost all marked low reliability, with PSI above 0.25 on all 19 numeric features. That is the domain-shift behaviour the design expects, but it also says V2 (`nmap -sS`) is unlikely to reach "8 of 10 runs alerting" with this prototype. The fake scenario's UDP sweep uses 400-byte datagrams only because the grouped row needs flagged flows to demonstrate; do not read it as a detection result.

## Owner steps (sudo and real capture; none of this was run by me)
Prerequisites: `./start.sh --live` (Flask on 5000; **note the UI talks to the PHP gateway on 8080**, so for the full stack use `LIVE_ENABLED=1 docker compose up -d --build` so the ml image contains `live.py`) and the site on `http://localhost:4200`.

1. Read the two short pieces of code that matter: `open_packet_socket` and `scripts/live-agent.sh` (`./scripts/live-agent.sh --print-command` shows the exact command without running it).
2. Start the agent in a terminal: `./scripts/live-agent.sh` (add `--iface wlan0` to pin an interface). Expected line: `standby on http://127.0.0.1:5055 ; interfaces: <iface>; capture starts only when you accept in the browser`.
3. In standby, from a second terminal, confirm nothing is open except the control port and the process has one capability only:
```bash
PID=$(pgrep -f 'capture-agent/flowagent.py' | head -1); echo $PID
ss -ltnp | grep "pid=$PID"          # only 127.0.0.1:5055
sudo ss -0pn | grep "pid=$PID" || echo "no packet socket in standby"
getpcaps $PID                        # expect: cap_net_raw=eip  (nothing else)
grep -E 'Uid|NoNewPrivs|Cap(Inh|Prm|Eff|Bnd|Amb)' /proc/$PID/status
```
   Expected: `Uid` is your uid (not 0), `NoNewPrivs: 1`, all five `Cap*` lines `0000000000002000` (bit 13 = net_raw).
4. Negative checks (must all be refused): `curl -s -X POST http://127.0.0.1:5055/start` (403 origin_required), `curl -s -H 'Host: evil.test' http://127.0.0.1:5055/status` (403 bad_host), a POST with `Origin: https://evil.test` (403), a POST without `Content-Type: application/json` (415).
5. Start capture like the UI does, with the right Origin, and confirm flows:
```bash
curl -s -X POST -H 'Origin: http://localhost:4200' -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:5055/start
curl -s http://127.0.0.1:5055/status          # state capturing; repeat within 60 s or it stops itself
curl -s http://127.0.0.1:8080/live/status      # flows > 0, agent_last_seen recent
sudo ss -0pn | grep "pid=$PID"                 # now exactly one packet socket (python3, your interface)
```
   Then open `http://localhost:4200/#/live`, choose This PC, accept: the red bar must appear and agree with `/status`.
6. Dead-man: start capture with curl as above, then do not poll `/status` for 60 s: the terminal must print `capture STOPPED (deadman: no UI poll for 60 s)`; `/status` then shows `standby`.
7. Stop and quit: `curl -s -X POST -H 'Origin: http://localhost:4200' -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:5055/stop`, then `/quit`. Afterwards `sudo ss -0pn | grep flowagent` must print nothing.
8. Tell me the outputs (especially `getpcaps`, the `Cap*` lines, the `ss` lines, flows appearing, one `lo` check: `--iface lo` and `ping -c3 127.0.0.1` should give each packet once) and I will record them here.

## Not verified
- Anything with a real raw socket: `SO_ATTACH_FILTER` through ctypes on a real kernel, bind-after-filter, `recvfrom` address tuple and `PACKET_OUTGOING` filtering on real interfaces (`lo` duplicate behaviour is only unit-tested), the `setpriv` chain, `getpcaps`/`Cap*` expectations above, `SIOCGIFADDR` local address lookup, `/sys/class/net/*/type`, default-route detection on the real routing table, CPU/RSS budget and the 5,000 pkt/s ceiling at real rates.
- The PHP gateway with a real Flask in the browser, and `docker compose` with `LIVE_ENABLED=1` (images not rebuilt).
- The hosted build was verified by specs and builds only (no run on a non-local host name).
- Keyboard and screen-reader behaviour of the grouped rows and the drawer beyond lint; Firefox and Safari; the clipboard "Copy" button.
- Flow volume chart and elapsed timer under the real page: the built-in browser pane was hidden, so timers ran throttled; the "27:xx" elapsed value in some screenshots comes from that.
- All model outputs come from the prototype and are never citable.
