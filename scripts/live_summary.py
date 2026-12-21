"""Summarise the scored lab runs of one live_session pilot: flows, verdict shares and recall/false-alarm per script.
Ground truth is by construction (attacker 10.77.0.2, benign client 10.77.0.3). Writes results/live/session_summary.csv."""
import csv, glob, json, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
prefix = sys.argv[1] if len(sys.argv) > 1 else "pilot-20261221-135452"
agg = defaultdict(Counter); runs = defaultdict(int); pk = defaultdict(int)
for f in sorted(glob.glob(str(ROOT / f"results/live/runs/{prefix}-*[0-9].jsonl"))):
    rows = [json.loads(l) for l in open(f)]
    head, flows = rows[0], rows[1:]
    s = head["script"]; runs[s] += 1; pk[s] += head["stats"]["pkts_seen"]
    for r in flows:
        a = agg[s]; a["flows"] += 1; a[r["truth"]] += 1; a["v_" + r["verdict"]] += 1
        a[f'{r["truth"]}_{r["verdict"]}'] += 1
cols = ["script", "runs", "flows", "attack_flows", "benign_flows", "attack_flagged", "attack_review", "benign_flagged", "benign_review"]
out = ROOT / "results/live/session_summary.csv"
with open(out, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(cols)
    for s in sorted(agg):
        a = agg[s]
        w.writerow([s, runs[s], a["flows"], a["attack"], a["benign"], a["attack_attack"], a["attack_review"], a["benign_attack"], a["benign_review"]])
print(open(out).read())
