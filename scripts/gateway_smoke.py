"""Smoke test for the PHP tier's pass-through to the Flask ML service (needs the compose stack running; services ml, php, web).

    GATEWAY_RATE_LIMIT=20 docker compose up -d --build --wait
    python3 scripts/gateway_smoke.py --url http://localhost:8080 --limit 20

Checks, in order: gateway health, pass-through of GET and POST (the prediction must equal the golden
probability, so the JSON body reached Flask intact), CORS preflight, 404 pass-through, and finally that
the rate limit answers 429 with Retry-After (run last: it blocks this IP for the rest of the minute).
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

GOLDEN = Path(__file__).resolve().parents[1] / "ml-service" / "model" / "golden.json"


def call(url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--limit", type=int, default=600, help="RATE_LIMIT the gateway was started with")
    a = ap.parse_args()
    base = a.url.rstrip("/")

    status, _, raw = call(base + "/gateway/health")
    health = json.loads(raw)
    check("gateway health is ok and sees Flask", status == 200 and health["status"] == "ok", raw.decode())
    check("gateway reports the configured limit", health["rate_limit_per_minute"] == a.limit, raw.decode())

    status, headers, raw = call(base + "/health")
    check("GET /health passes through to Flask", status == 200 and json.loads(raw)["status"] == "ok", raw.decode())
    check("gateway adds X-Gateway and X-Request-Id",
          headers.get("X-Gateway") == "php" and len(headers.get("X-Request-Id", "")) >= 8, str(headers))

    row = json.loads(GOLDEN.read_text())["rows"][0]
    status, _, raw = call(base + "/predict", "POST", row["flow"])
    got = json.loads(raw).get("probability")
    check("POST /predict through the gateway equals the golden probability",
          status == 200 and got is not None and abs(got - row["proba"]) < 1e-6, f"{status} {raw[:200]!r}")

    status, headers, _ = call(base + "/predict", "OPTIONS", headers={
        "Origin": "http://localhost:4200",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    check("CORS preflight allows the site's origin",
          status in (200, 204) and headers.get("Access-Control-Allow-Origin") == "http://localhost:4200", str(headers))

    status, _, raw = call(base + "/no-such-route")
    check("unknown path returns Flask's JSON 404", status == 404 and json.loads(raw)["error"] == "not found", raw.decode())

    if a.limit > 0:
        hit = None
        for i in range(a.limit + 5):
            status, headers, _ = call(base + "/health", headers={"Origin": "http://localhost:4200"})
            if status == 429:
                hit = (i, headers)
                break
        check(f"rate limit answers 429 within {a.limit + 5} requests", hit is not None)
        check("429 carries Retry-After and a CORS header",
              "Retry-After" in hit[1] and hit[1].get("Access-Control-Allow-Origin") == "http://localhost:4200",
              str(hit[1]))
    print("all gateway checks passed")


if __name__ == "__main__":
    main()
