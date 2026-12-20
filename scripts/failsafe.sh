#!/usr/bin/env bash
# Failsafe for scripts/autopilot.py: if its heartbeat goes stale, restart it and raise an alert (which wakes any
# session waiting on `autopilot.py wait-alert`). Start with: .venv/bin/python scripts/jobrun.py start failsafe -- scripts/failsafe.sh
cd "$(dirname "$0")/.." || exit 1
PY=.venv/bin/python
while true; do
  hb=$(cat .autopilot/heartbeat 2>/dev/null || echo 0)
  age=$(( $(date +%s) - ${hb%.*} ))
  if [ "$age" -gt 90 ]; then
    echo "$(date -Is) autopilot heartbeat stale (${age}s): restarting" >> .autopilot/alerts.log
    notify-send -a failsafe "autopilot down" "restarting" 2>/dev/null
    $PY scripts/jobrun.py start autopilot -- bash .autopilot/start.sh >/dev/null 2>&1
    sleep 30
  fi
  sleep 20
done
