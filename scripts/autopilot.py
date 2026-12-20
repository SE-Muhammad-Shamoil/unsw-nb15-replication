#!/usr/bin/env python3
"""Free autopilot: runs queued jobs when their dependencies appear, guards RAM, raises alerts, wakes the chat.

No LLM is involved (standard library only). It exists so that work continues while the the assistant usage limit is
exhausted. State lives in `.autopilot/` (git-ignored); jobs are started through `scripts/jobrun.py`.

    scripts/autopilot.py add NAME --after-file PATH ... --after-job JOB ... -- COMMAND ARGS   queue a job
    scripts/autopilot.py run [--wake-at ISO8601 --wake-cmd 'CMD'] [--ram-low-mb 500]          the daemon (use `jobrun start`)
    scripts/autopilot.py status                                                                queue, jobs, RAM, alerts
    scripts/autopilot.py wait-alert [--timeout S]                                              block until a NEW alert (run in
                                                                                               the background: wakes a session)
A queued job starts when every --after-file exists and every --after-job is `done`. If a dependency job fails or is
lost, the queued job is marked `blocked` and an alert is written. RAM guard: when MemAvailable < --ram-low-mb the
largest job started via jobrun is paused (SIGSTOP, never killed) and resumed above --ram-ok-mb. Watchdog: alerts on
failed/lost jobs and on running jobs whose log has not changed for --stale-min minutes. `--wake-at` runs `--wake-cmd`
once at that time (for example a headless assistant after a usage-limit reset). The daemon writes
`.autopilot/heartbeat`; `scripts/failsafe.sh` restarts it if the heartbeat goes stale.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / ".autopilot"
JOBS = ROOT / ".jobs"
PY = sys.executable
JOBRUN = str(ROOT / "scripts" / "jobrun.py")
Q, ALERTS, HB, STATE = HOME / "queue.json", HOME / "alerts.log", HOME / "heartbeat", HOME / "state.json"


def now() -> float:
    return time.time()


def load(p: Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return default


def save(p: Path, data) -> None:
    HOME.mkdir(exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, p)


def alert(msg: str) -> None:
    HOME.mkdir(exist_ok=True)
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}"
    with open(ALERTS, "a") as f:
        f.write(line + "\n")
    print("ALERT", line, flush=True)
    try:
        subprocess.call(["notify-send", "-a", "autopilot", "autopilot alert", msg], stderr=subprocess.DEVNULL)
    except OSError:
        pass


def job_status(name: str) -> str | None:
    p = JOBS / f"{name}.json"
    if not p.exists():
        return None
    s = load(p, None)
    if not s:
        return None
    if s["status"] == "running":
        try:
            os.kill(s["supervisor_pid"], 0)
        except OSError:
            return "lost"
    return s["status"]


def meminfo_mb() -> dict:
    d = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, v = line.split(":", 1)
        d[k] = int(v.split()[0]) // 1024
    return d


def descendants(pid: int) -> list[int]:
    out = [pid]
    try:
        kids = subprocess.check_output(["pgrep", "-P", str(pid)], text=True).split()
    except subprocess.CalledProcessError:
        return out
    for k in kids:
        out += descendants(int(k))
    return out


def rss_mb(pid: int) -> int:
    try:
        return int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 2**20
    except OSError:
        return 0


def running_jobs() -> list[dict]:
    res = []
    for p in JOBS.glob("*.json"):
        s = load(p, None)
        if s and s["status"] == "running" and job_status(s["name"]) == "running":
            pids = descendants(s["supervisor_pid"])
            s["pids"] = pids
            s["rss"] = sum(rss_mb(x) for x in pids)
            res.append(s)
    return res


def signal_job(job: dict, sig: int) -> None:
    for pid in job["pids"][1:] or job["pids"]:  # children first; the supervisor only waits
        try:
            os.kill(pid, sig)
        except OSError:
            pass


def cmd_add(a) -> int:
    cmd = a.command
    q = load(Q, [])
    q = [t for t in q if t["name"] != a.name]
    q.append({"name": a.name, "after_files": a.after_file or [], "after_jobs": a.after_job or [], "cmd": cmd, "state": "waiting"})
    save(Q, q)
    print(f"queued {a.name}")
    return 0


def cmd_run(a) -> int:
    HOME.mkdir(exist_ok=True)
    state = load(STATE, {"alerted": [], "paused": [], "woke": False, "stale": {}})
    wake_at = dt.datetime.fromisoformat(a.wake_at).timestamp() if a.wake_at else None
    print(f"autopilot running (pid {os.getpid()})", flush=True)
    while True:
        HB.write_text(str(now()))
        # queue
        q = load(Q, [])
        changed = False
        for t in q:
            if t["state"] != "waiting":
                continue
            dep = [job_status(j) for j in t["after_jobs"]]
            if any(d in ("failed", "lost") for d in dep):
                t["state"] = "blocked"; changed = True
                alert(f"queued job {t['name']} blocked: dependency {t['after_jobs']} status {dep}")
            elif all(Path(ROOT / f).exists() for f in t["after_files"]) and all(d == "done" for d in dep):
                subprocess.call([PY, JOBRUN, "start", t["name"], "--", *t["cmd"]])
                t["state"] = "started"; changed = True
        if changed:
            save(Q, q)
        # job watchdog
        for p in JOBS.glob("*.json"):
            n = p.stem
            st = job_status(n)
            if st in ("failed", "lost") and n not in state["alerted"]:
                state["alerted"].append(n)
                alert(f"job {n} {st}; log: .jobs/{n}.log")
        for j in running_jobs():
            lp = JOBS / f"{j['name']}.log"
            if lp.exists() and now() - lp.stat().st_mtime > a.stale_min * 60 and state["stale"].get(j["name"]) != int(lp.stat().st_mtime):
                state["stale"][j["name"]] = int(lp.stat().st_mtime)
                alert(f"job {j['name']} log silent for {a.stale_min} min (may be fine for long fits)")
        # RAM guard
        avail = meminfo_mb()["MemAvailable"]
        jobs = running_jobs()
        if avail < a.ram_low_mb and jobs:
            big = max((j for j in jobs if j["name"] not in state["paused"]), key=lambda j: j["rss"], default=None)
            if big:
                signal_job(big, signal.SIGSTOP)
                state["paused"].append(big["name"])
                alert(f"RAM low ({avail} MB available): paused job {big['name']} (rss {big['rss']} MB); it resumes above {a.ram_ok_mb} MB")
        elif avail > a.ram_ok_mb and state["paused"]:
            for j in jobs:
                if j["name"] in state["paused"]:
                    signal_job(j, signal.SIGCONT)
            state["paused"] = []
            print(f"RAM recovered ({avail} MB): resumed paused jobs", flush=True)
        elif avail < a.ram_warn_mb:
            print(f"RAM warning: {avail} MB available", flush=True)
        # wake
        if wake_at and not state["woke"] and now() >= wake_at:
            state["woke"] = True
            alert(f"wake time reached: running wake command")
            if a.wake_cmd:
                subprocess.Popen(a.wake_cmd, shell=True, cwd=ROOT, start_new_session=True,
                                 stdout=open(HOME / "wake.log", "ab"), stderr=subprocess.STDOUT)
        save(STATE, state)
        time.sleep(a.interval)


def cmd_status(_a) -> int:
    m = meminfo_mb()
    hb = float(HB.read_text()) if HB.exists() else 0
    print(f"autopilot heartbeat: {now() - hb:.0f}s ago | RAM available {m['MemAvailable']} MB of {m['MemTotal']} MB")
    for t in load(Q, []):
        print(f"queue {t['name']:24s} {t['state']:8s} after files={t['after_files']} jobs={t['after_jobs']}")
    subprocess.call([PY, JOBRUN, "status"])
    if ALERTS.exists():
        print("--- last alerts ---")
        print("".join(ALERTS.read_text().splitlines(keepends=True)[-8:]), end="")
    return 0


def cmd_wait_alert(a) -> int:
    base = len(ALERTS.read_text().splitlines()) if ALERTS.exists() else 0
    t0 = now()
    while True:
        lines = ALERTS.read_text().splitlines() if ALERTS.exists() else []
        if len(lines) > base:
            print("NEW ALERT(S):"); print("\n".join(lines[base:]))
            return 0
        if a.timeout and now() - t0 > a.timeout:
            print("no new alert"); return 3
        time.sleep(10)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("name"); p.add_argument("--after-file", action="append")
    p.add_argument("--after-job", action="append")
    p = sub.add_parser("run"); p.add_argument("--interval", type=float, default=10); p.add_argument("--wake-at")
    p.add_argument("--wake-cmd"); p.add_argument("--ram-low-mb", type=int, default=500)
    p.add_argument("--ram-ok-mb", type=int, default=1200); p.add_argument("--ram-warn-mb", type=int, default=900)
    p.add_argument("--stale-min", type=int, default=45)
    sub.add_parser("status")
    p = sub.add_parser("wait-alert"); p.add_argument("--timeout", type=float, default=0)
    argv, cmd = sys.argv[1:], []
    if "--" in argv:
        i = argv.index("--")
        argv, cmd = argv[:i], argv[i + 1:]
    a = ap.parse_args(argv)
    a.command = cmd
    return {"add": cmd_add, "run": cmd_run, "status": cmd_status, "wait-alert": cmd_wait_alert}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
