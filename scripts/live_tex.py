#!/usr/bin/env python3
"""Turn the live lab pilot result files into LaTeX macros, a LaTeX table and a Markdown block (no typed numbers).

Reads  results/live/session_summary.csv (per-script counts), results/live/runs/<prefix>-*.jsonl (flows, out_of_range),
       results/live/runs/<prefix>*.manifest.jsonl and <prefix>.session.json (run windows, status), the pcap (time span).
Writes paper/generated/live_numbers.tex, paper/generated/live_table.tex, docs/live_pilot.md,
       and replaces the text between <!-- live-pilot:begin --> and <!-- live-pilot:end --> in README.md and docs/FINAL_SUMMARY.md
       (the same block is read by scripts/make_final_summary.py).
Usage: python3 scripts/live_tex.py [prefix]      (stdlib only)"""
import csv
import glob
import json
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "pilot-20261221-135452"
RUNS = ROOT / "results/live/runs"
NAMES = {"nmap_connect": "NmapConnect", "udp_burst": "UdpBurst", "fuzz": "Fuzz", "benign_http": "BenignHttp",
         "benign_udp": "BenignUdp", "benign_dns": "BenignDns", "benign_ping": "BenignPing"}
LABEL = {"nmap_connect": "nmap connect scan", "udp_burst": "UDP burst", "fuzz": "UDP fuzz", "benign_http": "benign HTTP",
         "benign_udp": "benign UDP echo", "benign_dns": "benign DNS", "benign_ping": "benign ping",
         "nmap_syn": "nmap SYN scan", "nmap_udp": "nmap UDP scan", "syn_burst": "SYN burst"}
ORDER = ["nmap_connect", "udp_burst", "fuzz", "benign_http", "benign_udp", "benign_dns", "benign_ping"]


def pct(a, b, d=1):
    if not b:
        return "n/a"
    v = 100.0 * a / b
    return f"{v:.2f}" if 0 < v < 0.1 and d == 1 else f"{v:.{d}f}"


# ---- per-script counts from the summary csv
S = {r["script"]: {k: int(v) if k != "script" else v for k, v in r.items()}
     for r in csv.DictReader(open(ROOT / "results/live/session_summary.csv"))}
sess = json.load(open(RUNS / f"{PREFIX}.session.json"))
not_run = sess["not_run_needs_raw_sockets"]

# ---- out-of-range counts straight from the run files
oor = Counter(); tot = Counter(); feat = Counter()
for p in sorted(glob.glob(str(RUNS / f"{PREFIX}-*[0-9].jsonl"))):
    rows = [json.loads(line) for line in open(p)]
    s = rows[0]["script"]
    model = rows[0]["model_version"]
    for r in rows[1:]:
        tot[s] += 1
        if r["out_of_range"]:
            oor[s] += 1
            feat.update(r["out_of_range"])
n_flows, n_oor = sum(tot.values()), sum(oor.values())
assert all(tot[s] == S[s]["flows"] for s in S), "run files and session_summary.csv disagree"

# ---- capture span versus run windows (explains the scripts with no scored flows)
with open(ROOT / sess["pcap"], "rb") as fh:
    fh.read(24)
    t_first = t_last = None
    while True:
        h = fh.read(16)
        if len(h) < 16:
            break
        sec, usec, caplen, _ = struct.unpack("<IIII", h)
        fh.seek(caplen, 1)
        t = sec + usec / 1e6
        t_first = t if t_first is None else t_first
        t_last = t
cap_s = t_last - t_first
outside, truncated, inside = Counter(), Counter(), Counter()
dur = {}
for r in sess["runs"]:
    s = r["script"]
    dur.setdefault(s, []).append(r["t_end"] - r["t_start"])
    if r["t_start"] > t_last:
        outside[s] += 1
    elif r["t_end"] > t_last:
        truncated[s] += 1
    else:
        inside[s] += 1
runs_total = len(sess["runs"])
runs_outside, runs_trunc = sum(outside.values()), sum(truncated.values())

