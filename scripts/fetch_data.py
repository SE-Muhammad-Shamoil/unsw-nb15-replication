"""Download the official UNSW-NB15 partition CSVs from a public Hugging Face mirror and verify them.

Mirror: Mireu-Lab/UNSW-NB15 (API check 2026-12-11: gated=False, private=False, license tag gpl-3.0 on the mirror;
the dataset's own terms are on the UNSW page: free for academic research, cite the required papers).
NOTE: the mirror's file names are swapped relative to the official names:
  mirror test.csv  (32,293,018 bytes) == official training-set.csv (175,341 rows)
  mirror train.csv (15,380,800 bytes) == official testing-set.csv  (82,332 rows)
The SHA-256 below was computed on the local copies; a mismatch aborts so the wrong file is never used.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://huggingface.co/datasets/Mireu-Lab/UNSW-NB15/resolve/main/"
FILES = {  # official name: (mirror name, sha256, expected bytes)
    "training-set.csv": ("test.csv", "bec7dd5ec88dc2a0ccc7a07879d338395ed7421750f675fd0339e07dfe0648fa", 32293018),
    "testing-set.csv": ("train.csv", "734fe6642edf758f7c94d7d9149426b49d202fe8e7bf0bef47392489c3c0a559", 15380800),
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(dest: str = "dataset") -> None:
    d = Path(dest)
    d.mkdir(parents=True, exist_ok=True)
    for official, (mirror, digest, size) in FILES.items():
        out = d / official
        if not (out.exists() and out.stat().st_size == size and sha256(out) == digest):
            print(f"downloading {mirror} -> {official}")
            urllib.request.urlretrieve(BASE + mirror, out)
        got = sha256(out)
        if got != digest:
            sys.exit(f"CHECKSUM MISMATCH for {official}: {got}")
        print(f"ok {official} {out.stat().st_size} bytes sha256 verified")


if __name__ == "__main__":
    main(*sys.argv[1:])
