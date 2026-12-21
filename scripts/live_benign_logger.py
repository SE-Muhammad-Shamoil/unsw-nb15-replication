"""Aggregate-only logger for the 5-hour benign pilot (docs/design_live_benign_5h.md).
Polls the local ML service /live/flows and keeps ONLY counts per hour: verdicts, low-reliability, top feature names,
agent stats. No address, port or per-flow record is written. Stdlib only. Stop with SIGTERM/Ctrl-C."""
import json, signal, sys, time, urllib.request
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/live/benign5h"; OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:5000"
t0 = time.time(); since = 0; hours = {}; stop = False
def get(p):
    with urllib.request.urlopen(BASE + p, timeout=10) as r: return json.load(r)
def h(): return str(int((time.time() - t0) // 3600))
def save(extra=None):
    doc = {"started_epoch": t0, "updated_epoch": time.time(), "hours": hours, "note": "counts only; no addresses"}
    if extra: doc.update(extra)
    (OUT / "aggregate.json").write_text(json.dumps(doc, indent=1))
def bye(*_):
    global stop; stop = True
signal.signal(signal.SIGTERM, bye); signal.signal(signal.SIGINT, bye)
last_stats = {}
while not stop:
    try:
        st = get("/live/status"); last_stats = {"stats": st.get("stats"), "agent": st.get("agent"), "model_version": st.get("model_version")}
        if st.get("agent_last_seen"):
            r = get(f"/live/flows?since={since}"); since = r["last_seq_id"] if not r["flows"] else max(f["seq_id"] for f in r["flows"])
            c = hours.setdefault(h(), {"flows": 0, "verdict": Counter(), "low_reliability": 0, "top_feature": Counter(), "proto": Counter()})
            if not isinstance(c["verdict"], Counter):
                c["verdict"] = Counter(c["verdict"]); c["top_feature"] = Counter(c["top_feature"]); c["proto"] = Counter(c["proto"])
            for f in r["flows"]:
                c["flows"] += 1; c["verdict"][f["verdict"]] += 1; c["proto"][str(f["proto"])] += 1
                if f["reliability"] == "low": c["low_reliability"] += 1
                if f["verdict"] != "normal" and f.get("top"): c["top_feature"][f["top"][0]["feature"]] += 1
            hours[h()] = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in c.items()}
            save(last_stats)
    except Exception as e:
        print("poll error:", type(e).__name__, file=sys.stderr)
    time.sleep(10)
save(last_stats); print("logger stopped")
