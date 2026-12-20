#!/usr/bin/env python3
"""Wake-up alarm (no LLM): at the given local time, play a loud tone and show critical notifications every 20 s until
`.autopilot/awake` exists (touch it, or press Ctrl-C). Standard library only.
    python3 scripts/wake_alarm.py --at "2026-12-21 10:30" [--dry-run]
Run it under `systemd-inhibit --what=sleep:idle` so the laptop does not suspend while waiting."""
import argparse, datetime as dt, math, os, shutil, struct, subprocess, sys, time, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AWAKE = ROOT / ".autopilot" / "awake"
WAV = ROOT / ".autopilot" / "alarm.wav"

def make_wav():
    rate = 22050; frames = []
    for beep in range(4):
        for i in range(int(rate * 0.35)):
            frames.append(int(30000 * math.sin(2 * math.pi * (880 if beep % 2 == 0 else 1175) * i / rate)))
        frames += [0] * int(rate * 0.15)
    with wave.open(str(WAV), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", s) for s in frames))

def player():
    for p, a in (("pw-play", []), ("paplay", []), ("aplay", ["-q"]), ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]), ("mpv", ["--no-video", "--really-quiet"])):
        if shutil.which(p):
            return [p, *a]
    return None

def loud():
    for cmd in (["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.8"],
                ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"], ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "80%"]):
        if shutil.which(cmd[0]):
            subprocess.call(cmd, stderr=subprocess.DEVNULL)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--at", required=True); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    at = dt.datetime.fromisoformat(a.at.replace(" ", "T")).timestamp()
    pl = player(); make_wav()
    print(f"alarm at {a.at}; player={pl}; notify-send={bool(shutil.which('notify-send'))}", flush=True)
    if a.dry_run:
        return 0 if pl else 1
    while time.time() < at and not AWAKE.exists():
        time.sleep(20)
    n = 0
    while not AWAKE.exists():
        n += 1
        loud()
        if shutil.which("notify-send"):
            subprocess.call(["notify-send", "-u", "critical", "-a", "WAKE UP", "WAKE UP (10:30)", "Open the assistant app and say: continue. Stop this alarm: touch .autopilot/awake"])
        if pl:
            subprocess.call([*pl, str(WAV)], stderr=subprocess.DEVNULL)
        print(f"alarm round {n}", flush=True)
        time.sleep(15)
    return 0

if __name__ == "__main__":
    sys.exit(main())
