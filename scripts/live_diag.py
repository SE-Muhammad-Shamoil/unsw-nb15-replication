#!/usr/bin/env python3
"""Diagnose the lab: bring it up through the wrapper, show addresses and routes inside the namespace (ns-run), run one benign ping,
then take it down. Only the five installed wrappers are used."""
import subprocess

W = "/usr/local/lib/ids-lab/"


def run(*cmd):
    r = subprocess.run(list(cmd), capture_output=True, text=True)
    print("$", " ".join(cmd), "-> exit", r.returncode)
    print(r.stdout[-1500:], r.stderr[-800:], flush=True)


run("sudo", W + "netns_down.sh")
run("sudo", W + "netns_up.sh")
run("sudo", W + "ns-run", "ip", "-br", "addr")
run("sudo", W + "ns-run", "ip", "route")
run("sudo", W + "ns-run", "ping", "-c", "1", "-W", "1", "10.77.0.1")
run("sudo", W + "netns_down.sh")
