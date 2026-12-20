# UNSW-NB15: replication, a pre-stated gap study, a live-monitor demo, and a deployed site

Research code and papers by Muhammad Shamoil. It re-runs a 2025 intrusion-detection paper on the UNSW-NB15 dataset with repeated
seeds, tests one of the paper's explanatory claims against a noise control, and ships a small Angular + Flask demo with CI/CD.

- **Live site:** https://se-muhammad-shamoil.github.io/unsw-nb15-replication/
- **Papers (PDF + LaTeX + Word):** `paper/build/paper1.*` (replication and gap study), `paper/build/paper2.*` (live-monitor policy)
- **Progress tracker:** `docs/PROGRESS.md`
- **Project context, roadmap and status:** `docs/README.md` (start with `docs/context/STATUS.md`)
- **Docker viva:** `docs/DOCKER_VIVA.md` (what to show, commands in order, questions and answers).
- **Presenting:** `docs/WALKTHROUGH.md` is a full spoken script with a demo order.
- **Start here when presenting:** `docs/EXPLAIN_TO_SIR.md` (plain words) and `docs/FINAL_SUMMARY.md` (what is verified and what is not)

## Run it

```bash
./start.sh                 # backend on :5000 and site on :4200, Ctrl+C stops both
```

Open http://localhost:4200 (the **Live** page streams mock traffic; choose "Flask server" to send it through the API).
Docker: `docker compose up --build -d` then http://localhost:4200 (`docker compose down` to stop).
The PHP API gateway listens on http://localhost:8080 and forwards to Flask (logs, per-IP rate limit, request IDs); to send the site's traffic through it, set the server URL on the Try it / Live page to `http://localhost:8080`. Gateway smoke test: `python3 scripts/gateway_smoke.py`.
Tests: `.venv/bin/python -m pytest -q` and `cd frontend && npx ng test --no-watch`.

Mock traffic against a running backend: `.venv/bin/python scripts/mock_traffic.py --seconds 30`.

## Layout

| Path | What |
|---|---|
| `src/ids/` | shared loading, splitting, models, metrics and statistics (every model uses the same splits) |
| `scripts/` | experiments (`run_replication.py`, `run_gap.py`), analysis (`analyse_gap.py`), paper build, site data, monitor evaluation |
| `ml-service/` | Flask API, pure-Python scorer, exported light model, response policy, golden outputs |
| `backend-php/` | PHP (Apache) API gateway in front of Flask: proxy, JSON request logs, rate limit (to become the full PHP backend) |
| `dataset/` | UNSW-NB15 CSV/parquet files (git-ignored) |
| `frontend/` | Angular 22 site (Home, Try it, Live, Results, Method) |
| `results/` | every result file; papers and site read their numbers from here |
| `docs/` | plan, log, pre-stated designs, literature note, Lab 13 report, summaries |
| `notebooks/colab_train.ipynb` | Colab runner for the heavy experiment |

## Data

The dataset is not in the repository (`*.csv` / `*.parquet` are git-ignored). It is free for academic research; see the dataset page for the
required citations. Put `training-set.csv` and `testing-set.csv` (45 columns each) in `dataset/`; `scripts/fetch_data.py` downloads
and hash-checks a public mirror. The loader refuses files that do not have 45 columns.

This is a research demo. It is **not** a security product.
