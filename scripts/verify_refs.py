"""Fetch every reference from its source (Crossref by DOI, arXiv API by id) and write paper/references.json + references_check.csv.
The bibliography in the papers is generated from these verified records, never typed by hand."""
import csv, json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFS = [  # key, kind, id, short note on why it is cited
    ("mohale2025", "doi", "10.3389/fcomp.2025.1520741", "replicated paper"),
    ("moustafa2015", "doi", "10.1109/MilCIS.2015.7348942", "dataset paper (required citation)"),
    ("moustafa2016", "doi", "10.1080/19393555.2015.1125974", "dataset paper (required citation)"),
    ("moustafa2017geo", "doi", "10.1109/TBDATA.2017.2715166", "dataset paper (required citation)"),
    ("sarhan2020", "arxiv", "2011.09144", "dataset paper (required citation)"),
    ("sarhan2022", "arxiv", "2108.12732", "TTL features dominate UNSW-NB15"),
    ("campos2026", "arxiv", "2611.36399", "validation practices for ML NIDS"),
    ("berhili2027", "doi", "10.1016/j.cose.2026.105218", "evaluation protocols (not read in full)"),
    ("chen2016", "doi", "10.1145/2939672.2939785", "XGBoost"),
    ("prokhorenkova2018", "arxiv", "1706.09516", "CatBoost"),
    ("pedregosa2011", "arxiv", "1201.0490", "scikit-learn"),
    ("lundberg2017", "arxiv", "1705.07874", "SHAP"),
    ("sommer2010", "doi", "10.1109/SP.2010.25", "ML for intrusion detection in practice"),
]

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "unsw-nb15-replication/1.0 (coursework; mailto:none)"})
    return urllib.request.urlopen(req, timeout=30).read()

def initials(given):
    return " ".join(p[0] + "." for p in re.split(r"[\s-]+", given.strip()) if p)

out, rows = {}, []
for key, kind, ident, why in REFS:
    rec, status = None, "NOT FOUND"
    try:
        if kind == "doi":
            m = json.loads(get("https://api.crossref.org/works/" + urllib.parse.quote(ident)))["message"]
            authors = [f"{initials(a.get('given',''))} {a.get('family','')}".strip() for a in m.get("author", [])]
            yr = (m.get("issued", {}).get("date-parts") or [[None]])[0][0]
            rec = dict(authors=authors, title=re.sub(r"<[^>]+>", "", m["title"][0]), venue=re.sub(r"&amp;", "&", (m.get("container-title") or [""])[0]),
                       year=yr, volume=m.get("volume", ""), pages=m.get("page", "") or m.get("article-number", ""), doi=ident)
        else:
            x = get(f"http://export.arxiv.org/api/query?id_list={ident}").decode()
            e = re.search(r"<entry>(.*?)</entry>", x, re.S).group(1)
            title = re.sub(r"\s+", " ", re.search(r"<title>(.*?)</title>", e, re.S).group(1)).strip()
            names = re.findall(r"<name>(.*?)</name>", e)
            authors = [f"{initials(' '.join(n.split()[:-1]))} {n.split()[-1]}" for n in names]
            yr = int(re.search(r"<published>(\d{4})", e).group(1))
            rec = dict(authors=authors, title=title, venue=f"arXiv:{ident}", year=yr, volume="", pages="", doi="")
        status = "VERIFIED"
    except Exception as ex:
        status = f"FAILED: {ex}"
    out[key] = rec
    rows.append([key, kind, ident, status, (rec or {}).get("title", ""), (rec or {}).get("year", ""), why])
    time.sleep(0.4)

Path(ROOT / "paper").mkdir(exist_ok=True)
(ROOT / "paper" / "references.json").write_text(json.dumps(out, indent=1))
with open(ROOT / "paper" / "references_check.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["key", "source", "id", "status", "title_from_source", "year", "cited_for"]); w.writerows(rows)
for r in rows: print(r[0], r[3], "|", r[4][:70], r[5])