M = {}
M["LivePilotModel"] = model.replace("_", r"\_")
M["LivePilotRunsPer"] = sess["runs_per_script"]
M["LivePilotRuns"] = runs_total
M["LivePilotScriptsRan"] = len(NAMES)
M["LivePilotScriptsScored"] = len(S)
M["LivePilotNotRun"] = len(not_run)
M["LivePilotGap"] = sess["gap_s"]
M["LivePilotFlows"] = n_flows
M["LivePilotAttackFlows"] = sum(v["attack_flows"] for v in S.values())
M["LivePilotBenignFlows"] = sum(v["benign_flows"] for v in S.values())
M["LiveCapSeconds"] = f"{cap_s:.0f}"
M["LiveRunsOutside"] = runs_outside
M["LiveRunsTruncated"] = runs_trunc
M["LiveDnsStartLate"] = f"{min(r['t_start'] for r in sess['runs'] if r['script'] == 'benign_dns') - t_last:.0f}"
M["LiveDnsRunSeconds"] = f"{sum(dur['benign_dns']) / len(dur['benign_dns']):.0f}"
M["LivePingRunSeconds"] = f"{max(dur['benign_ping']):.1f}"
M["LiveOorFlows"] = n_oor
M["LiveOorPct"] = pct(n_oor, n_flows)
for s, v in S.items():
    k = NAMES[s]
    M[f"Live{k}Flows"] = v["flows"]
    M[f"Live{k}Flagged"] = v["attack_flagged"] if v["attack_flows"] else v["benign_flagged"]
    M[f"Live{k}Review"] = v["attack_review"] if v["attack_flows"] else v["benign_review"]
    n = v["attack_flows"] or v["benign_flows"]
    hit = v["attack_flagged"] if v["attack_flows"] else v["benign_flagged"]
    rev = v["attack_review"] if v["attack_flows"] else v["benign_review"]
    M[f"Live{k}FlaggedPct"] = pct(hit, n)
    M[f"Live{k}FlagRevPct"] = pct(hit + rev, n)
    M[f"Live{k}Oor"] = oor[s]
benign_n = sum(S[s]["benign_flows"] for s in S)
benign_fl = sum(S[s]["benign_flagged"] for s in S)
M["LiveBenignFlagged"] = benign_fl
M["LiveBenignFlaggedPct"] = pct(benign_fl, benign_n, 0)

tex = ["% generated by scripts/live_tex.py from results/live; do not edit"]
tex += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in M.items()]
(ROOT / "paper/generated/live_numbers.tex").write_text("\n".join(tex) + "\n")

# ---- LaTeX table
rows = []
for s in ORDER:
    if s in S:
        v = S[s]
        att = v["attack_flows"] > 0
        n = v["attack_flows"] or v["benign_flows"]
        hit = v["attack_flagged"] if att else v["benign_flagged"]
        rev = v["attack_review"] if att else v["benign_review"]
        rows.append(f"{LABEL[s]} & {'attack' if att else 'benign'} & {v['runs']} & {n} & {hit} & {rev} & {oor[s]} \\\\")
    else:
        why = "no flows (see text)"
        rows.append(f"{LABEL[s]} & {'benign'} & {sess['runs_per_script']} & 0 & \\multicolumn{{3}}{{l}}{{{why}}} \\\\")
for s in not_run:
    rows.append(f"{LABEL[s]} & attack & 0 & 0 & \\multicolumn{{3}}{{l}}{{not run (raw sockets)}} \\\\")
table = ("% generated by scripts/live_tex.py; do not edit\n\\begin{tabular}{llrrrrr}\n\\toprule\n"
         "Script & Truth & Runs & Flows & Flagged & Review & Out of range \\\\\n\\midrule\n" + "\n".join(rows) +
         "\n\\bottomrule\n\\end{tabular}\n")
(ROOT / "paper/generated/live_table.tex").write_text(table)

