"""Flask API for the UNSW-NB15 demo.

GET  /health
POST /predict   one flow (object) or {"flows": [...]} (max 500); ?engine=light|heavy
POST /ingest/live, GET /live/flows|status, POST /live/reset   only when LIVE_ENABLED=1 (see live.py)
POST /probe     {"flow": {...}, "feature": "sttl", "values": [..]}  -> probability per value (what-if)
Research demo only: not a production security product.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS

import re
import time

import live
from monitor import Monitor, Policy
from scoring import LightModel

HERE = Path(__file__).resolve().parent
MODEL_DIR = Path(os.environ.get("MODEL_DIR", HERE / "model"))
MAX_BATCH = 500
MAX_PROBE_VALUES = 100
ALLOWED_ORIGINS = [
    "http://localhost:4200",
    "http://127.0.0.1:4200",
    "https://se-muhammad-shamoil.github.io",
]

light = LightModel.load(MODEL_DIR / "light_model.json")
monitor = Monitor(Policy.load(MODEL_DIR / "policy.json"))
SOURCE_RE = re.compile(r"^[0-9A-Za-z.:_-]{1,64}$")

# Optional heavy model: only loaded when its weights file exists (weights are never committed to git).
heavy = None
HEAVY_PATH = MODEL_DIR / "heavy.cbm"
if HEAVY_PATH.exists():
    try:
        from catboost import CatBoostClassifier

        heavy = CatBoostClassifier()
        heavy.load_model(str(HEAVY_PATH))
    except Exception:  # catboost missing or file unreadable: behave as if no heavy model
        heavy = None

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
CORS(app, origins=ALLOWED_ORIGINS)
# Live capture endpoints: answer 403 unless LIVE_ENABLED=1 (default off; never set on the public deployment)
live_service = live.register(app, MODEL_DIR)


def error(status: int, message: str, **extra):
    return jsonify({"error": message, **extra}), status


def validate_flow(flow) -> dict[str, str]:
    """Return {field: problem}. Empty dict means the flow is valid."""
    if not isinstance(flow, dict):
        return {"_": "flow must be a JSON object"}
    problems: dict[str, str] = {}
    for name in light.numeric:
        if name not in flow:
            problems[name] = "required"
            continue
        v = flow[name]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            problems[name] = "must be a finite number"
        elif v < 0:
            problems[name] = "must be >= 0"
        elif v > 1e12:
            problems[name] = "too large"
    for name in light.categorical:
        if name not in flow:
            problems[name] = "required"
            continue
        v = flow[name]
        if not isinstance(v, str) or not v.strip() or len(v) > 64:
            problems[name] = "must be a non-empty string of at most 64 characters"
    return problems


def score(flow: dict, engine: str):
    if engine == "heavy":
        x = light.vector(flow)  # same preprocessing as the light model
        p = float(heavy.predict_proba([x])[0][1])
    else:
        p = light.predict(flow)
    return p


def pick_engine():
    engine = request.args.get("engine", "light")
    if engine not in ("light", "heavy"):
        return None, error(400, "engine must be 'light' or 'heavy'")
    if engine == "heavy" and heavy is None:
        return None, error(503, "heavy model is not installed on this server", engine="heavy")
    return engine, None


@app.get("/health")
def health():
    return jsonify(status="ok", model_version=light.version, heavy_available=heavy is not None)


@app.post("/predict")
def predict():
    engine, err = pick_engine()
    if err:
        return err
    body = request.get_json(silent=True)
    if body is None:
        return error(400, "body must be JSON")
    if isinstance(body, dict) and "flows" in body:
        flows = body["flows"]
        if not isinstance(flows, list) or not flows:
            return error(400, "flows must be a non-empty list")
        if len(flows) > MAX_BATCH:
            return error(400, f"at most {MAX_BATCH} flows per request")
        bad = {i: p for i, f in enumerate(flows) if (p := validate_flow(f))}
        if bad:
            return error(400, "invalid flow(s)", fields={str(i): p for i, p in list(bad.items())[:10]})
        out = []
        for f in flows:
            p = score(f, engine)
            out.append({"probability": p, "label": "Attack" if p >= 0.5 else "Normal", "engine": engine})
        return jsonify(results=out)
    problems = validate_flow(body)
    if problems:
        return error(400, "invalid flow", fields=problems)
    p = score(body, engine)
    resp = {"probability": p, "label": "Attack" if p >= 0.5 else "Normal", "engine": engine,
            "warnings": [f"unknown {c} value" for c in light.unknown_categories(body)]}
    if engine == "light":
        resp["top_contributions"] = light.top_contributions(body)
    return jsonify(resp)


@app.post("/probe")
def probe():
    engine, err = pick_engine()
    if err:
        return err
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error(400, "body must be a JSON object")
    flow, feature, values = body.get("flow"), body.get("feature"), body.get("values")
    problems = validate_flow(flow)
    if problems:
        return error(400, "invalid flow", fields=problems)
    if feature not in light.numeric and feature not in light.categorical:
        return error(400, "unknown feature", feature=str(feature))
    if not isinstance(values, list) or not values or len(values) > MAX_PROBE_VALUES:
        return error(400, f"values must be a list of 1 to {MAX_PROBE_VALUES} items")
    results = []
    for v in values:
        trial = dict(flow)
        trial[feature] = v
        problem = validate_flow(trial)
        if problem:
            return error(400, "invalid value", fields=problem)
        results.append({"value": v, "probability": score(trial, engine)})
    return jsonify(feature=feature, engine=engine, results=results)


@app.post("/ingest")
def ingest():
    """Score one flow, apply the response policy (dry run) and log the event. Body: {flow, source?, truth?}."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error(400, "body must be a JSON object")
    flow = body.get("flow")
    problems = validate_flow(flow)
    if problems:
        return error(400, "invalid flow", fields=problems)
    source = body.get("source", "unknown")
    if not isinstance(source, str) or not SOURCE_RE.match(source):
        return error(400, "source must be 1-64 characters: letters, digits, . : _ -")
    p = light.predict(flow)
    ev = monitor.ingest(source, p, time.time(), light.top_contributions(flow, 3), str(body.get("truth", ""))[:32])
    return jsonify(ev)


@app.get("/events")
def events():
    try:
        since = int(request.args.get("since", 0))
    except ValueError:
        return error(400, "since must be an integer")
    return jsonify(events=monitor.since(since), state=monitor.state(time.time()))


@app.post("/monitor/reset")
def monitor_reset():
    monitor.reset()
    return jsonify(status="reset")


@app.errorhandler(404)
def not_found(_):
    return error(404, "not found")


@app.errorhandler(405)
def bad_method(_):
    return error(405, "method not allowed")


@app.errorhandler(413)
def too_large(_):
    return error(413, "payload too large (limit 1 MB)")


@app.errorhandler(500)
def server_error(_):
    return error(500, "internal error")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
