#!/usr/bin/env python3
"""Lab attack: bounded UDP datagram burst (python, no root) to lab target port 9. Caps: <= 5,000 datagrams,
<= 2,000 pps. Run inside the namespace."""
import socket
import time

import guard


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--count", type=int, default=3000)
    ap.add_argument("--rate", type=int, default=1000)
    a = ap.parse_args()
    n = guard.check_count(a.count, guard.MAX_DATAGRAMS, "count")
    rate = guard.check_rate(a.rate)
    _, dst = guard.endpoints(a.mode, "attacker")
    def run():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        t0 = time.time()
        for i in range(n):
            s.sendto(b"\x00" * 64, (dst, 9))
            wait = t0 + (i + 1) / rate - time.time()
            if wait > 0:
                time.sleep(wait)
    return guard.finish(a, [f"{n} UDP datagrams of 64 B to {dst}:9 at <= {rate}/s"], run)


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
