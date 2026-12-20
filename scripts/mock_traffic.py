"""Send mock traffic to a running backend /ingest so the live monitor has something to show.

Mock flows are real flows taken from the golden file (rows of the UNSW-NB15 test side), with made-up source addresses from
the documentation ranges (192.0.2.0/24 normal hosts, 198.51.100.0/24 attackers). Nothing touches a real network.

    python scripts/mock_traffic.py --seconds 30 --rate 4 --url http://127.0.0.1:5000
"""
import argparse
import json
import random
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rows = json.loads((ROOT / "ml-service/model/golden.json").read_text())["rows"]
normal = [r for r in rows if r["attack_cat"] == "Normal"]
attack = [r for r in rows if r["attack_cat"] != "Normal"]


def post(url, body):
    req = urllib.request.Request(url + "/ingest", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:5000")
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--rate", type=float, default=4, help="flows per second")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    end, burst_left = time.time() + a.seconds, 0
    while time.time() < end:
        if burst_left == 0 and rng.random() < 0.04:
            burst_left = 12
        if burst_left:
            r, src, burst_left = rng.choice(attack), f"198.51.100.{rng.randint(10, 12)}", burst_left - 1
        else:
            r, src = rng.choice(normal), f"192.0.2.{rng.randint(1, 40)}"
        ev = post(a.url, {"flow": r["flow"], "source": src, "truth": r["attack_cat"]})
        print(f'{ev["level"]:<8} {src:<15} p={ev["probability"]:.2f} truth={r["attack_cat"]:<14}',
              ", ".join(x["id"] for x in ev["actions"]))
        time.sleep(1 / a.rate)


if __name__ == "__main__":
    main()
