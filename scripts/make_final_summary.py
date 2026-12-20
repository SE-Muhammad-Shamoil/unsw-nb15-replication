"""Write docs/FINAL_SUMMARY.md from the result files (numbers are read, not typed)."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
vs = pd.read_csv(R / "replication/vs_paper.csv"); vs = vs[vs.protocol == "A"]
acc = vs[vs.metric == "accuracy"]
s1 = pd.read_csv(R / "gap/study1_summary.csv") if (R / "gap/study1_summary.csv").exists() else pd.DataFrame()
mon = pd.read_csv(R / "monitor/summary.csv").set_index("variant")
base = pd.read_csv(R / "replication/summary.csv"); bA = base[base.protocol == "A"].set_index("model")
site = json.loads((ROOT / "frontend/public/data/results.json").read_text())
n_match = int((acc.verdict == "consistent").sum())
acc1 = s1[s1.metric == "accuracy"] if len(s1) else s1
seeds_txt = "; ".join(f"{m} {p}: {int(n)} seeds" for (m, p), n in acc1.groupby(["model", "protocol"]).n_seeds.max().items()) if len(acc1) else "no results"
tested = acc1[(acc1.n_seeds >= 5) & acc1.lo.notna()] if len(acc1) else acc1
differ = tested[tested.verdict.str.startswith("TTL removal differs")] if len(tested) else tested
S, C = mon.loc["shipped policy"], mon.loc["block after 2nd alert (exploratory)"]

text = f"""# Final summary

Generated from the result files. Live site: https://se-muhammad-shamoil.github.io/unsw-nb15-replication/
Repository: https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication

## What exists

| Deliverable | Where |
|---|---|
| Paper 1: replication and gap study (PDF, LaTeX, Word) | `paper/build/paper1.pdf`, `.tex`, `.docx` |
| Paper 2: live-monitor response policy (PDF, LaTeX, Word) | `paper/build/paper2.pdf`, `.tex`, `.docx` |
| Website (Home, Try it, Live, Results, Method) | live URL above; source in `frontend/` |
| Flask API, scorer, policy | `ml-service/` |
| One-command start | `./start.sh` |
| Lab 13 report with evidence | `docs/lab13_report.md` |
| Plain-words briefing for the instructor | `docs/EXPLAIN_TO_SIR.md` |
| Pre-stated study design, literature note, working log | `docs/gap_design.md`, `docs/literature.md`, `docs/LOG.md` |
| Reference check (every reference fetched from Crossref/arXiv) | `paper/references_check.csv` |

## Verified (and how)

- Replication of the paper's Table 4: accuracy matches for **{n_match} of 5** models (five seeds each, full 42-feature data). Source: `results/replication/vs_paper.csv`.
- Scorers: Python and TypeScript both reproduce 200 outputs of the original XGBoost library within 1e-5 (automated tests). The response policy replays identically in both languages on shared cases.
- Docker: both images build; `docker compose up` gives a healthy backend and a site that calls it (captured in `docs/lab13_report.md`).
- CI on GitHub Actions: Python tests, Angular tests and build, Docker build, then deploy to Pages (only after the others pass).
- Live site data files equal the local files by SHA-256 (checked after the first deploy).
- Every reference in both papers was fetched from its source record.

## Results in one paragraph

On the official test split, XGBoost flags {bA.loc['xgboost', 'fpr']:.0%} of normal traffic as attacks, while the paper's abstract reports {site['paper_abstract']['fpr']:.0%}. Accuracy, false-positive and false-negative figures in that abstract cannot all hold on that test set (arithmetic in paper 1).
Main study: `sttl` ranks first by permutation importance; whether removing the TTL features hurts more than removing three random features was significant in **{len(differ)} of {len(tested)}** comparisons with at least 5 seeds (seed counts: {seeds_txt}).
Live monitor: all attack bursts alerted, but the shipped policy blocked about {S.normal_sources_blocked:.1f} benign hosts per 800-flow stream; an exploratory "block after a second alert" rule reduced that to {C.normal_sources_blocked:.2f}.

## Did not replicate

- F1 scores (ours are higher than the paper's for most models; cause unknown).
- Naive Bayes with the standard setting (the paper's 73% is reachable only with different preprocessing).
- The paper's reported false-positive rate on the official split.

## Withdrawn

- The first baseline ran on a reduced parquet copy (8 features missing, including the TTL ones). It was withdrawn in `docs/LOG.md` and redone; the old files are kept in folders marked superseded.

## Not verified / not done

- The Computers & Security 2026 paper on evaluation protocols could not be read (paywall): it is cited only as a record and none of its numbers is used.
- The dataset page requires five citations; the fifth (a 2017 book chapter) was not verified by us.
- Live-monitor: no real packet capture, no real enforcement, mock traffic only. A flow exporter would be needed to feed real traffic.
- The experiment budget ended at the deadline: Tier 1 (Decision Tree, XGBoost) and Tier 2 (CatBoost, MLP) ran as many seeds as finished; rows with fewer than 5 seeds are labelled exploratory in paper 1. The raw per-run files of the Colab run are not archived in the repo.
- The LaTeX sources were generated but not compiled (no TeX on this machine); the PDF comes from the HTML version.
- Reduced-motion and offline behaviour of the website: rules and caches were checked, but not tested by emulating the setting or going offline.

## Check before showing the instructor

1. Open the live site on your phone and laptop; try the Live page (press Start traffic, then Simulate an attack).
2. Run `./start.sh` once and open http://localhost:4200 (Live page: choose "Flask server").
3. Read `docs/EXPLAIN_TO_SIR.md`; the novelty is a careful replication, a pre-stated test with a noise control, and the deployed demo, not a new model.
4. Open `paper/build/paper1.pdf` and `paper2.pdf`; confirm the author line and affiliation are what you want.
5. Be ready to say what was not done (list above).
"""
(ROOT / "docs/FINAL_SUMMARY.md").write_text(text)
print("written", len(text), "chars")
