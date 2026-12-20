# Running long jobs without burning usage limit

Polling a running job costs model tokens on every check. Use `scripts/jobrun.py` instead (standard library, no external API):

1. Start the job detached: `.venv/bin/python scripts/jobrun.py start NAME -- COMMAND ARGS...` (survives the shell and the the assistant session; log in `.jobs/NAME.log`).
2. Wait for it with ONE background shell task: run `.venv/bin/python scripts/jobrun.py wait NAME` with the Bash tool's `run_in_background: true`, then END THE TURN. The harness wakes the session when `wait` exits (job finished), and the output shows the exit code and the log tail. No polling, no sleeping loops, no tokens while it runs.
3. `status` lists every job; `tail NAME` shows the log; a desktop notification is sent when a job ends (if `notify-send` exists).
4. A job whose supervisor died (reboot, kill) shows as `lost`: relaunch it; the experiment engines (`scripts/p1_fit.py`, later `p2_*`) skip finished keys.

Rules for sessions: never loop `sleep` + `tail`; never poll more than once per turn; prefer a single `wait` per job batch.
