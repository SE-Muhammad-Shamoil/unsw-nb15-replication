#!/usr/bin/env bash
# Starts the Flask backend (port 5000) and the Angular site (port 4200). Ctrl+C stops both.
#   ./start.sh --live   also enables the live-capture endpoints (LIVE_ENABLED=1) on THIS machine only.
#                       It starts no capture: the agent is started separately by you (scripts/live-agent.sh).
set -euo pipefail
cd "$(dirname "$0")"
if [ "${1:-}" = "--live" ]; then export LIVE_ENABLED=1; echo "Live capture endpoints enabled (LIVE_ENABLED=1)."; fi

PY=".venv/bin/python"
[ -x "$PY" ] || { echo "Missing .venv. Run: uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt Flask==3.1.3 Flask-Cors==6.0.5"; exit 1; }
[ -d frontend/node_modules ] || (cd frontend && npm ci)

echo "Starting backend on http://127.0.0.1:5000 ..."
(cd ml-service && "../$PY" app.py) &
BACK=$!
trap 'echo; echo "Stopping..."; kill $BACK 2>/dev/null || true; kill $FRONT 2>/dev/null || true' EXIT INT TERM

echo "Starting site on http://localhost:4200 ..."
(cd frontend && npx ng serve --port 4200) &
FRONT=$!
echo "Open http://localhost:4200  (Live monitor page: http://localhost:4200/#/live)"
wait
