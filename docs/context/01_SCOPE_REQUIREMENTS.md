# Capstone scope and gap analysis

Source: `docs/course/DevOps_Lab_SemesterVII_Project_Final.pdf` and the pipeline infographic the user supplied.
Title: End-to-End Multi-Technology DevOps & Reproducible Research Capstone. 5 modules x 20% = 100.
**Stated deadline: 11:59 PM, 19 Dec 2026. Today is 2026-12-20, so this is past: the user must confirm the real deadline/extension with the instructor.**
Submission: GitHub repo + project PDF.

## Required repo layout (from the spec) and current state

| Required | Current | Status |
|---|---|---|
| `backend-php/` PHP API, Composer, PHPUnit, Dockerfile, .dockerignore | Renamed from `php-gateway/`; only a proxy `index.php`, no Composer/PHPUnit/PHPStan, no users/sessions/records | **Rebuild (Phase 4)** |
| `ml-service/` Python inference | Renamed from `backend/` (Flask, scorer, policy) | OK, extend |
| `frontend/` Angular + Dockerfile + tests | Exists (Angular 22) | OK, extend |
| `dataset/` + data dictionary + preprocessing scripts | Files now in `dataset/` (git-ignored); no data dictionary | **Add dictionary** |
| `ansible/` inventory.ini + install_monitoring.yml | Missing | **Phase 7** |
| `.github/workflows/backend-ci.yml`, `frontend-ci.yml`, `integration-e2e.yml` | One combined `ci.yml` | **Split (Phase 6)** |
| `paper/` LaTeX project (.tex, .bib, figures) + PDF in journal template | HTML-generated papers, LaTeX never compiled | **Phase 8 (IEEE/Elsevier template)** |
| `compose.yaml` | Exists, no custom bridge network, no `.env` | **Fix** |
| `.env.example` | Missing | **Add** |
| `README.md` with 6 sections + screenshots | Exists but is research-focused | **Rewrite at the end** |
| branches main / develop / feature/* | main only | **Create** |

## Module requirements in short

1. **Git + separate CI (20%)**: backend-ci (composer install, php -l / PHPStan, PHPUnit, artifacts) and frontend-ci (npm ci, lint, unit tests, build) triggered only by their own paths; failure in one must not mark the other.
2. **Docker + Compose (20%)**: Dockerfile + .dockerignore per service, semantic tags (v1.0.0 and latest), config via .env, one command `docker compose up -d --build`, custom bridge network.
3. **Integration + E2E (20%)**: CORS + REST between Angular and PHP (and ML); flows: register/login, list/detail records, submit features to the research endpoint, see the result; third workflow `integration-e2e.yml` starts all containers and runs E2E tests; deployment blocked if it fails.
4. **AWS EC2 (20%)**: Ubuntu/Amazon Linux, SSH key pair, Docker + Compose, strict Security Group (22, 80/443, app ports), public IP/DNS verification.
5. **Ansible + paper (20%)**: inventory.ini over all containers, idempotent `install_monitoring.yml` (htop/curl/net-tools); LaTeX manuscript in a real journal template with a "System Architecture, DevOps Pipeline & Reproducibility" section.

## README must contain
1 research contribution + dataset + metrics; 2 architecture diagram; 3 local + Docker guide; 4 green CI screenshots of all 3 workflows; 5 EC2 specs, Security Group rules, live URL screenshot, Ansible output; 6 link to compiled PDF + journal citation.

## How the new research fits the spec
- "Submitting input features to your research inference endpoint" = our Try it page (probability, attack type, explanation).
- "Record/catalog management" = alerts and incidents stored by PHP (list, detail, status), plus prevention actions log.
- "User/session workflows" = analyst login; roles (viewer / analyst) gate prevention actions.
- Live capture works only on the user's PC (local mode). The EC2 deployment runs replay/mock mode, which is stated honestly in the paper.
