"""End-to-end API checks against the running Docker Compose stack (PHP tier -> ML service -> SQLite).

    docker compose up -d --build --wait
    python3 scripts/e2e_api.py --url http://localhost:8080 --viewer-password ... --analyst-password ...

Passwords default to the DEMO_* values in .env (or .env.example). Checks, in order:
  health, unauthenticated access is refused (401), sign-in and cookie flags, prediction equals the golden
  probability, ingest creates alerts (analyst only), viewer cannot change anything (403), analyst status change
  is recorded in the alert history, prevention suggestion -> approve -> undo, CORS (allowed and foreign origin),
  and optionally (run last, they block this IP for a while):
    --check-login-throttle   repeated wrong passwords get 429
Alone, with --rate-limit N, it only checks that the per-minute limit N (the PHP service was started with
RATE_LIMIT=N) answers 429 with Retry-After and CORS headers.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "ml-service" / "model" / "golden.json"
ORIGIN = "http://localhost:4200"


def env_value(name: str) -> str | None:
    for f in (ROOT / ".env", ROOT / ".env.example"):
        if f.exists():
            for line in f.read_text().splitlines():
                if line.startswith(name + "="):
                    return line.split("=", 1)[1].split("#")[0].strip()
    return None


class Client:
    """Minimal HTTP client that keeps cookies and sends the Origin header like a browser."""

    def __init__(self, base: str):
        self.base = base
        self.cookies: dict[str, str] = {}
        self.csrf = ""

    def call(self, method: str, path: str, body=None, headers: dict | None = None, origin: str | None = ORIGIN, csrf: bool = True):
        h = dict(headers or {})
        if origin:
            h["Origin"] = origin
        if self.cookies:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if csrf and self.csrf and method not in ("GET", "HEAD", "OPTIONS"):
            h["X-CSRF-Token"] = self.csrf
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                status, headers, raw = r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            status, headers, raw = e.code, e.headers, e.read()
        for line in headers.get_all("Set-Cookie") or []:
            k, _, rest = line.split(";")[0].partition("=")
            self.cookies[k] = rest
        try:
            parsed = json.loads(raw) if raw else {}
        except ValueError:
            parsed = {}
        return status, headers, parsed

    def login(self, user: str, password: str):
        self.cookies, self.csrf = {}, ""
        status, headers, data = self.call("POST", "/api/auth/login", {"username": user, "password": password})
        if status == 200:
            self.csrf = data["csrf_token"]
        return status, headers, data


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--viewer-password", default=env_value("DEMO_VIEWER_PASSWORD"))
    ap.add_argument("--analyst-password", default=env_value("DEMO_ANALYST_PASSWORD"))
    ap.add_argument("--check-login-throttle", action="store_true")
    ap.add_argument("--rate-limit", dest="limit", type=int, default=0, help="only check the rate limit N the PHP service runs with")
    a = ap.parse_args()
    if not a.viewer_password or not a.analyst_password:
        sys.exit("demo passwords not found: pass --viewer-password and --analyst-password or create .env")
    base = a.url.rstrip("/")

    if a.limit > 0:
        anon = Client(base)
        hit = None
        # The limit is per fixed one-minute window: a burst that straddles a window boundary restarts the count,
        # so a second burst is allowed (a real limit then answers 429 inside it).
        for _attempt in range(2):
            for i in range(a.limit + 5):
                s, h, _ = anon.call("GET", "/api/auth/me")
                if s == 429:
                    hit = (i, h)
                    break
            if hit is not None:
                break
        check(f"rate limit answers 429 within {a.limit + 5} requests", hit is not None)
        check("429 carries Retry-After and a CORS header", "Retry-After" in hit[1] and hit[1].get("Access-Control-Allow-Origin") == ORIGIN, str(dict(hit[1])))
        return

    rows = json.loads(GOLDEN.read_text())["rows"]
    attack = max(rows, key=lambda r: r["proba"])
    normal = min(rows, key=lambda r: r["proba"])
    run = uuid.uuid4().hex[:6]  # unique source addresses so repeated runs do not mix up their alerts

    anon = Client(base)
    s, _, d = anon.call("GET", "/api/health")
    check("GET /api/health: PHP, database and ML service are up", s == 200 and d.get("status") == "ok" and d.get("ml_service") == "ok", str(d))
    for path in ("/api/auth/me", "/api/alerts", "/api/alerts/1", "/api/incidents", "/api/actions", "/api/suggestions"):
        s, _, _ = anon.call("GET", path)
        check(f"unauthenticated GET {path} is refused with 401", s == 401, str(s))
    s, _, _ = anon.call("POST", "/api/ingest", {"flow": attack["flow"]})
    check("unauthenticated POST /api/ingest is refused with 401", s == 401, str(s))

    s, _, _ = anon.login("analyst", "definitely-wrong")
    check("wrong password is refused with 401", s == 401, str(s))
    s, h, d = anon.login("viewer", a.viewer_password)
    cookie = h.get("Set-Cookie", "")
    check("viewer signs in; cookie is HttpOnly and SameSite", s == 200 and d["user"]["role"] == "viewer" and "HttpOnly" in cookie and "SameSite=" in cookie, f"{s} {cookie}")
    check("login answer has no password hash", "password" not in json.dumps(d["user"]).lower())

    s, _, d = anon.call("POST", "/api/predict", attack["flow"], csrf=False)
    check("POST /api/predict equals the golden probability (ML service reached through PHP)",
          s == 200 and abs(d.get("probability", -1) - attack["proba"]) < 1e-6, f"{s} {d}")
    s, _, d = anon.call("POST", "/api/predict", {"sttl": 1})
    check("POST /api/predict with missing features is refused with 400 and field details", s == 400 and "fields" in d, f"{s} {d}")

    s, _, d = anon.call("POST", "/api/ingest", {"flow": attack["flow"]})
    check("viewer cannot ingest (403)", s == 403, str(s))

    analyst = Client(base)
    s, _, d = analyst.login("analyst", a.analyst_password)
    check("analyst signs in", s == 200 and d["user"]["role"] == "analyst", f"{s} {d}")
    s, _, d = analyst.call("GET", "/api/auth/me")
    check("GET /api/auth/me returns the signed-in user", s == 200 and d["user"]["username"] == "analyst")
    s, _, _ = analyst.call("POST", "/api/ingest", {"flow": attack["flow"]}, csrf=False)
    check("state-changing request without the CSRF token is refused (403)", s == 403, str(s))

    src = f"198.51.100.{int(run, 16) % 200 + 20}"
    items = [{"flow": attack["flow"], "src": src, "dst": "203.0.113.9", "port": 443, "label": attack["attack_cat"] or "Not classified"}] * 3
    items.append({"flow": normal["flow"], "src": src + "9", "dst": "203.0.113.9", "port": 80})
    s, _, d = analyst.call("POST", "/api/ingest", {"source": f"e2e-{run}", "flows": items})
    res = d.get("results", [])
    check("POST /api/ingest scores flows and creates alerts for the flagged ones",
          s == 201 and d.get("stored") == 3 and [r["verdict"] for r in res] == ["attack"] * 3 + ["normal"] and res[3]["alert_id"] is None, f"{s} {d}")
    alert_id = res[0]["alert_id"]
    check("stored probability equals the golden probability", abs(res[0]["probability"] - attack["proba"]) < 1e-6)

    s, _, d = analyst.call("GET", f"/api/alerts?src={src}&status=Open")
    check("GET /api/alerts filters by source and status", s == 200 and d["total"] == 3 and all(x["src"] == src for x in d["alerts"]), f"{s} {d.get('total')}")
    s, _, d = analyst.call("GET", f"/api/alerts/{alert_id}")
    check("GET /api/alerts/{id} returns detail, contributions and history",
          s == 200 and d["status"] == "Open" and d["top"] and d["history"][0]["title"] == "Flow observed", str(d)[:300])

    viewer = Client(base)
    viewer.login("viewer", a.viewer_password)
    s, _, d = viewer.call("GET", f"/api/alerts/{alert_id}")
    check("viewer can read alerts", s == 200)
    s, _, d = viewer.call("PATCH", f"/api/alerts/{alert_id}", {"status": "Confirmed"})
    check("viewer cannot change an alert (403)", s == 403, f"{s} {d}")
    s, _, d = viewer.call("POST", "/api/actions/1/undo")
    check("viewer cannot undo an action (403)", s == 403, f"{s} {d}")

    s, _, d = analyst.call("PATCH", f"/api/alerts/{alert_id}", {"status": "Confirmed", "notes": "e2e check"})
    check("analyst confirms the alert", s == 200 and d["status"] == "Confirmed" and d["assignee"] == "analyst", f"{s} {d}")
    s, _, d = analyst.call("GET", f"/api/alerts/{alert_id}")
    titles = [x["title"] for x in d["history"]]
    check("status change is stored and recorded in the history", d["status"] == "Confirmed" and "Marked confirmed" in titles and "Notes updated" in titles, str(titles))
    s, _, d = analyst.call("PATCH", f"/api/alerts/{alert_id}", {"status": "Bogus"})
    check("invalid status is refused with 400", s == 400, str(s))

    s, _, d = analyst.call("GET", "/api/suggestions")
    mine = [x for x in d.get("suggestions", []) if x["src"] == src]
    check("three open alerts from one source create a block suggestion", s == 200 and len(mine) == 1, str(d)[:300])
    s, _, d = analyst.call("GET", "/api/incidents")
    check("incident for the source is listed", s == 200 and src in [x["src"] for x in d.get("incidents", [])], str(d)[:300])
    s, _, act = analyst.call("POST", f"/api/suggestions/{mine[0]['id']}/approve")
    check("analyst approves the suggestion: an action with a TTL is stored", s == 201 and act["status"] in ("Simulated", "Active") and act["ttlMs"] > 0, f"{s} {act}")
    s, _, d = analyst.call("POST", f"/api/actions/{act['id']}/undo")
    check("analyst undoes the action", s == 200 and d["status"] == "Undone", f"{s} {d}")

    s, h, _ = anon.call("OPTIONS", f"/api/alerts/{alert_id}", headers={"Access-Control-Request-Method": "PATCH"}, csrf=False)
    check("CORS preflight allows the site origin with credentials",
          s == 204 and h.get("Access-Control-Allow-Origin") == ORIGIN and h.get("Access-Control-Allow-Credentials") == "true", str(dict(h)))
    s, h, _ = anon.call("OPTIONS", "/api/alerts", headers={"Access-Control-Request-Method": "GET"}, origin="http://evil.example", csrf=False)
    check("CORS preflight does not allow a foreign origin", "Access-Control-Allow-Origin" not in h, str(dict(h)))
    s, _, _ = analyst.call("PATCH", f"/api/alerts/{alert_id}", {"status": "Open"}, origin="http://evil.example")
    check("state-changing request from a foreign origin is refused (403)", s == 403, str(s))

    s, h, _ = analyst.call("POST", "/api/auth/logout")
    s2, _, _ = analyst.call("GET", "/api/auth/me")
    check("logout ends the session", s == 204 and s2 == 401, f"{s} {s2}")

    if a.check_login_throttle:
        last = 0
        for i in range(10):
            last, _, _ = Client(base).login("viewer", f"wrong-{i}")
        check("repeated wrong passwords are throttled (429)", last == 429, str(last))

    print("all API end-to-end checks passed")


if __name__ == "__main__":
    main()
