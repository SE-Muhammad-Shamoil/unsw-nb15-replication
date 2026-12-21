"""Local speech-to-text (faster-whisper base.en, CPU) with word timestamps. Run with ~/ids-tools/stt/venv/bin/python.
  transcribe.py IN.wav OUT.json"""
import json, subprocess, sys
import numpy as np
from pathlib import Path
from faster_whisper import WhisperModel
m = WhisperModel(str(Path.home() / "ids-tools/stt/model"), device="cpu", compute_type="int8", cpu_threads=4)
audio = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout, dtype=np.float32)
segs, info = m.transcribe(audio, language="en", word_timestamps=True, vad_filter=False, beam_size=5, condition_on_previous_text=False)
out = [{"start": s.start, "end": s.end, "text": s.text.strip(),
        "words": [{"w": w.word, "s": w.start, "e": w.end} for w in s.words]} for s in segs]
Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
print(len(out), "segments", info.duration)
