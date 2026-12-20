#!/usr/bin/env python3
"""Lab attack: malformed-payload 'fuzzer': random bytes of random length (seeded) to a few UDP ports of the lab
target. No exploit code. Caps: <= 5,000 datagrams. Run inside the namespace."""
import random
import socket
import time

import guard

PORTS = (53, 69, 123, 161, 1900, 5353)


def main():
    ap = guard.base_parser(__doc__)
    ap.add_argument("--count", type=int, default=2000)
    ap.add_argument("--rate", type=int, default=500)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    n = guard.check_count(a.count, guard.MAX_DATAGRAMS, "count")
    rate = guard.check_rate(a.rate)
    _, dst = guard.endpoints(a.mode, "attacker")
    def run():
        rng = random.Random(a.seed)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        t0 = time.time()
        for i in range(n):
            s.sendto(rng.randbytes(rng.randint(1, 512)), (dst, rng.choice(PORTS)))
            wait = t0 + (i + 1) / rate - time.time()
            if wait > 0:
                time.sleep(wait)
    return guard.finish(a, [f"{n} random datagrams (1-512 B, seed {a.seed}) to {dst} ports {PORTS}"], run)


if __name__ == "__main__":
    raise SystemExit(guard.main_guard(main))
