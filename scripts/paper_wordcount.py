"""Word counts per section file of a paper (LaTeX markup stripped) against the instructor's limits.  Usage: python scripts/paper_wordcount.py paper1"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"intro": (800, 1000), "related": (1200, 1800)}


def words(tex):
    t = re.sub(r"%.*", "", tex)
    t = re.sub(r"\\begin\{(figure|table|tikzpicture|equation|align)\*?\}.*?\\end\{\1\*?\}", " ", t, flags=re.S)
    t = re.sub(r"\\(cite|ref|label|eqref)\{[^}]*\}", " ", t)
    t = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", t)
    t = re.sub(r"\$[^$]*\$", " ", t)
    t = re.sub(r"[{}\\]", " ", t)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-\.%,]*", t))


for p in sorted((ROOT / "paper" / sys.argv[1] / "sections").glob("*.tex")):
    w = words(p.read_text())
    lim = LIMITS.get(p.stem)
    flag = "" if not lim else ("  OK" if lim[0] <= w <= lim[1] else f"  OUT OF RANGE {lim}")
    print(f"{p.name:28s} {w:6d}{flag}")
