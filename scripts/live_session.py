#!/usr/bin/env python3
"""Limited live-capture validation session (V2 pilot) on the isolated lab, through the installed sudo wrappers only.

Steps: bring the lab up (netns_up.sh, skipped if it exists), record the lab interface fl-h into results/live/pcaps/ (lab-tcpdump),
run the unprivileged lab scripts several times each inside the namespace (ns-run), take the lab down (netns_down.sh), then score
every run window offline with the prototype live model (scripts/live_validate.py --score logic).  Nothing leaves the lab:
the namespace has no route out; ground truth is by construction (attacker 10.77.0.2, benign client 10.77.0.3).
Scripts that need raw sockets (nmap_syn, nmap_udp, syn_burst) cannot run through ns-run (no capabilities) and are listed as not run.
Usage: python scripts/live_session.py --runs 3 --gap 20
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import live_validate as lv  # noqa: E402

W = "/usr/local/lib/ids-lab/"
RUN_SCRIPTS = ["nmap_connect", "udp_burst", "fuzz", "benign_http", "benign_udp", "benign_dns", "benign_ping"]
NOT_RUN = [n for n, (_, _, sudo) in lv.SCRIPTS.items() if sudo]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--gap", type=int, default=20, help="idle seconds between runs (design asks 60; shortened for the pilot, dated deviation)")
    ap.add_argument("--keep-up", action="store_true")
    a = ap.parse_args()
    lv.IDLE_SPACING_S = a.gap
    prefix = time.strftime("pilot-%Y%m%d-%H%M%S")
    (ROOT / "results/live/pcaps").mkdir(parents=True, exist_ok=True)
    pcap = ROOT / f"results/live/pcaps/{prefix}.pcap"
    up = subprocess.run(["sudo", W + "netns_up.sh"], capture_output=True, text=True)
    print(up.stdout[-400:], up.stderr[-300:], flush=True)
    if up.returncode != 0 and "already exists" not in up.stderr:
        print("ABORT: the lab could not be created (see message above). Known cause on 2026-12-21: the running kernel has no module tree "
              "(veth unavailable); reboot into the installed kernel, then rerun.", file=sys.stderr)
        return 2
    secs = len(RUN_SCRIPTS) * a.runs * (a.gap + 45) + 90
    secs = min(secs, 3600)
    cap = subprocess.Popen(["sudo", W + "lab-tcpdump", str(pcap), str(secs)], stderr=subprocess.PIPE, text=True)
    time.sleep(3)
    status = {}
    for name in RUN_SCRIPTS:
        try:
            lv.execute(name, a.runs, f"{prefix}-{name}")
            status[name] = "ran"
        except Exception as e:  # keep going: one failing script must not stop the session
            status[name] = f"failed: {e}"
        print(name, status[name], flush=True)
    time.sleep(3)
    cap.terminate()  # SIGTERM to our own sudo child; sudo relays it to tcpdump (packet-buffered, so the pcap is complete)
    try:
        cap.wait(timeout=20)
    except subprocess.TimeoutExpired:
        cap.kill()
    if not a.keep_up:
        print(subprocess.run(["sudo", W + "netns_down.sh"], capture_output=True, text=True).stdout[-300:])
    # score every run window
    scored = []
    for mf in sorted((ROOT / "results/live/runs").glob(f"{prefix}-*.manifest.jsonl")):
        for line in mf.read_text().splitlines():
            m = json.loads(line)
            out = lv.score(str(pcap), m["run_id"], m["script"], (m["t_start"] - 2, m["t_end"] + 5))
            scored.append({**m, "out": str(out.relative_to(ROOT))})
    (ROOT / f"results/live/runs/{prefix}.session.json").write_text(json.dumps(
        {"prefix": prefix, "pcap": str(pcap.relative_to(ROOT)), "runs_per_script": a.runs, "gap_s": a.gap, "status": status,
         "not_run_needs_raw_sockets": NOT_RUN, "runs": scored}, indent=1))
    print("session", prefix, "scored", len(scored), "runs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
