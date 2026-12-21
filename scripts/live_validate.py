#!/usr/bin/env python3
"""Orchestrate lab validation runs (V2) and score recorded lab pcaps.

  python scripts/live_validate.py --dry-run [--runs 10]       print the plan, send nothing (default)
  python scripts/live_validate.py --execute --script NAME     OWNER STEP, needs sudo: run one lab script N times in the
                                                              lab namespace and write a window manifest
  python scripts/live_validate.py --score PCAP --run-id ID --script NAME --window T0 T1
                                                              offline: pcap -> exporter -> prototype model -> JSONL

Ground truth is by construction: flows whose source is the lab attacker address (10.77.0.2) are "attack", flows whose
source is the lab benign client (10.77.0.3) are "benign", others "other". Output: results/live/runs/<id>.jsonl.
Nothing here captures traffic: pcaps come from the owner's tcpdump on the lab veth (step S8/S9).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
sys.path.insert(0, str(ROOT / "capture-agent"))
sys.path.insert(0, str(ROOT / "ml-service"))
import guard  # noqa: E402

RUNS = ROOT / "results" / "live" / "runs"
IDLE_SPACING_S = 60  # >= 2 idle timeouts between runs (overridable by scripts/live_session.py for the limited pilot)

# name -> (script, ground truth, needs_sudo, extra args for the client side)
SCRIPTS = {
    "nmap_connect": ("attack_nmap_connect.py", "attack", False),
    "nmap_syn": ("attack_nmap_syn.py", "attack", True),
    "nmap_udp": ("attack_nmap_udp.py", "attack", True),
    "syn_burst": ("attack_syn_burst.py", "attack", True),
    "udp_burst": ("attack_udp_burst.py", "attack", False),
    "fuzz": ("attack_fuzz.py", "attack", False),
    "benign_http": ("benign_http.py", "benign", False),
    "benign_udp": ("benign_udp_echo.py", "benign", False),
    "benign_dns": ("benign_dns.py", "benign", False),
    "benign_ping": ("benign_ping.py", "benign", False),
}
SERVERS = {"benign_http", "benign_udp", "benign_dns"}  # need a server on the host side


def ns_cmd(script: str, extra: list[str]) -> list[str]:
    # 2026-12-21: switched to the installed root-owned wrapper (runs the command inside the lab namespace as the owner, no
    # capabilities, no route out). Scripts that need raw sockets (needs_sudo True below) cannot run through it.
    return ["sudo", "/usr/local/lib/ids-lab/ns-run", "python3", str(ROOT / "lab" / script), "--execute", *extra]


def plan_lines(names: list[str], runs: int) -> list[str]:
    lines = []
    for n in names:
        script, truth, sudo = SCRIPTS[n]
        lines.append(f"{n}: {runs} runs, ground truth '{truth}', {IDLE_SPACING_S} s idle gap between runs"
                     f"{', needs sudo (raw sockets)' if sudo else ''}; "
                     f"output {RUNS.relative_to(ROOT)}/<run-id>.jsonl")
        lines.append("    " + " ".join(ns_cmd(script, ["--role", "client"] if n in SERVERS else [])))
        if n in SERVERS:
            lines.append(f"    server first (host side): python3 lab/{script} --role server --execute --duration 120")
    return lines


def execute(name: str, runs: int, run_prefix: str) -> None:
    script, truth, _ = SCRIPTS[name]
    RUNS.mkdir(parents=True, exist_ok=True)
    manifest = RUNS / f"{run_prefix}.manifest.jsonl"
    for i in range(1, runs + 1):
        server = None
        if name in SERVERS:
            server = subprocess.Popen([sys.executable, str(ROOT / "lab" / script), "--role", "server", "--execute",
                                       "--duration", "120"])
            time.sleep(1.0)
        extra = ["--role", "client"] if name in SERVERS else []
        t0 = time.time()
        subprocess.run(ns_cmd(script, extra), check=False)
        t1 = time.time()
        if server:
            server.terminate()
        with manifest.open("a") as fh:
            fh.write(json.dumps({"run_id": f"{run_prefix}-{i:02d}", "script": name, "truth": truth,
                                 "t_start": t0, "t_end": t1}) + "\n")
        time.sleep(IDLE_SPACING_S)


def score(pcap: str, run_id: str, script: str, window: tuple[float, float] | None) -> Path:
    import flowagent
    from scoring import LiveModel
    model = LiveModel.load(ROOT / "ml-service/model/live_model.json", ROOT / "ml-service/model/live_reference.json")
    recs, stats = flowagent.process_pcap(pcap)
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f"{run_id}.jsonl"
    with out.open("w") as fh:
        fh.write(json.dumps({"run_id": run_id, "script": script, "window": window, "model_version": model.version,
                             "prototype": model.prototype, "stats": stats}) + "\n")
        for r in recs:
            if window and not (window[0] <= r["start"] <= window[1]):
                continue
            p = model.predict_calibrated(r["features"])
            truth = {guard.ATTACKER_ADDR: "attack", guard.BENIGN_ADDR: "benign"}.get(r["src"], "other")
            fh.write(json.dumps({"flow": r, "p_attack": p, "verdict": model.verdict(p), "truth": truth,
                                 "out_of_range": model.out_of_range(r["features"])}) + "\n")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--execute", action="store_true", help="OWNER STEP (sudo): really run lab scripts")
    ap.add_argument("--script", choices=sorted(SCRIPTS))
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--run-prefix", default=time.strftime("run-%Y%m%d-%H%M%S"))
    ap.add_argument("--score", metavar="PCAP")
    ap.add_argument("--run-id")
    ap.add_argument("--window", nargs=2, type=float)
    a = ap.parse_args(argv)
    try:
        runs = guard.check_count(a.runs, 20, "runs")
        if a.score:
            if not (a.run_id and a.script):
                ap.error("--score needs --run-id and --script")
            print("wrote", score(a.score, a.run_id, a.script, tuple(a.window) if a.window else None))
            return 0
        names = [a.script] if a.script else sorted(SCRIPTS)
        if a.execute and not a.dry_run:
            if not a.script:
                ap.error("--execute needs --script NAME (one script at a time)")
            execute(a.script, runs, a.run_prefix)
            return 0
        for line in plan_lines(names, runs):
            print("PLAN:", line)
        print("DRY RUN: nothing was sent, nothing was captured.")
        return 0
    except guard.GuardError as e:
        print(e, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
