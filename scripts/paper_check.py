"""Check both papers against docs/context/04_PAPER_GUIDELINES.md: word counts per section, no bullets, discussion without citations or subsections,
required headings, Table 1 in Related Work, 30-35 references, every cited key present in refs.bib.  Run: .venv/bin/python scripts/paper_check.py"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"intro": (800, 1000), "related": (1200, 1800)}
ok = True


def words(tex: str) -> int:
    t = re.sub(r"%.*", "", tex)
    t = re.sub(r"\\begin\{(table\*?|figure\*?|tikzpicture|equation\*?|align\*?)\}.*?\\end\{\1\}", " ", t, flags=re.S)
    t = re.sub(r"\\(cite|ref|label|input)\{[^}]*\}", " ", t)
    t = re.sub(r"\$[^$]*\$", " X ", t)
    t = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", t)
    t = re.sub(r"[{}]", " ", t)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-.,%]*", t))


for n in (1, 2):
    d = ROOT / f"paper/paper{n}"
    print(f"== Paper {n}")
    cited = set()
    for f in sorted((d / "sections").glob("*.tex")):
        t = f.read_text()
        w = words(t)
        flag = ""
        key = f.stem
        if key in LIMITS and not (LIMITS[key][0] <= w <= LIMITS[key][1]):
            flag = f"  <-- OUT OF RANGE {LIMITS[key]}"
            ok = False
        print(f"  {f.name:16s} {w:5d} words{flag}")
        if re.search(r"\\begin\{(itemize|enumerate|description)\}", t):
            print("   BULLETS in", f.name)
            ok = False
        for m in re.finditer(r"\\cite[a-z]*\{([^}]*)\}", t):
            cited.update(k.strip() for k in m.group(1).split(","))
        if key == "discussion":
            if "\\cite" in t or "\\subsection" in t:
                print("   DISCUSSION has a citation or subsection")
                ok = False
        if re.search(r"\[(ABSTRACT|RESULTS|DISCUSSION|CONCLUSION) PENDING|TODO\(results\)", t):
            print("   PENDING marker in", f.name)
            ok = False
    main = (d / "main.tex").read_text()
    if "PENDING" in main:
        print("   PENDING marker in main.tex")
        ok = False
    secs = (d / "sections" / "system.tex").read_text()
    if "System Architecture, DevOps Pipeline and Reproducibility" not in secs:
        print("   missing DevOps heading")
        ok = False
    if "Limitations and Future Work" not in (d / "sections" / "limits.tex").read_text():
        print("   missing Limitations heading")
        ok = False
    rel = (d / "sections" / "related.tex").read_text()
    if "Table 1" not in rel and "tab:related" not in rel and "tab:compare" not in rel and "\\begin{table" not in rel:
        print("   no table in related work")
        ok = False
    bib = (d / "refs.bib").read_text()
    keys = set(re.findall(r"^@\w+\{([^,]+),", bib, flags=re.M))
    print(f"  references in bib: {len(keys)}; cited: {len(cited)}; cited but missing: {sorted(cited - keys)}; in bib but never cited: {sorted(keys - cited)}")
    if not 30 <= len(keys) <= 35 or cited - keys:
        ok = False
    body = "\n".join(p.read_text() for p in (d / "sections").glob("*.tex"))
    if "tikzpicture" not in body:
        print("   no framework diagram (tikz) found")
        ok = False
print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
