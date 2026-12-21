# Flowwatch: calibrated, abstaining intrusion detection with safe automatic prevention (UNSW-NB15)

Muhammad Shamoil, BSSE Semester VII, DevOps Lab capstone. Two linked IEEE-format papers and one deployed system:
**Paper 1** (detection that knows when it is unsure) and **Paper 2** (safe automatic prevention that sits on top of Paper 1's predictions).
Honest status of every claim is in `docs/PROGRESS.md`; every number below comes from a file under `results/`.

## 1. Research contribution and dataset

- **Baseline paper:** Mohale and Obagbuwa (2025), Frontiers in Computer Science 7:1520741, intrusion detection on UNSW-NB15. We replicated it first (`results/`, `docs/replication_spec.md`).
- **Problem:** a plain detector gives a hard label with no sense of confidence, mixes attack types together, and nobody acts on its output.
- **Paper 1 (detection):** a 10-class XGBoost detector with sqrt class weights, probability calibration (Dirichlet), a "needs review" band that abstains when unsure, and a 10-feature explanation-guided compact model. Pre-stated hypotheses H1 to H5, tested on 10 seeds under two protocols (A: the official split; B: pooled, de-duplicated, group-aware).
- **Paper 2 (prevention):** an integer-only rule policy with a 7-level ladder (levels 0 to 3 automatic, 4 and 5 analyst only), dry-run by default, reversible, plus a next-step recommender. Evaluated by simulation over Paper 1's stored predictions (20 units, protected-host violations: 0).
- **Dataset:** UNSW-NB15 official split, 175,341 train and 82,332 test rows, 45 columns, 10 classes (9 attacks plus normal). Not in git; `dataset/DATA_DICTIONARY.md` documents every column and the preprocessing, `scripts/fetch_data.py` fetches and hash-checks it.
- **Results, in short (full tables in `results/paper1/tables/`, `results/paper2/tables/`, verdicts in `h_verdicts.csv`):**
  10-class XGBoost macro-F1 is 0.530 on protocol A and 0.700 on protocol B (`models_10class.csv`).
  Calibration clearly lowers ECE and NLL on both protocols (H2, H3 supported). Negative results are reported with equal prominence: the compact feature set is harmful on protocol A (H1) and the abstention band does worse than max-probability abstention on both protocols (H4). In Paper 2, containment (H2) and cost reduction (H3), the recommender (H6) and H7 (median I/F on the mixed scenario) are supported, but leakage non-inferiority is not supported and the repeat-memory test on E3 (H5) is not supported. Ablations were run on protocol A only (reduced matrix, design deviation D9).
- **Live capture** (Mock, Replay and "This PC" switch) is implemented and unit-tested; end-to-end validation on a network lab was **not completed** (the lab needs a reboot for its kernel modules). It is described as a limited pilot, not a result.

## 2. Architecture

```
Angular 22 (Flowwatch)  --HTTP-->  PHP 8.3 API  --HTTP-->  Python ML service (Flask)
  nginx :80                          :8080                    :5000 (private network only)
  Mock / Replay / This PC            sessions, CSRF, roles,    scoring, calibration, band,
  live page, alerts, review          SQLite, rate limit,       prevention policy, recommender
                                     request logs
```

The browser only talks to the PHP API. PHP validates and stores, then calls the ML service over the private Compose network `ids-net`. The ML service is not published to the host. Sources: `frontend/`, `backend-php/` (Composer, PHPUnit, PHPStan level 6), `ml-service/`, research code in `src/ids/`, experiments in `scripts/`.

## 3. Run it locally and with Docker Compose

```bash
cp .env.example .env            # environment variables, no secrets are committed
docker compose up --build -d    # ml, php, web; open http://localhost:4200 (API on :8080)
docker compose down
```

Without Docker: `./start.sh` (backend on :5000, site on :4200). Tests:

```bash
.venv/bin/python -m pytest -q                 # 335 passed, 1 skipped (full run takes ~12 min)
cd frontend && npm run lint && npx ng test --no-watch && npx ng build
cd backend-php && composer install && vendor/bin/phpunit && vendor/bin/phpstan analyse
.venv/bin/python scripts/e2e_api.py           # end-to-end API checks against a running stack
```

## 4. CI/CD (four independent workflows plus a combined gate)

`.github/workflows/`: `backend-ci.yml` (PHP syntax, PHPStan, PHPUnit), `frontend-ci.yml` (lint, unit tests, build), `ml-ci.yml` (Python tests), `integration-e2e.yml` (Docker Compose full stack, gates the Pages deploy), plus `deploy-ec2.yml` (opt-in).

**Evidence status:** all four workflows are written and their steps pass locally (see `docs/PROGRESS.md`), but they have **not yet run on GitHub** because the work has not been pushed. The green-check screenshots will be added to `docs/evidence/` after the first push; they are not faked here.

## 5. AWS EC2 and Ansible proof of work

Instance `ids-demo`: t3.small, Ubuntu 24.04, region ap-southeast-2 (Sydney), public IP `<EC2_PUBLIC_IP>` (web on port 80, API on 8080; SSH on 22 only from the owner's IP). Evidence in `docs/evidence/`: `ec2_specs.txt`, `ec2_instance.jpg`, `ec2_site_overview.jpg`, `sg_inbound.txt`, `sg_inbound_*.jpg`, and the Ansible runs `aws_ansible_run1.txt` (changed) and `aws_ansible_run2.txt` (`changed=0`, idempotent). Playbook: `ansible/install_monitoring.yml`; steps in `docs/AWS_RUNBOOK.md`. The instance bills about 0.63 USD per day while running.

## 6. Research manuscripts

IEEE LaTeX projects: `paper/paper1/` and `paper/paper2/` (`main.tex`, `refs.bib`, `sections/`, compiled `main.pdf`). Build: `tectonic paper/paper1/main.tex`. References are checked with `scripts/verify_refs.py`. Pre-stated designs: `docs/design_paper1.md`, `docs/design_paper2.md` (git tags `paper1-design-v1`, `paper2-design-v1.1`).

## More

`docs/README.md` (map of the docs), `docs/PROGRESS.md` (log), `docs/DOCKER_VIVA.md`, `docs/AWS_VIVA.md`, `docs/WALKTHROUGH.md`. Dataset citation: Moustafa and Slay (2015), UNSW-NB15. This is a research demo, not a security product.
