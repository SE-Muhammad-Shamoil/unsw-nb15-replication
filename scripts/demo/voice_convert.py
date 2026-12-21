"""Re-voice a narration wav into the owner's voice with OpenVoice V2 (ONNX, CPU). Run with ~/ids-tools/ovc/venv/bin/python.
  voice_convert.py SRC.wav REF.wav OUT.wav [--score]
The reference recording and the output stay on this machine (results/demo is git-ignored). --score prints the cosine similarity of
the speaker embeddings of source and output to the reference (higher = closer to the reference voice)."""
import sys
from pathlib import Path
import numpy as np, soundfile as sf
sys.path.insert(0, str(Path.home() / "ids-tools/ovc/model"))
from pipeline import OpenVoiceV2, SR  # noqa: E402
import soxr  # noqa: E402

def load(p):
    w, sr = sf.read(p, dtype="float32", always_2d=True); return w.mean(1), sr

def main():
    src, ref, out = sys.argv[1:4]
    vc = OpenVoiceV2(Path.home() / "ids-tools/ovc/model", threads=3)
    s, ssr = load(src); r, rsr = load(ref)
    y, sr = vc(s, ssr, r, rsr, seed=0)
    peak = float(np.abs(y).max()) or 1.0
    sf.write(out, y / peak * 0.9 if peak > 0.95 else y, sr)
    if "--score" in sys.argv:
        e = lambda w, k: vc.embed(soxr.resample(w, k, SR, quality="HQ") if k != SR else w).ravel()
        er, es, eo = e(r, rsr), e(s, ssr), e(y, sr)
        cs = lambda a, b: float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))
        print(f"similarity to your voice: piper {cs(es, er):.3f} -> converted {cs(eo, er):.3f}")

main()
