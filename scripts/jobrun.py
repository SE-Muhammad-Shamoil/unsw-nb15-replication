#!/usr/bin/env python3
"""Run long jobs detached and wait for them without spending any LLM tokens.

    scripts/jobrun.py start NAME -- COMMAND ARGS...   start detached (survives the shell and the the assistant session)
    scripts/jobrun.py wait NAME [--timeout SECONDS]   block until the job ends; print exit code and log tail
    scripts/jobrun.py status [NAME]                   one line per job (or one job as JSON)
    scripts/jobrun.py tail NAME [-n 30]               last lines of the log

Why: a model that polls a job burns usage limit on every poll. Instead, start the job with `start`, then run
`wait NAME` as a background shell task (the assistant's shell tool with run_in_background=true) and end the turn:
the harness wakes the session when `wait` exits, i.e. when the job finished. No polling, no model tokens, no
external API. State lives in `.jobs/` (git-ignored): NAME.json (status), NAME.log (stdout+stderr).
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / ".jobs"


def _paths(name: str):
    return JOBS / f"{name}.json", JOBS / f"{name}.log"


def _write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, path)


def _read(name: str) -> dict | None:
    p, _ = _paths(name)
    return json.loads(p.read_text()) if p.exists() else None


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _effective(name: str) -> dict | None:
    """Status, correcting 'running' when the supervisor died without writing the end state."""
    s = _read(name)
    if s and s["status"] == "running" and not _alive(s["supervisor_pid"]):
        s.update(status="lost", note="supervisor process is gone (reboot or kill); relaunch (runs are resumable)")
    return s


def cmd_start(a) -> int:
    JOBS.mkdir(exist_ok=True)
    cur = _effective(a.name)
    if cur and cur["status"] == "running":
        print(f"job {a.name} already running (pid {cur['supervisor_pid']})", file=sys.stderr)
        return 2
    sp, lp = _paths(a.name)
    cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
    if not cmd:
        print("no command given", file=sys.stderr)
        return 2
    log = open(lp, "ab")
    sup = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "_supervise", a.name, "--", *cmd],
        stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=ROOT, start_new_session=True,
    )
    for _ in range(50):  # wait for the supervisor to record itself
        s = _read(a.name)
        if s and s.get("supervisor_pid") == sup.pid:
            break
        time.sleep(0.1)
    print(f"started {a.name} (pid {sup.pid}); log: {lp.relative_to(ROOT)}")
    return 0


def cmd_supervise(a) -> int:
    cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
    sp, lp = _paths(a.name)
    t0 = time.time()
    st = {"name": a.name, "cmd": cmd, "status": "running", "supervisor_pid": os.getpid(), "started": t0}
    _write(sp, st)
    try:
        rc = subprocess.call(cmd, cwd=ROOT)
    except Exception as e:  # noqa: BLE001
        print(f"jobrun: could not run command: {e}", file=sys.stderr)
        rc = 127
    st.update(status="done" if rc == 0 else "failed", exit_code=rc, ended=time.time(), seconds=round(time.time() - t0, 1))
    _write(sp, st)
    if shutil.which("notify-send"):
        subprocess.call(["notify-send", "-a", "jobrun", f"job {a.name} {st['status']}", f"exit {rc} after {st['seconds']}s"])
    return rc


def _tail(lp: Path, n: int) -> str:
    if not lp.exists():
        return ""
    return "".join(lp.read_text(errors="replace").splitlines(keepends=True)[-n:])


def cmd_wait(a) -> int:
    t0 = time.time()
    while True:
        s = _effective(a.name)
        if s is None:
            print(f"no such job: {a.name}", file=sys.stderr)
            return 2
        if s["status"] != "running":
            break
        if a.timeout and time.time() - t0 > a.timeout:
            print(f"job {a.name} still running after {a.timeout}s (it keeps running); run wait again")
            return 3
        time.sleep(a.interval)
    _, lp = _paths(a.name)
    print(f"JOB {a.name}: {s['status'].upper()} exit={s.get('exit_code')} seconds={s.get('seconds')} {s.get('note', '')}")
    print("--- last log lines ---")
    print(_tail(lp, a.lines), end="")
    return 0 if s["status"] == "done" else 1


def cmd_status(a) -> int:
    if a.name:
        s = _effective(a.name)
        print(json.dumps(s, indent=2) if s else f"no such job: {a.name}")
        return 0 if s else 2
    for p in sorted(JOBS.glob("*.json")):
        s = _effective(p.stem)
        el = (s.get("ended") or time.time()) - s["started"]
        print(f"{s['name']:28s} {s['status']:8s} exit={s.get('exit_code')} {el:8.0f}s  {' '.join(s['cmd'])[:70]}")
    return 0


def cmd_tail(a) -> int:
    print(_tail(_paths(a.name)[1], a.n), end="")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nm in ("start", "_supervise"):
        p = sub.add_parser(nm)
        p.add_argument("name")
        p.add_argument("command", nargs=argparse.REMAINDER)
    p = sub.add_parser("wait"); p.add_argument("name"); p.add_argument("--timeout", type=float, default=0)
    p.add_argument("--interval", type=float, default=5); p.add_argument("--lines", type=int, default=15)
    p = sub.add_parser("status"); p.add_argument("name", nargs="?")
    p = sub.add_parser("tail"); p.add_argument("name"); p.add_argument("-n", type=int, default=30)
    a = ap.parse_args()
    return {"start": cmd_start, "_supervise": cmd_supervise, "wait": cmd_wait, "status": cmd_status, "tail": cmd_tail}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
