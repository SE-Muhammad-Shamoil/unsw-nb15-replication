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
    ("guo2017", "arxiv", "1706.04599", "calibration of modern networks"),
    ("kull2019", "arxiv", "1910.12656", "Dirichlet calibration"),
    ("ovadia2019", "arxiv", "1906.02530", "uncertainty under dataset shift"),
    ("geifman2017", "arxiv", "1705.08500", "selective classification"),
    ("angelopoulos2021", "arxiv", "2107.07511", "conformal prediction introduction"),
    ("sadinle2019", "arxiv", "1609.00451", "least ambiguous set-valued classifiers"),
    ("tibshirani2019", "arxiv", "1904.06019", "conformal under covariate shift"),
    ("grinsztajn2022", "arxiv", "2207.08815", "trees vs deep learning on tabular data"),
    ("arp2022", "arxiv", "2010.09470", "dos and don'ts of ML in security"),
    ("lundberg2020", "doi", "10.1038/s42256-019-0138-9", "TreeSHAP"),
    ("ribeiro2016", "arxiv", "1602.04938", "LIME"),
    ("deyoung2020", "arxiv", "1911.03429", "ERASER comprehensiveness and sufficiency"),
    ("alvarezmelis2018", "arxiv", "1806.08049", "robustness of explanations"),
    ("hooker2019", "arxiv", "1806.10758", "remove and retrain"),
    ("adebayo2018", "arxiv", "1810.03292", "sanity checks for saliency maps"),
    ("chawla2002", "doi", "10.1613/jair.953", "SMOTE"),
    ("he2009", "doi", "10.1109/TKDE.2008.239", "learning from imbalanced data"),
    ("niculescu2005", "doi", "10.1145/1102351.1102430", "calibrated probabilities from boosting"),
    ("zadrozny2002", "doi", "10.1145/775047.775151", "isotonic calibration"),
    ("saerens2002", "doi", "10.1162/089976602753284446", "prior shift EM"),
    ("guyon2002", "doi", "10.1023/A:1012487302797", "RFE"),
    ("meinshausen2010", "arxiv", "0809.2932", "stability selection"),
    ("bouthillier2021", "arxiv", "2103.03098", "variance in ML benchmarks"),
    ("kreuzberger2023", "doi", "10.1109/ACCESS.2023.3262138", "MLOps overview"),
    ("kasongo2020", "doi", "10.1186/s40537-020-00379-6", "feature selection IDS UNSW-NB15"),
    ("ahmad2021", "doi", "10.1002/ett.4150", "ML and DL IDS survey"),
    ("axelsson2000", "doi", "10.1145/357830.357849", "base-rate fallacy"),
    ("warnecke2020", "arxiv", "1906.02108", "explanation methods in security"),
    ("mane2021", "arxiv", "2103.07110", "explainable AI for NIDS"),
    ("engelen2021", "doi", "10.1109/EuroSPW54576.2021.00002", "CICIDS2017 troubleshooting (try)"),
    ("stakhanova2007", "doi", "10.1504/IJICS.2007.012248", "taxonomy of intrusion response (try)"),
    ("shameli2014", "doi", "10.1016/j.cose.2014.04.009", "intrusion risk assessment and response taxonomy (try)"),
    ("mirkovic2004", "doi", "10.1145/997150.997156", "DDoS taxonomy"),
    ("paxson1999", "doi", "10.1016/S1389-1286(99)00112-7", "Bro"),
    ("ferguson2000", "doi", "10.17487/RFC2827", "ingress filtering RFC 2827"),
    ("auer2002", "doi", "10.1023/A:1013689704352", "multiarmed bandit"),
    ("clopper1934", "doi", "10.1093/biomet/26.4.404", "Clopper-Pearson interval"),
    ("wilson1927", "doi", "10.1080/01621459.1927.10502953", "Wilson interval"),
]

def get(url, tries=4):
    req = urllib.request.Request(url, headers={"User-Agent": "unsw-nb15-replication/1.0 (coursework; mailto:none)"})
    for i in range(tries):  # arXiv and Crossref sometimes time out: retry with a pause before declaring a failure
        try:
            return urllib.request.urlopen(req, timeout=25).read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(4 * (i + 1))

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
