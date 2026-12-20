#!/usr/bin/env python3
"""Lab attack: nmap TCP SYN scan (-sS, NEEDS ROOT: raw sockets) of the lab target, ports 1..N. Run inside the namespace."""
import shutil
import subprocess

import guard


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--ports", type=int, default=1024)
    ap.add_argument("--rate", type=int, default=500)
    a = ap.parse_args()
    ports = guard.check_count(a.ports, guard.MAX_PORTS, "ports")
    rate = guard.check_rate(a.rate)
    _, dst = guard.endpoints(a.mode, "attacker")
    cmd = ["nmap", "-sS", "-Pn", "-n", "-p", f"1-{ports}", "--max-rate", str(rate), dst]
    def run():
        if not shutil.which("nmap"):
            raise guard.GuardError("nmap not installed (sudo pacman -S nmap)")
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL)
    return guard.finish(a, ["exec: " + " ".join(cmd)], run)


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
