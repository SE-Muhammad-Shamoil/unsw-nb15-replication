#!/usr/bin/env python3
"""Lab attack: nmap UDP scan (-sU --top-ports N, NEEDS ROOT: raw sockets) of the lab target. Run inside the namespace."""
import shutil
import subprocess

import guard


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--top-ports", type=int, default=100)
    ap.add_argument("--rate", type=int, default=200)
    a = ap.parse_args()
    top = guard.check_count(a.top_ports, guard.MAX_PORTS, "top-ports")
    rate = guard.check_rate(a.rate)
    _, dst = guard.endpoints(a.mode, "attacker")
    cmd = ["nmap", "-sU", "-Pn", "-n", "--top-ports", str(top), "--max-rate", str(rate), dst]
    def run():
        if not shutil.which("nmap"):
            raise guard.GuardError("nmap not installed (sudo pacman -S nmap)")
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL)
    return guard.finish(a, ["exec: " + " ".join(cmd)], run)


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
