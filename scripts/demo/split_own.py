"""Split the owner's single recording into the 14 scene files, clean and level each one.
  python3 scripts/demo/split_own.py            (uses results/demo/own/transcript.json and the recording)
Boundaries: for each scene the largest silent gap between two spoken words near the time where the scene's first words were
transcribed. Output: results/demo/own/scenes/<scene>.wav (mono, 44.1 kHz, high-passed, lightly denoised, compressed, -16 LUFS)."""
import json, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OWN = ROOT / "results" / "demo" / "own"
SRC = Path.home() / "Downloads" / "devops-record.mp4"
ORDER = ["s1_intro", "s2_overview", "s2_try", "s2_live", "s2_alerts", "s2_prevention", "s2_results", "s2_method",
         "s3_stack", "s3_ci", "s4_paper1", "s5_paper2", "s5_live", "s6_future"]
# approximate start time of each scene after the first (seconds), from the transcript
APPROX = [25.3, 43.2, 84.7, 111.2, 126.7, 153.0, 173.9, 180.3, 214.0, 249.0, 323.7, 389.7, 420.5]

words = [w for s in json.loads((OWN / "transcript.json").read_text()) for w in s["words"]]
gaps = [(words[i]["e"], words[i + 1]["s"]) for i in range(len(words) - 1)]
cuts = [0.0]
for a in APPROX:
    near = [(g1 - g0, (g0 + g1) / 2) for g0, g1 in gaps if abs((g0 + g1) / 2 - a) <= 1.6]
    cuts.append(max(near)[1] if near else a)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(SRC)],
                           capture_output=True, text=True).stdout)
cuts.append(dur)
(OWN / "scenes").mkdir(exist_ok=True)
CHAIN = ("highpass=f=80,afftdn=nr=8:nf=-45,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,"
         "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,areverse,"
         "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,loudnorm=I=-16:TP=-1.5:LRA=7,"
         "afade=t=in:d=0.05")
for i, s in enumerate(ORDER):
    out = OWN / "scenes" / f"{s}.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{cuts[i]:.3f}", "-to", f"{cuts[i + 1]:.3f}", "-i", str(SRC),
                    "-af", CHAIN, "-ar", "44100", "-ac", "1", str(out)], check=True)
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout)
    print(f"{s:14s} {cuts[i]:7.1f}-{cuts[i + 1]:7.1f}  -> {d:5.1f}s")
