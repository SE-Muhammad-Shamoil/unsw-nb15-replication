"""Write paper/generated/refs.bib from the verified records in paper/references.json (only keys whose status is VERIFIED).
Usage: python scripts/make_bib.py paper1|paper2   -> keys are read from \\cite{...} in paper/<name>/**/*.tex; unknown or unverified keys abort."""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
name = sys.argv[1]
refs = json.loads((ROOT / "paper/references.json").read_text())
ok = {r["key"] for r in csv.DictReader(open(ROOT / "paper/references_check.csv")) if r["status"] == "VERIFIED"}
text = "\n".join(p.read_text() for p in (ROOT / "paper" / name).rglob("*.tex"))
keys = []
for m in re.finditer(r"\\cite\{([^}]*)\}", text):
    for k in m.group(1).split(","):
        k = k.strip()
        if k and k not in keys:
            keys.append(k)
bad = [k for k in keys if k not in ok or k not in refs]
if bad:
    sys.exit(f"unverified or unknown reference keys: {bad}")


def esc(s):
    return s.replace("&", "\\&").replace("%", "\\%").replace("_", "\\_").replace("\n", " ")


out = []
for k in keys:
    r = refs[k]
    au = " and ".join(r["authors"][:6]) + (" and others" if len(r["authors"]) > 6 else "")
    venue = r["venue"]
    arx = venue.startswith("arXiv:")
    f = [f"  author = {{{esc(au)}}}", f"  title = {{{{{esc(r['title'])}}}}}", f"  year = {{{r['year']}}}"]
    if arx:
        out.append("@misc{" + k + ",\n" + ",\n".join(f + [f"  howpublished = {{{esc(venue)}}}"]) + "\n}")
    else:
        f.append(f"  journal = {{{esc(venue)}}}")
        if r.get("volume"):
            f.append(f"  volume = {{{r['volume']}}}")
        if r.get("pages"):
            f.append(f"  pages = {{{r['pages']}}}")
        if r.get("doi"):
            f.append(f"  doi = {{{r['doi']}}}")
        out.append("@article{" + k + ",\n" + ",\n".join(f) + "\n}")
d = ROOT / "paper" / name
(d / "refs.bib").write_text("\n\n".join(out) + "\n")
print(len(keys), "references written to", d / "refs.bib")
