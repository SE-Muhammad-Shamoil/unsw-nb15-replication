# Lab 13 report: deploying and documenting the semester project

Project: UNSW-NB15 replication and gap study, with a demo (Angular site + Flask API).
Repository: https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication (public, one root repo)
Live site: https://se-muhammad-shamoil.github.io/unsw-nb15-replication/
Evidence below was captured on 2026-12-11.

## 1. Architecture

```
Browser ──loads──> Angular app (static files: nginx container, or GitHub Pages)
   │                 ├─ light model (JSON, scored in the browser; works offline)
   │                 └─ results/data JSON generated from the result files
   └──HTTP/JSON (CORS)──> Flask API container (/health, /predict, /probe), port 5000
```

The browser calls `http://localhost:5000` (the host-published port), not the Compose service name, because the browser
runs outside Docker's network (as the lab manual explains).

| Technology | Version actually used | Role |
|---|---|---|
| Angular + TypeScript | Angular 22.2 (static build, no SSR, hash routing) | Website |
| Node.js / npm | 26.13 locally, 24 on the CI runner | Builds Angular |
| Flask / Flask-Cors | 3.1.3 / 6.0.5 (as in the lab manual) | JSON API |
| gunicorn | 23.x | Production server inside the container |
| Python | 3.11 in the image (as the manual), 3.12 locally and in CI | Backend |
| Docker Engine / Compose | 29.10 / 5.8 | Containers |
| nginx (alpine) | latest alpine tag at build time | Serves the built site in the container |
| Git / GitHub / GitHub Actions | git 2.56, one root repo | Version control, CI, Pages |

## 2. Requirement by requirement

| Lab exercise requirement | What was done | Evidence |
|---|---|---|
| 1. Use the existing project; add interface and API | Flask API and Angular site added around the existing research code | `backend/`, `frontend/` |
| 2. Run locally | Backend run with gunicorn in Docker and with the test client; site run from the production build served locally and opened in a real browser | section 3 |
| 3. Integrate frontend and backend | The Try page's "Flask server" engine posts a connection to `/predict` and shows the answer | section 3 |
| 4. Containerize; keep secrets, datasets and local dependencies out | `backend/Dockerfile`, `frontend/Dockerfile`, both `.dockerignore`; `*.csv`, `*.parquet`, `node_modules`, `dist` are never copied or committed | section 4 |
| 5. Docker Compose, services start and the app works | `compose.yaml` with a backend health check and `depends_on: service_healthy` | section 3 |
| 6. Git and GitHub, one root repository | Root repo pushed to GitHub | repo link |
| 7. GitHub Actions: build images on push/PR, plus tests | `.github/workflows/ci.yml` | section 5 |
| 8. Verify and report | this document | |

## 3. Local run with Docker Compose (captured output)

```
$ docker compose up -d
 Container ids-backend  Healthy
 Container ids-frontend Started

$ docker compose ps
NAME           STATUS                    PORTS
ids-backend    Up 16 seconds (healthy)   0.0.0.0:5000->5000/tcp
ids-frontend   Up Less than a second     0.0.0.0:4200->80/tcp

$ curl localhost:5000/health
{"heavy_available":false,"model_version":"light-xgb-b0-v1","status":"ok"}
$ curl -o /dev/null -w "%{http_code}" localhost:4200/                      -> 200
$ curl -o /dev/null -w "%{http_code}" localhost:4200/model/light_model.json -> 200 (48,659 bytes)
CORS preflight from http://localhost:4200 -> 200, Access-Control-Allow-Origin: http://localhost:4200
```

Browser check: on `http://localhost:4200/#/try` an example connection recorded as "Exploits" was scored by the in-browser
engine (92.8% attack probability) and then by the Flask container through the "Flask server" engine (the page showed
"online", result 92.8%). The two engines agree, as the golden-output tests say they should.

## 4. Containers and what stays out

- Backend image: `python:3.11-slim`, installs `backend/requirements.txt`, runs as a non-root user, health check on `/health`,
  served by gunicorn. Only the 48 KB light model is copied in; the optional heavy model loads only if a weights file exists
  and is git-ignored.
- Frontend image: multi-stage. `node:26-alpine` runs `npm ci` and `ng build`; `nginx:alpine` serves the result.
  This differs from the manual, which runs the Angular dev server in the container: a production build is what is deployed to
  GitHub Pages, so the container tests the same artefact.
- The dataset is not in any image or in git (`.gitignore`, `.dockerignore`); it is downloaded from a public mirror and
  verified by SHA-256 only where needed (the Colab notebook).

## 5. Continuous integration (GitHub Actions)

Workflow `CI and deploy`, run 48740857934 on commit 4f96ed6, all jobs green:
https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication/actions/runs/48740857934

| Job | What it runs |
|---|---|
| Python tests | `pytest`: scorer matches 200 golden outputs from the original library (difference below 1e-5), API validation, CORS, error handling. Tests that need the dataset skip themselves on the runner |
| Angular tests and build | `ng test` (TypeScript scorer against the same golden outputs, app shell), then `ng build` with the Pages base path |
| Build Docker images | `docker compose build` |
| Deploy to GitHub Pages | only on a push to `main`, and only after the three jobs above pass |

## 6. Live site verification

- `https://se-muhammad-shamoil.github.io/unsw-nb15-replication/` returns 200.
- SHA-256 of `data/results.json`, `model/light_model.json`, `model/golden.json` and `sw.js` on the live site equals the local files.
- The Results page loaded in a real browser with no console errors, the data tables and chart rendered, and the page showed
  the honest notice that the main experiment was still running.
- Design checks done in a real browser: no horizontal overflow at 375 px or desktop width on all four pages in both light and
  dark themes; text and background colour pairs at least 5.0:1 in both themes; the first Tab press reaches a visible "Skip to
  content" link with a 2 px focus ring; the reduced-motion rule is present in the shipped stylesheet (not exercised by emulating
  the setting); the offline cache holds the app, model, golden rows and data (not tested by an actual offline reload).

## 7. Problems met and how they were fixed

| Problem | Fix |
|---|---|
| A test showed a batch of 500 flows is larger than the 256 KB request limit, so the API's own maximum could never be sent | Limit raised to 1 MB; oversize test uses 2 MB |
| First chart used an SVG that shrank text to about 6 px on a phone | Rebuilt as an HTML chart; the what-if chart uses a narrower drawing area |
| The test environment has no `matchMedia` | Theme and motion code now check that it exists |
| Directive inputs typed as numbers rejected `appReveal="1"` | Inputs convert string attributes to numbers |
| Local Node is 26 but the CI runner image offers 24 | CI uses Node 24; the build succeeds on both |
| Pages artifact path and base path | Build uses `--base-href /unsw-nb15-replication/`; hash routing avoids server rewrites |

## 8. What this does and does not show

| Shows | Does not show |
|---|---|
| The code runs locally, in containers, and on a clean hosted runner | That the model is accurate (that comes from the experiments, not from CI) |
| Both images build, and the tests above pass | That Flask is deployed publicly: GitHub Pages serves only the static site; the Flask API runs locally or in Compose |
| The static site is published automatically after the tests pass | Production readiness or security hardening |
