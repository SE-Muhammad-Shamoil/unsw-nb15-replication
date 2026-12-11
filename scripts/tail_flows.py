"""Feed a growing JSON-lines file of flows to /ingest (one flow object per line, UNSW-NB15 feature names).

This is the hook for real traffic: a flow exporter (for example Argus or Zeek) must first turn packets into the 42 features.
That exporter is NOT included, so only mock and file-fed flows are tested here.

    python scripts/tail_flows.py flows.jsonl --url http://127.0.0.1:5000
"""
import argparse
import json
import time
import urllib.request


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--url", default="http://127.0.0.1:5000")
    a = ap.parse_args()
    with open(a.path) as f:
        while True:
            line = f.readline()
            if not line:
                time.sleep(0.5)
                continue
            try:
                rec = json.loads(line)
                body = {"flow": rec.get("flow", rec), "source": str(rec.get("source", "file"))}
                req = urllib.request.Request(a.url + "/ingest", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                ev = json.load(urllib.request.urlopen(req, timeout=5))
                print(ev["level"], ev["source"], round(ev["probability"], 3))
            except Exception as e:  # keep tailing on bad lines
                print("skipped line:", e)


if __name__ == "__main__":
    main()
