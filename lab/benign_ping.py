#!/usr/bin/env python3
"""Benign lab traffic: ICMP echo with the system ping (source 10.77.0.3 inside the namespace). Needs no root on
most systems (ping has its own capability)."""
import shutil
import subprocess

import guard


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--count", type=int, default=50)
    a = ap.parse_args()
    n = guard.check_count(a.count, guard.MAX_REQUESTS, "count")
    src, dst = guard.endpoints(a.mode, "client")
    cmd = ["ping", "-n", "-c", str(n), "-i", "0.2"] + (["-I", src] if src else []) + [dst]
    def run():
        if not shutil.which("ping"):
            raise guard.GuardError("ping not installed")
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL)
    return guard.finish(a, ["exec: " + " ".join(cmd)], run, "client")


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