# ---- Markdown block
nm, ud, fz, bu, bh = (S[x] for x in ("nmap_connect", "udp_burst", "fuzz", "benign_udp", "benign_http"))
md = (f"""**Limited live lab pilot (measured, 2026-12-21; descriptive, not a validation).** One machine, an isolated network namespace with no route out, synthetic lab traffic (attacker 10.77.0.2, benign client 10.77.0.3, ground truth by construction), {sess['runs_per_script']} short runs per script, the *prototype* live model `{model}` (not the paper's frozen model). No real attacks, no real network. {runs_total} runs were started for {len(NAMES)} scripts; {len(S)} scripts produced scored flows ({n_flows} flows: {M['LivePilotAttackFlows']} attack, {M['LivePilotBenignFlows']} benign).

| script | truth | runs | flows | flagged | review | any feature out of range |
|---|---|---|---|---|---|---|
""" + "\n".join(
    (f"| {LABEL[s]} | {'attack' if S[s]['attack_flows'] else 'benign'} | {S[s]['runs']} | {S[s]['attack_flows'] or S[s]['benign_flows']} | "
     f"{S[s]['attack_flagged'] if S[s]['attack_flows'] else S[s]['benign_flagged']} | "
     f"{S[s]['attack_review'] if S[s]['attack_flows'] else S[s]['benign_review']} | {oor[s]} |") for s in ORDER if s in S)
    + f"""

Negative results, stated plainly:
- **The per-flow model misses the connect scan.** Of {nm['attack_flows']} nmap-connect flows (thousands of tiny flows) only {nm['attack_flagged']} was flagged ({M['LiveNmapConnectFlaggedPct']}%) and {nm['attack_review']} sent to review; {M['LiveNmapConnectFlagRevPct']}% were flagged or reviewed, the rest were scored as normal. Fuzz ({fz['attack_flagged']} of {fz['attack_flows']} flagged) and the UDP burst ({ud['attack_flagged']} of {ud['attack_flows']}) were caught, but on very few flows.
- **All benign UDP-echo flows were flagged as attack** ({bu['benign_flagged']} of {bu['benign_flows']}); the {bh['benign_flows']} benign HTTP flows were not ({bh['benign_flagged']} flagged). Overall {benign_fl} of {benign_n} scored benign flows ({M['LiveBenignFlaggedPct']}%) were flagged.
- **Feature ranges.** {n_oor} of {n_flows} flows ({M['LiveOorPct']}%) have at least one feature outside the training range of the prototype model, so its scores here are extrapolations.
- **Gaps.** nmap_syn, nmap_udp and syn_burst were not run (they need raw sockets, which the unprivileged lab wrapper does not grant). benign_ping ran {sess['runs_per_script']} times of at most {M['LivePingRunSeconds']} s each (the ping utility needs a raw-socket capability), and its runs started after the capture ended. benign_dns produced no scored flows because the packet capture had already ended: the capture stopped {M['LiveCapSeconds']} s after it started (a time limit sized for 45 s per run, while the runs were longer), and the first DNS run started {M['LiveDnsStartLate']} s after the last captured packet. The last benign UDP-echo run was cut off by the same limit ({runs_trunc} run truncated), so it contributes fewer flows.
- **Planned, not run:** a 5-hour benign capture on the owner's own PC (pre-stated in `docs/design_live_benign_5h.md`); the 3-day, two-network study is future work.
"""
)
(ROOT / "docs/live_pilot.md").write_text(md)


def patch(path, block):
    t = path.read_text()
    b, e = "<!-- live-pilot:begin -->", "<!-- live-pilot:end -->"
    if b in t:
        head, rest = t.split(b, 1)
        tail = rest.split(e, 1)[1]
        path.write_text(head + b + "\n" + block + e + tail)
    else:
        print("no marker in", path)


patch(ROOT / "README.md", md)
patch(ROOT / "docs/FINAL_SUMMARY.md", md)
print("wrote live_numbers.tex, live_table.tex, docs/live_pilot.md;", n_flows, "flows,", n_oor, "out of range, capture", f"{cap_s:.0f}", "s")
