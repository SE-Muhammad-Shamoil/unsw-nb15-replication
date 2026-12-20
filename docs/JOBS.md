# Running long jobs without burning usage limit

Polling a running job costs model tokens on every check. Use `scripts/jobrun.py` instead (standard library, no external API):

1. Start the job detached: `.venv/bin/python scripts/jobrun.py start NAME -- COMMAND ARGS...` (survives the shell and the the assistant session; log in `.jobs/NAME.log`).
2. Wait for it with ONE background shell task: run `.venv/bin/python scripts/jobrun.py wait NAME` with the Bash tool's `run_in_background: true`, then END THE TURN. The harness wakes the session when `wait` exits (job finished), and the output shows the exit code and the log tail. No polling, no sleeping loops, no tokens while it runs.
3. `status` lists every job; `tail NAME` shows the log; a desktop notification is sent when a job ends (if `notify-send` exists).
4. A job whose supervisor died (reboot, kill) shows as `lost`: relaunch it; the experiment engines (`scripts/p1_fit.py`, later `p2_*`) skip finished keys.

Rules for sessions: never loop `sleep` + `tail`; never poll more than once per turn; prefer a single `wait` per job batch.

## Autopilot, watchdog, RAM guard, failsafe (added 2026-12-21)
- `scripts/autopilot.py` (daemon, no LLM): starts queued jobs when their `--after-file`/`--after-job` dependencies exist; pauses the biggest job (SIGSTOP, never kill) when `MemAvailable` < 500 MB and resumes above 1200 MB; alerts on failed/lost/silent jobs into `.autopilot/alerts.log`; runs a wake command once at `--wake-at`. Queue a job: `scripts/autopilot.py add NAME --after-file F -- cmd`. Look: `scripts/autopilot.py status`.
- `scripts/failsafe.sh`: restarts the autopilot if its heartbeat is older than 90 s and writes an alert.
- Wake a session on trouble: run `scripts/autopilot.py wait-alert` as a background Bash task and end the turn.
- Usage: sessions can read the plan limits with the `get_usage` tool (5-hour and weekly percentages). Rule: when the 5-hour limit is above ~85%, stop token-heavy work, make sure everything long is queued with jobrun/autopilot, and let the limit run out while the jobs compute.
- Started at 02:15 PKT on 2026-12-21: `failsafe` and `autopilot` jobs; wake at 05:35 PKT (`.autopilot/wake.sh` runs a headless assistant run with `.autopilot/wake_prompt.md`). Queued: `p1_confirm` (after `results/paper1/FROZEN.json` and `scripts/p1_confirm_all.sh` exist).
