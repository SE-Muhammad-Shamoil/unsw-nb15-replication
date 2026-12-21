"""Build the demo video: facts -> narration -> Piper voice -> scene recordings -> mp4.

  python3 -I scripts/demo/build_video.py                 # DRAFT render -> results/demo/draft.mp4
  python3 -I scripts/demo/build_video.py --final         # no DRAFT badge -> results/demo/flowwatch_demo.mp4
  python3 -I scripts/demo/build_video.py --only s2_try,s4_paper1   # re-render some scenes, reuse the rest
  python3 -I scripts/demo/build_video.py --narration-only          # print the filled narration, no media

Every number spoken comes from result files, read at render time (nothing is hard-coded):
  results/paper1/tables/*.csv, results/paper2/tables/*.csv, results/replication/summary.csv, results/paper_claims.json
Heavy commands run under `nice -n 10`, one at a time. Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ROOT = HERE.parent.parent
P1 = ROOT / "results" / "paper1" / "tables"
P2 = ROOT / "results" / "paper2" / "tables"
NARRATION = ROOT / "docs" / "demo" / "narration.md"
OUT = ROOT / "results" / "demo"
WORK = OUT / "work"
PIPER = ["/home/shamoil/ids-tools/piper/venv/bin/python", "-m", "piper", "-m",
         "/home/shamoil/ids-tools/piper/en_US-lessac-medium.onnx"]

ORDER = ["s1_intro", "s2_overview", "s2_try", "s2_live", "s2_alerts", "s2_prevention", "s2_results",
         "s2_method", "s3_stack", "s3_ci", "s4_paper1", "s5_paper2", "s5_live", "s6_future"]
OWN_SCENES = OUT / "own" / "scenes"  # the owner's own recording, split and cleaned by split_own.py (used when present)
XFADE = 0.4  # seconds of cross-dissolve between scenes
CHAPTERS = {"s1_intro": "Introduction", "s2_overview": "Website · Overview", "s2_try": "Website · Try a flow",
            "s2_live": "Website · Live traffic", "s2_alerts": "Website · Alerts", "s2_prevention": "Website · Prevention",
            "s2_results": "Website · Results", "s2_method": "Website · Method", "s3_stack": "DevOps · Docker, AWS, Ansible",
            "s3_ci": "DevOps · CI/CD", "s4_paper1": "Paper 1 · Detection", "s5_paper2": "Paper 2 · Prevention",
            "s5_live": "Live capture pilot", "s6_future": "What is left"}
LEAD, TAIL = 0.4, 0.7  # seconds of video before and after the voice in every scene


# ---------------------------------------------------------------- facts (read from result files)
def rows(path: Path) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def load_facts() -> dict:
    f: dict = {}
    # base study claims
    claims = json.loads((ROOT / "results" / "paper_claims.json").read_text())["abstract_claims"]
    f["base_acc"] = f"{round(claims['accuracy'] * 100)}%"
    f["base_fpr"] = f"{round(claims['fpr'] * 100)}%"
    # our replication (XGBoost, official split A)
    rep = next(r for r in rows(ROOT / "results" / "replication" / "summary.csv")
               if r["protocol"] == "A" and r["model"] == "xgboost")
    f["repl_fpr_A"] = float(rep["fpr"])
    f["repl_acc_A"] = float(rep["accuracy"])
    f["repl_seeds"] = int(rep["n_seeds"])
    # Paper 1 confirmatory ladder (protocol A)
    lad = {(r["protocol"], r["metric"]): r for r in rows(P1 / "ladder_summary.csv")}
    g = lambda m: float(lad[("A", m)]["mean"])  # noqa: E731
    f["conf_seeds"] = int(lad[("A", "L2_ece_raw")]["n"])
    f["ece_raw_A"], f["ece_cal_A"] = g("L2_ece_raw"), g("L2_ece_cal")
    f["band_err_A"], f["maxprob_err_A"] = g("L2_band_auto_error"), g("L2_maxprob_risk_at_band_cov")
    f["fpr95_diff"] = g("L2_fpr95_test") - g("L1_fpr95_test")
    f["fpr95_diff_pts"] = f["fpr95_diff"]
    # compact set versus random sets: parsed from the H5 verdict note (+0.1441 = 14.4 points)
    h5 = next(r for r in rows(P1 / "h_verdicts.csv") if r["id"] == "H5_pooled")
    m = re.search(r"vs random-k \+([0-9.]+)", h5["note"])
    f["randomk"] = float(m.group(1)) if m else float("nan")
    # time-to-live stress: compact set (S1) at sttl=31 on the test part, protocol A, mean over seeds
    vals = [float(r["recall"]) for r in rows(P1 / "stress.csv")
            if r["protocol"] == "A" and r["arm"] == "S1" and r["part"] == "test" and r["sttl"] == "31"]
    f["stress_recall_A"] = sum(vals) / len(vals)
    # Paper 2 (protocol A tables)
    summ = rows(P2 / "summary_A.csv")
    f["p2_streams"] = int(float(next(r for r in summ if r["cell"] == "B30" and r["policy"] == "B4")["n_streams"]))
    bg = next(r for r in summ if r["cell"] == "BG" and r["policy"] == "B4")
    f["bhbr_BG"], f["bfl_BG"] = float(bg["bhbr"]), float(bg["bfl"])
    with open(P2 / "invariants_A.csv", newline="") as fh:  # two header lines, then 'cell,,,' then one row per cell
        inv = [r for r in csv.reader(fh) if r and r[0] and r[0] != "cell" and r[1] != ""]
    f["prot_viol"] = int(sum(float(r[1]) for r in inv))
    f["max_conc"] = int(max(float(r[4]) for r in inv))
    hv = rows(P2 / "h_verdicts.csv")
    leak = next(r for r in hv if r["protocol"] == "A" and r["id"] == "H2:leakage:B30")
    f["leak_pts"] = float(leak["estimate"])
    prim = [r for r in hv if r["protocol"] == "A" and r["family"] == "primary"]
    f["p2_sup"] = sum(r["verdict"] == "SUPPORTED" for r in prim)
    f["p2_not"] = sum(r["verdict"] == "NOT SUPPORTED" for r in prim)
    rec = {r["ranker"]: r for r in rows(P2 / "recommender_A.csv")}
    f["ndcg_ours"], f["ndcg_static"] = float(rec["R-ours"]["ndcg3"]), float(rec["R-static"]["ndcg3"])
    # live benign pilot (aggregate counts only)
    agg = json.loads((ROOT / "results" / "live" / "benign5h" / "aggregate.json").read_text())
    tot: dict = {}
    for c in agg["hours"].values():
        for k, v in c["verdict"].items():
            tot[k] = tot.get(k, 0) + v
    n = sum(tot.values())
    f["live_flows"] = n
    f["live_attack"], f["live_review"], f["live_normal"] = tot["attack"] / n, tot["review"] / n, tot["normal"] / n
    f["live_unreliable"] = sum(c["low_reliability"] for c in agg["hours"].values()) / n
    f["live_hours"] = (agg["updated_epoch"] - agg["started_epoch"]) / 3600
    return f


FORMATS = {
    "raw": lambda v: str(v),
    "int": lambda v: str(int(v)),
    "pct0": lambda v: f"{float(v) * 100:.0f}%",
    "pct1": lambda v: f"{float(v) * 100:.1f}%",
    "pts1": lambda v: f"{abs(float(v)) * 100:.1f}",
    "dec2": lambda v: f"{float(v):.2f}",
    "dec3": lambda v: f"{float(v):.3f}",
    "dec1": lambda v: f"{float(v):.1f}",
}


def fill(text: str, facts: dict) -> str:
    def rep(m: re.Match) -> str:
        key, _, spec = m.group(1).partition("|")
        if key not in facts:
            raise KeyError(f"narration uses unknown fact '{key}'")
        return FORMATS[spec or "raw"](facts[key])
    return re.sub(r"\{\{\s*([^}]+?)\s*\}\}", rep, text)


def read_narration(facts: dict) -> dict[str, str]:
    raw = NARRATION.read_text()
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    parts = re.split(r"^## (\S+)\s*$", raw, flags=re.M)
    out = {}
    for i in range(1, len(parts), 2):
        body = " ".join(p.strip() for p in parts[i + 1].strip().split("\n\n"))
        out[parts[i]] = fill(" ".join(body.split()), facts)
    missing = [s for s in ORDER if s not in out]
    if missing:
        raise SystemExit(f"narration.md has no section for: {missing}")
    return out


# ---------------------------------------------------------------- media helpers
def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["nice", "-n", "10", *cmd], check=True, **kw)


def duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
                        str(path)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


VOICE_REF = ROOT / "results" / "demo" / "voice" / "ref_full.wav"  # the owner's own recording (git-ignored, stays local)
PITCH_RATIO = 140 / 184.0  # owner asked for ~140 Hz; the converted voice measures ~184 Hz median F0 (measured with an autocorrelation tracker)
OVC_PY = Path.home() / "ids-tools" / "ovc" / "venv" / "bin" / "python"


def speak(text: str, wav: Path) -> None:
    stamp = wav.with_suffix(".sha")
    use_vc = VOICE_REF.exists() and OVC_PY.exists()
    h = hashlib.sha256((text + (VOICE_REF.read_bytes()[:4096].hex() + "vc1p140" if use_vc else "")).encode()).hexdigest()
    if wav.exists() and stamp.exists() and stamp.read_text() == h:
        return
    raw = wav.with_name(wav.stem + "_piper.wav")
    run([*PIPER, "-f", str(raw if use_vc else wav)], input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if use_vc:  # re-voice into the owner's timbre (OpenVoice V2 ONNX, CPU); pace and phrasing stay Piper's
        run([str(OVC_PY), str(HERE / "voice_convert.py"), str(raw), str(VOICE_REF), str(wav)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tmp = wav.with_name(wav.stem + "_vc.wav")
        wav.replace(tmp)  # lower the pitch, keep the duration and the vocal-tract (formant) character
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-af",
             f"rubberband=pitch={PITCH_RATIO:.4f}:formant=preserved", str(wav)])
    stamp.write_text(h)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", action="store_true", help="no DRAFT badge; output flowwatch_demo.mp4")
    ap.add_argument("--only", default="", help="comma list of scene ids to (re)record; others reuse their last segment")
    ap.add_argument("--narration-only", action="store_true")
    a = ap.parse_args()

    facts = load_facts()
    narr = read_narration(facts)
    if a.narration_only:
        for s in ORDER:
            print(f"## {s}  ({len(narr[s].split())} words)\n{narr[s]}\n")
        return

    audio, seg, segav = WORK / "audio", WORK / "seg", WORK / "segav"
    for d in (audio, seg, segav, WORK / "assets"):
        d.mkdir(parents=True, exist_ok=True)

    # 1) voice, one wav per scene (cached by text hash)
    durs = {}
    for s in ORDER:
        own = OWN_SCENES / f"{s}.wav"
        if own.exists():
            import shutil
            shutil.copyfile(own, audio / f"{s}.wav")
        else:
            speak(narr[s], audio / f"{s}.wav")
        durs[s] = duration(audio / f"{s}.wav")

    # 2) paper pages from the current PDFs
    import record  # after sys.path setup
    record.prepare_paper_facts(facts, ["p1", "p2"])
    only = {x for x in a.only.split(",") if x}

    # 3) record each scene for (voice + lead + tail) seconds, one Chromium for all
    r = record.Rec(facts, draft=not a.final)
    try:
        for s in ORDER:
            T = durs[s] + LEAD + TAIL
            out_seg, out_av = seg / f"{s}.mp4", segav / f"{s}.mp4"
            sig = hashlib.sha256(json.dumps([narr[s], round(T, 1), "web4p140", "own2" if (OWN_SCENES / f"{s}.wav").exists() else "tts", (OWN_SCENES / f"{s}.wav").stat().st_mtime if (OWN_SCENES / f"{s}.wav").exists() else 0, CHAPTERS[s], not a.final, facts.get("paper_pages", {}) if s[:2] in ("s4", "s5") else 0,
                                             [facts[k] for k in ("repl_fpr_A", "base_acc", "base_fpr")] if s in ("s1_intro",) else 0,
                                             [(ROOT / p).stat().st_mtime for p in ("paper/paper1/main.pdf", "paper/paper2/main.pdf")]
                                             if s[:2] in ("s4", "s5") else 0,
                                             [(record.PUBLIC_DATA / "results.json").stat().st_mtime, record.DIST.stat().st_mtime]
                                             if s.startswith("s2") else 0]).encode()).hexdigest()
            stamp = seg / f"{s}.sig"
            if (only and s not in only and out_av.exists()) or (not only and out_av.exists() and stamp.exists() and stamp.read_text() == sig):
                print(f"[reuse] {s}", flush=True)
                continue
            print(f"[record] {s}  {T:.1f}s", flush=True)
            r.chapter = CHAPTERS[s]
            record.SCENES[s](r, T)
            r.finish(out_seg)
            # mux: silence for LEAD, then the voice; both cut to T
            run(["ffmpeg", "-y", "-loglevel", "error", "-threads", "1", "-i", str(out_seg), "-i", str(audio / f"{s}.wav"),
                 "-filter_complex", f"[1:a]aresample=44100,adelay={int(LEAD * 1000)}|{int(LEAD * 1000)},apad[a]",
                 "-map", "0:v", "-map", "[a]", "-t", f"{T:.3f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                 "-ar", "44100", "-ac", "1", str(out_av)])
            stamp.write_text(sig)
    finally:
        r.close()

    # 4) join the scenes with short cross-dissolves, fade in and out, one clean audio track
    final = OUT / ("flowwatch_demo.mp4" if a.final else "draft.mp4")
    clips = [segav / f"{s}.mp4" for s in ORDER]
    ds = [duration(c) for c in clips]
    n = len(clips)
    fc, vl, al, acc = [], "[0:v]", "[0:a]", ds[0]
    for i in range(1, n):
        off = acc - XFADE
        fc.append(f"{vl}[{i}:v]xfade=transition=fade:duration={XFADE}:offset={off:.3f}[v{i}]")
        fc.append(f"{al}[{i}:a]acrossfade=d={XFADE}:c1=tri:c2=tri[a{i}]")
        vl, al, acc = f"[v{i}]", f"[a{i}]", acc + ds[i] - XFADE
    fc.append(f"{vl}fade=t=in:st=0:d=0.6,fade=t=out:st={acc - 0.9:.3f}:d=0.9[vout]")
    fc.append(f"{al}afade=t=in:st=0:d=0.4,afade=t=out:st={acc - 0.9:.3f}:d=0.9[aout]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-threads", "2"]
    for c in clips:
        cmd += ["-i", str(c)]
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium",
            "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart", str(final)]
    run(cmd)

    # 5) render report (what numbers were spoken, from where, when)
    (OUT / ("render_report_final.json" if a.final else "render_report_draft.json")).write_text(json.dumps({
        "kind": "FINAL" if a.final else "DRAFT",
        "rendered": datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration_s": round(duration(final), 1),
        "scene_seconds": {s: round(durs[s] + LEAD + TAIL, 1) for s in ORDER},
        "facts": {k: v for k, v in facts.items() if k not in ("paper_pages", "paper_label")},
        "sources": ["results/paper1/tables/ladder_summary.csv", "results/paper1/tables/h_verdicts.csv",
                    "results/paper1/tables/stress.csv", "results/replication/summary.csv", "results/paper_claims.json",
                    "results/paper2/tables/summary_A.csv", "results/paper2/tables/invariants_A.csv",
                    "results/paper2/tables/h_verdicts.csv", "results/paper2/tables/recommender_A.csv",
                    "paper/paper1/main.pdf", "paper/paper2/main.pdf"],
    }, indent=2))
    print(f"done: {final}  ({duration(final):.0f}s)")


if __name__ == "__main__":
    main()
