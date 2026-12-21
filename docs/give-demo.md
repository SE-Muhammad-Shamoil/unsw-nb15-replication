# Give-demo guide: how to present the project and survive the viva

Read this once the night before and once an hour before. Section 1 is what to say, section 2 is what to prepare,
section 3 is the order of the demo, sections 4 to 11 explain how to open each part and how it is configured, section 12
is the question bank, section 13 lists what to admit honestly.

---

## 1. The project in one minute (say this first)

> "Intrusion detectors usually give one label and one accuracy number. We took a published detector for UNSW-NB15,
> re-ran it, and found its false-alarm rate on the official test file is 25.4%, not the reported 7%. Paper 1 builds a
> detector whose probabilities are calibrated, that can say 'needs review' instead of guessing, that names the attack
> type and that explains each alert. Paper 2 asks what to do after an alert: a ladder of reversible actions that is
> safe by default, resistant to spoofed traffic, and a recommender for the next step. Everything is packaged as a website
> with a PHP backend and a Python scoring service, built and tested by GitHub Actions, run with Docker Compose and
> deployed to AWS EC2 with an Ansible playbook."

Three sentences to keep in your head:

1. **Replication:** accuracy reproduces (about 87.5%), the headline false-positive rate does not (25.4% on the official split).
2. **Paper 1:** calibration works, the abstention band and the compact feature set have mixed or negative results, and we say so.
3. **Paper 2:** containment works (500 of 500 bursts contained, 0 protected hosts blocked), but leakage non-inferiority fails, and we say so.

```mermaid
flowchart LR
  D[UNSW-NB15 flows] --> R[Replication of the base paper]
  R --> P1[Paper 1: calibrated, abstaining, explained detector]
  P1 -->|stored predictions| P2[Paper 2: safe automatic prevention + next-step recommender]
  P1 --> S[Website Flowwatch]
  P2 --> S
  S --> O[Docker Compose, CI, AWS EC2, Ansible]
```

---

## 2. Before you walk in (checklist)

| Time | Do | Command or place |
|---|---|---|
| T-60 min | Start Docker and the stack | `cd "Research Project" && docker compose up --build -d` |
| T-55 min | Check all three containers are healthy | `docker compose ps` (ml, php, web: `healthy`/`running`) |
| T-50 min | Open the site, sign in once as `analyst` | http://localhost:4200 |
| T-45 min | Check the live AWS copy (if you will show it) | AWS console, region **ap-southeast-2**, EC2, `ids-demo` running |
| T-40 min | Open the GitHub repository and the Actions tab | the repository `SE-Muhammad-Shamoil/unsw-nb15-replication` |
| T-35 min | Open both PDFs | `paper/paper1/main.pdf`, `paper/paper2/main.pdf` |
| T-30 min | Open the demo video in a player, paused at 0:00 | `results/demo/flowwatch_demo.mp4` |
| T-30 min | Close everything else (chat apps, notifications off) | |
| T-0 | Have `docs/give-demo.md` open on a second screen or printed | |

Accounts (fake demo values, created on first start from `.env`): usernames **viewer** (read only) and **analyst**
(can confirm, dismiss and approve). The passwords are in your local `.env` (copied from `.env.example`). Never put
real passwords there.

If Docker is slow to start: `./start.sh` runs the same thing without Docker (Flask on :5000, Angular on :4200).

---

## 3. Demo order (about 12 to 15 minutes)

| Min | Show | Open | Message |
|---|---|---|---|
| 0-1 | The pitch | this file, section 1 | the question and the three results |
| 1-4 | The website | http://localhost:4200 | detector you can try, alerts, safe prevention |
| 4-6 | The architecture and Docker | `docker compose ps`, `compose.yaml` | three services, one private network |
| 6-8 | CI/CD | GitHub Actions tab | four workflows plus a gate, all green |
| 8-10 | AWS and Ansible | EC2 console, `ansible/` | same stack in the cloud, idempotent playbook |
| 10-13 | The papers | the two PDFs | results, negative results, reproducibility section |
| 13-14 | Live capture | `docs/live_pilot.md` | implemented, tested, honest pilot result |
| 14-15 | Close | the video or the limits slide in section 13 | what is proven and what is not |

If you are short of time, cut live capture and play the first half of the video instead of the papers.


---

## 4. The website (Flowwatch): how to open and what to show

**Open:** http://localhost:4200 (stack running). Pages in the left menu:

| Page | Click path | What to say | How it works |
|---|---|---|---|
| Overview | first page | "capture, score, explain, respond" | static page plus numbers from `frontend/public/data/results.json` |
| Try a flow | Investigate, Try a flow | edit a flow, watch the verdict change | the same scorer as the server, shown with per-field contributions (why the score moved) |
| Live traffic | Monitor, Live traffic | three sources: Sample, Replay, This PC | Sample and Replay are safe; This PC asks consent and needs the agent |
| Alerts | Monitor, Alerts | flagged flows, filter by status, type, time | stored by PHP in SQLite; analyst can confirm or dismiss |
| Prevention | Monitor, Prevention | dry-run actions, timeline, suggestions | policy runs in dry-run by default; risky steps wait for approval |
| Results | Research, Results | replication table, improvements, per attack type | read from result files, not typed by hand |
| Method | Research, Method | data, two protocols, seeds, what we did not do | plain-language summary with links |

Suggested click sequence (about 3 minutes): **Try a flow** (start Normal, switch to a DoS preset, show the verdict, the
probability and the contribution bars) -> **Alerts** (open one, confirm it as the analyst) -> **Prevention** (open an
incident, show the timeline, approve one suggestion, press Undo, show that it is reversible) -> **Results** (scroll
the replication table; point at Naive Bayes, which does not match, and say that the page says so).

```mermaid
flowchart LR
  F[Flow: duration, bytes, packets, TTL, state ...] --> M[XGBoost 10-class model]
  M --> C[Dirichlet calibration: honest probability]
  C --> B{Margin band}
  B -->|confident attack| A[Attack alert]
  B -->|unsure| V[Needs review]
  B -->|confident normal| N[Normal]
  A --> E[Explanation: top contributing fields]
  V --> E
```

---

## 5. Architecture and Docker Compose

```mermaid
flowchart LR
  U[Browser] -->|:4200| W[web: nginx + Angular 22]
  U -->|:8080 API| P[php: PHP 8.3 API]
  P -->|http://ml:5000 on ids-net| M[ml: Flask scoring service]
  P --- DB[(SQLite: users, alerts, actions, logs)]
  A[capture agent on this PC] -.->|127.0.0.1 only| P
```

**Say:** the browser only talks to the PHP API. PHP checks the session, the CSRF token, the role and the rate limit,
validates the input, stores alerts and calls the ML service over a private network. The ML service is never published
to the outside on the cloud copy.

**Open and show:**

```bash
docker compose ps                  # three containers: ids-ml, ids-php, ids-web
docker compose logs -f php         # request log lines
curl -s localhost:5000/health      # ML service health (host port is only for local use)
```

| Thing | Where it is configured | Key settings |
|---|---|---|
| Services, ports, health checks, start order | `compose.yaml` | `ml` first; `php` and `web` both wait for `ml` to be healthy; network `ids-net` |
| All settings (ports, CORS, rate limit, band, demo passwords) | `.env` (from `.env.example`, git-ignored) | `WEB_PORT=4200`, `PHP_PORT=8080`, `ML_PORT=5000`, `GATEWAY_RATE_LIMIT=600`, `BAND_LOW=0.3`, `BAND_HIGH=0.7`, `LIVE_ENABLED=0` |
| nginx | `frontend/nginx.conf` | single-page app (`try_files ... /index.html`), static asset caching |
| Image build | `ml-service/Dockerfile`, `backend-php/Dockerfile`, `frontend/Dockerfile` | PHP and web images run as non-root users |
| Image tags | `IMAGE_TAG=v1.0.0` in `.env` | each image is tagged `v1.0.0` and `latest` |

Why `LIVE_ENABLED=0`: the live endpoints accept capture data. They must be off on any shared or cloud deployment, and
they answer 403 when off. Say this: it shows you thought about safety.

---

## 6. The services in more detail

**ML service (`ml-service/`, Python, Flask).** Loads the exported model once, scores a flow, calibrates, applies the
band, returns per-field contributions. Also holds the prevention policy engine and the recommender (same rules as the
TypeScript engine in the website; a shared test set of over 100 engineered sequences checks that both give identical
decisions).

**PHP backend (`backend-php/`, PHP 8.3, no framework).**

| Part | File | Job |
|---|---|---|
| Routing and proxy | `src/Kernel.php` | `/api/*` routes, everything else is forwarded to the ML service unchanged |
| Auth | `src/Auth.php` | sessions, CSRF token, roles viewer and analyst |
| Rate limit | `src/RateLimiter.php` | requests per IP per minute |
| Validation | `src/FlowValidator.php` | rejects malformed flows |
| Storage | `src/Database.php`, `AlertRepository.php` | SQLite |
| Prevention | `src/PreventionEngine.php`, `PreventionStore.php` | dry-run actions, approve, undo |

Quality commands (also run in CI):

```bash
cd backend-php
composer install
vendor/bin/phpunit              # unit and gateway tests
vendor/bin/phpstan analyse      # static analysis, level 6
```

**Angular site (`frontend/`).** Pages live in `src/app/pages`, shared logic in `src/app/core`. Commands:

```bash
cd frontend
npm ci && npm run lint && npx ng test --no-watch && npx ng build
```

**Python tests (repository root):** `.venv/bin/python -m pytest -q` (335 passed, 1 skipped; a full run takes about 12 minutes).
**End-to-end check against a running stack:** `.venv/bin/python scripts/e2e_api.py`.

---

## 7. CI/CD with GitHub Actions

```mermaid
flowchart LR
  G[git push / pull request] --> B[Backend CI: composer, lint, PHPStan, PHPUnit]
  G --> F[Frontend CI: lint, unit tests, build]
  G --> M[ML service CI: pytest]
  G --> E[Integration and E2E: docker compose stack, API checks]
  E -->|only on main| PG[Publish site to GitHub Pages]
  E -.->|workflow_run, guarded| D[Deploy to EC2: needs EC2_HOST and EC2_SSH_KEY secrets]
```

**Open:** GitHub, repository, **Actions** tab. Click one green run, then **Workflow file** in the left menu.

| Workflow | File | Runs when | What it proves |
|---|---|---|---|
| Backend CI (PHP) | `.github/workflows/backend-ci.yml` | push or PR touching `backend-php/**` | the PHP code is valid, analysed and tested |
| Frontend CI (Angular) | `.github/workflows/frontend-ci.yml` | `frontend/**` changes | lint, unit tests, production build pass |
| ML service CI (Python) | `.github/workflows/ml-ci.yml` | `ml-service/`, `src/`, `tests/`, `scripts/` changes | Python tests pass |
| Integration and E2E | `.github/workflows/integration-e2e.yml` | every push to main or develop | the three containers start together and the API checks pass; on `main` it publishes the site |
| Deploy to EC2 | `.github/workflows/deploy-ec2.yml` | after the E2E gate on main | only acts if the deployment secrets exist; none are configured, so it checks and stops |

**Evidence figures** (they are also in the README):

| Backend | Frontend |
|---|---|
| ![Backend CI](evidence/ci_backend-ci.png) | ![Frontend CI](evidence/ci_frontend-ci.png) |
| **ML service** | **Integration and E2E** |
| ![ML CI](evidence/ci_ml-ci.png) | ![E2E](evidence/ci_integration-e2e.png) |

Say honestly if asked about failures: the first ML run failed because one test needed the dataset (now skipped when
the data is absent); one E2E run failed on a one-minute rate-limit window edge (the check now retries once). Both
were fixed and are visible in the history. The Pages deploy once failed on a GitHub-side artifact error and was
re-run.

Branching: work on `develop`, merge into `main`; feature branches use `feature/**` and trigger the same CI.

---

## 8. AWS EC2 and Ansible

```mermaid
flowchart LR
  PC[Your PC] -->|scripts/deploy_ec2.sh: rsync + docker compose up| EC2[(EC2 t3.small, Ubuntu 24.04, ap-southeast-2)]
  subgraph EC2
    W[web :80] --> P[php :8080] --> M[ml private]
  end
  AN[Ansible: install_monitoring.yml] -->|docker exec per container| EC2
  SG[Security Group: 80 and 8080 open, 22 only from your IP] --- EC2
```

**What exists:** one instance named `ids-demo`, type t3.small (about 0.63 USD per day), Ubuntu 24.04, region **ap-southeast-2
(Sydney)**. A Security Group opens port 80 (site) and 8080 (API) and allows SSH on 22 only from your own IP. At launch,
`aws/user-data.sh` installs Docker and the Compose plugin and adds 2 GB swap (the Angular build is memory hungry).

**How to show it (in the AWS console, in front of Sir):**

1. Sign in at your own console, switch to **Asia Pacific (Sydney)**.
2. EC2, Instances: show `ids-demo` running, the instance type, the Security Group (Inbound rules tab) and the key pair name.
3. Open `http://<public IPv4 of the instance>` in a new tab: the same Flowwatch site served from the cloud.
4. (Optional) `ssh -i ~/.ssh/ids-key ubuntu@<public IP>` then `cd /opt/ids && docker compose ps`.

The IP is deliberately not written anywhere in the repository (it shows as `<EC2_PUBLIC_IP>` in docs). Read it from the console.

**Deploy command (idempotent, safe to repeat):**

```bash
scripts/deploy_ec2.sh --host <public-ip> --key ~/.ssh/ids-key
```

It waits for user-data to finish, copies the project to `/opt/ids` (never `.env`, `.git`, data or results), creates
`/opt/ids/.env` with freshly generated random secrets on the first deploy only, runs `docker compose up -d --build --wait`, runs the
end-to-end checks against the instance and restricts CORS to the instance's own origin.

**Ansible (`ansible/`).** One playbook installs and verifies `htop`, `curl` and `net-tools` in every container.

| File | Purpose |
|---|---|
| `inventory.ini` | one host per container (`ids-ml`, `ids-php`, `ids-web`), connection `community.docker.docker` (uses `docker exec`) |
| `install_monitoring.yml` | play 1 asserts the inventory equals the running containers; play 2 installs and verifies |
| `requirements.yml` | collections `community.docker`, `ansible.posix` |
| `ansible.cfg` | inventory path and timing |

```bash
cd ansible
ansible-galaxy collection install -r requirements.yml
ansible-playbook install_monitoring.yml     # first run: changed=1 per container
ansible-playbook install_monitoring.yml     # second run: changed=0  (idempotent)
```

Why `raw` tasks: `ml` and `php` are Debian (apt) but `web` is Alpine (apk) with no Python, so the playbook uses the
`raw` module and picks the package manager per distribution. Idempotency evidence: `docs/evidence/aws_ansible_run1.txt`
(changed) and `docs/evidence/aws_ansible_run2.txt` (changed=0).

| EC2 instance (redacted) | Security Group |
|---|---|
| ![EC2](evidence/ec2_instance.jpg) | ![SG](evidence/sg_inbound_ports_sources.jpg) |

**After the viva: stop the instance** (EC2, Instances, select `ids-demo`, Instance state, Stop or Terminate). It bills
while running.

---

## 9. The two papers: how to present them

**Open:** `paper/paper1/main.pdf` (16 pages) and `paper/paper2/main.pdf` (14 pages), IEEE format. Sources are in
`paper/paper1/` and `paper/paper2/` (`main.tex`, `sections/`, `refs.bib`). Rebuild with `tectonic paper/paper1/main.tex`.
All numbers in the text are inserted by scripts from the result files (`scripts/paper1_results_tex.py`,
`scripts/paper2_results_tex.py`), so the paper cannot disagree with the data.

**The pre-registration idea (say this, it is your strongest point):** hypotheses, margins, seeds and statistical rules
were written down and tagged in git (`paper1-design-v1`, `paper2-design-v1.1`) before the confirmatory runs. Changes
are dated deviations. Negative results are reported with equal prominence.

### Paper 1: calibrated, abstaining, explainable detection

| Hypothesis | Result | Plain meaning |
|---|---|---|
| H1 ten-class model detects no worse than binary | **harmful on protocol A**, supported on B | the extra attack-type task costs a little detection on the official split |
| H2 calibration lowers ECE | **supported on A** (0.097 to 0.066), small on B (already calibrated) | probabilities become honest where they were off |
| H3 calibration lowers negative log-likelihood | supported on A and B | same, a second measure |
| H4 the review band beats max-probability abstention | **worse on both protocols** | our abstention rule is not better than the simple one |
| H5 ten-feature compact set is as good as 42 features | **supported** (and 14.4 points better than random sets) | the explanation-guided set is a real compact model |

Headline numbers: 10-class XGBoost macro-F1 0.530 (protocol A) and 0.700 (protocol B). The base paper's 7% false-positive
rate becomes 25.4% on the official split.

| Reliability (calibration) | Risk versus coverage (abstention) |
|---|---|
| ![Reliability](../results/paper1/figures/fig_reliability.png) | ![Risk coverage](../results/paper1/figures/fig_risk_coverage.png) |
| **False-alarm shift between protocols** | **Per-class recall** |
| ![FPR shift](../results/paper1/figures/fig_fpr_shift.png) | ![Per class](../results/paper1/figures/fig_per_class_recall.png) |

Other figures to keep ready: `fig_learning_curve.png` (why the sample size is enough), `fig_deletion.png` (explanation
faithfulness), `fig_confusion.png`.

**Two protocols, in one sentence:** A is the official train/test split; B pools the data, removes duplicates and splits
by groups so near-identical rows never sit on both sides (the fairer test). Ten seeds, paired comparisons, Holm
correction.

**Shortcut finding:** the time-to-live feature (`sttl`) dominates the explanations. If an attacker sets TTL to a benign-looking
value, recall collapses. The compact set makes this worse. We report it.

### Paper 2: safe automatic prevention and next-step recommendation

```mermaid
flowchart TB
  L0[0 Observe: log only] --> L1[1 Prioritise: analyst queue]
  L1 --> L2[2 Rate-limit: token bucket, 5 min]
  L2 --> L3[3 Temporary block: 5 min, doubles per repeat, cap 30 min]
  L3 -.analyst approval only.-> L4[4 Extended block up to 24 h]
  L4 -.analyst approval only.-> L5[5 Block /24 or isolate host]
  L5 --> U[Undo at any time]
```

Levels 0 to 3 are automatic and every one expires by itself. Levels 4 and 5 are never automatic. Safety rules: a
protected-host list, a limit on concurrent and newly started blocks, and a spoof-safety rule: level 3 uses only the
**validated sub-stream** (flows whose source completed a handshake), so forged traffic cannot get an innocent address blocked.

| Hypothesis | Result (50 scenario seeds x 10 model seeds, 500 streams per cell) |
|---|---|
| H1 fewer benign hosts blocked than the baselines (B1 the first-version policy, B2 plain threshold, B3 fail2ban-style) | supported against B1 and B2 on both backgrounds and against B3 on one; **not supported against B3 on the plain background (BG)**; the absolute **safety gate is not met** because the detector's false alarms are too high on protocol A |
| H2 containment of bursts | **supported**: 500 of 500 contained |
| H2 leakage not worse than a plain threshold by more than 10 points | **not supported**: +0.117 |
| H3 lower scalar cost on the mixed scenario | supported (95% lower than B1, 97% lower than B2, 41% lower than B3) |
| H5:E3 repeat memory and probation | **not supported** (-1.6 points against a -5 margin) |
| H6 recommender beats static and type-only rankings | supported (nDCG@3 +0.65 and +0.71) |
| H7 analyst load: median incidents-to-flagged-flows ratio on the mixed scenario at most 0.25 | supported (median 0.009) |
| Spoof test | 0 protected-host violations on every stream |

| Trade-off frontier | Spoofed victims blocked |
|---|---|
| ![Frontier](../results/paper2/figures/frontier_bhbr_leakage.png) | ![Spoof](../results/paper2/figures/spoof_victims.png) |

Say clearly: Paper 2 is evaluated by **simulation over Paper 1's stored predictions**, with generated streams (UNSW-NB15 has no
real timestamps or addresses). The cost ratios are an operator choice, so we do not claim optimal costs. The first
confirmatory pass used 20 scenario seeds; the pre-stated rule was 50, so it was re-run with 50 and the first pass is kept
as `results/paper2/confirm_n20/` (superseded). The full original matrix was reduced (design deviation D9) because of compute limits.

**Section to point at:** "System Architecture, DevOps Pipeline and Reproducibility" in both papers: it ties the papers to the
repository (Compose, CI, EC2, Ansible, generated numbers).

---

## 10. Live capture

**What it is:** a small agent (`capture-agent/flowagent.py`, Python standard library only) reads packet *headers* on your own
PC, builds flow records and posts them to the local service. It starts in **standby** and records nothing until you press
accept in the browser. It runs as your user with one Linux capability (raw sockets), reads only the first 96 bytes of
each packet, never stores or sends packet contents and only talks to `127.0.0.1`. A dead-man switch stops it 60 seconds after the page stops polling.

```mermaid
sequenceDiagram
  participant You
  participant Site as Live page
  participant Agent as capture agent (standby)
  participant API as PHP + ML
  You->>Site: choose "This PC", read consent text
  Site->>You: asks to accept
  You->>Site: Accept
  Site->>Agent: POST /start (interfaces)
  Agent->>API: one batch of flow records per second
  API->>Site: scored flows (attack / review / normal)
  You->>Site: Stop (or close the page: dead-man switch)
```

**Run it (own PC only):**

```bash
LIVE_ENABLED=1 docker compose up -d --build        # service with the live endpoints
./scripts/live-agent.sh                            # agent, asks for sudo once
# open http://localhost:4200 -> Live traffic -> This PC -> accept
```

**Results to quote, honestly** (`docs/live_pilot.md`, `results/live/benign5h/aggregate.json`):

- Lab pilot (isolated network namespace, synthetic traffic, prototype model): UDP fuzz caught (15 of 18), UDP burst caught (3 of 3), but the
  connect scan was missed (1 of 6,144 flows flagged), benign UDP echo was flagged as attack (10 of 10), and 99.9% of flows had
  a feature outside the training range. Three attack scripts could not run without raw sockets.
- Benign session on your own PC (about 3.5 h of normal use, planned 5 h): 7,303 flows; 52% labelled attack, 19% review,
  29% normal; 95% marked unreliable by the model itself; packet loss 0.46%. The model was trained on a 2015 lab network, so
  modern traffic (video, QUIC over UDP) looks unfamiliar.
- Conclusion: the path works end to end, the prototype model is **not** usable on real networks without recalibration.
  The 3-day, two-network study is future work.

---

## 11. The demo video and where things are

| Item | Where |
|---|---|
| Demo video (about 6.5 minutes) | `results/demo/flowwatch_demo.mp4` (not in git; regenerate with `python3 -I scripts/demo/build_video.py --final`) |
| Narration text | `docs/demo/narration.md` |
| Progress log with dated decisions | `docs/PROGRESS.md` |
| Pre-stated designs | `docs/design_paper1.md`, `docs/design_paper2.md`, `docs/design_live_benign_5h.md` |
| Data dictionary | `dataset/DATA_DICTIONARY.md` |
| AWS steps | `docs/AWS_RUNBOOK.md`, `docs/AWS_VIVA.md`; Docker notes `docs/DOCKER_VIVA.md` |
| Result tables and figures | `results/paper1/`, `results/paper2/` |
| Final summary | `docs/FINAL_SUMMARY.md` |

Configuration map in one picture:

```mermaid
flowchart TB
  ENV[.env] --> C[compose.yaml]
  C --> ML[ml-service]
  C --> PHP[backend-php]
  C --> WEB[frontend + nginx.conf]
  GH[.github/workflows/*.yml] --> CI[CI runs]
  AWS[aws/user-data.sh + scripts/deploy_ec2.sh] --> EC2[(EC2)]
  ANS[ansible/*] --> EC2
  DES[docs/design_*.md + git tags] --> PAP[paper/*]
  RES[results/*] --> PAP
```

---

## 12. Question bank (with short answers)

**Research**

1. *Why did you choose UNSW-NB15?* It is a standard labelled flow dataset with an official split and ten classes (nine attacks plus normal), free for academic use.
2. *What is wrong with the base paper?* Nothing is "fake": accuracy reproduces at about 87.5%. But the false-positive rate on the official test file is 25.4%, not 7%, and the split itself contains many repeated rows, which makes a naive test too easy.
3. *What is calibration and why does it matter?* A calibrated 0.8 means about 80% of such flows are attacks. Alerts and automatic actions need honest probabilities. ECE measures the gap; ours fell from 0.097 to 0.066 on protocol A.
4. *What is the review band?* Scores between two thresholds are not forced into attack or normal; they go to an analyst. In our test it was worse than the simple max-probability rule (H4), and we report that.
5. *What are protocols A and B?* A is the official split. B pools, removes duplicates and splits by groups so no near-identical rows appear on both sides.
6. *Why ten seeds?* A result from one seed is a hypothesis. Ten seeds give paired comparisons with intervals and Holm correction.
7. *What does "pre-registered" mean here?* The design file and its tag were committed before the confirmatory runs. Later changes are dated deviations.
8. *Why is the compact feature set harmful on A?* The explanation-guided ten features lean on the TTL feature, which is a shortcut. Dropping the others costs detection on the official split. It is as good as all 42 features in macro-F1 in the pooled test (H5) but not better in detection on A.
9. *What is the TTL shortcut?* In this dataset attacks have a typical `sttl` value. Setting it to a benign value collapses recall. That is a real attacker action, so the detector must not rely on it alone.
10. *Why is Paper 2 simulated?* The dataset has no real timestamps or addresses, so streams are generated; the detector outputs are real predictions. Costs cannot be measured on replayed data, so no optimal-cost claim is made.
11. *What is the spoof-safety rule?* Block decisions use only flows whose source completed a handshake. A forged flood in a victim's name therefore cannot get the victim blocked. We test this as an invariant on every stream.
12. *Why do negative results appear?* The honest result is the result. Leakage non-inferiority and repeat memory failed in Paper 2; the band and compact set failed in Paper 1.
13. *What would you do next?* A second dataset with NetFlow-style features, temporal splits, recalibration on local traffic, a longer live study, and a test of the recommender with real analysts.

**Engineering and DevOps**

14. *Why PHP and Python?* The course requires a PHP backend. PHP handles sessions, CSRF, roles, rate limiting and storage; Python does the scoring with the trained model.
15. *Why a private network?* The ML service has no authentication of its own, so only PHP may reach it; on EC2 it is not published.
16. *What does Docker Compose give you?* One command starts three containers with health checks and start order; the same file runs locally and on EC2.
17. *What does each CI workflow check?* Backend: Composer, lint, PHPStan, PHPUnit. Frontend: lint, unit tests, build. ML: pytest. E2E: the whole stack through the real API.
18. *Why path filters?* A change to the backend should not rebuild the frontend; faster feedback.
19. *Why is the deploy workflow "guarded"?* It deploys only when `EC2_HOST` and `EC2_SSH_KEY` secrets exist; with none it only checks and stops, so nothing deploys by accident.
20. *What is idempotent about the Ansible playbook?* First run changes (installs packages), second run reports `changed=0`.
21. *Why the `raw` module?* The web image is Alpine with no Python, so normal Ansible modules cannot run there.
22. *How is the Security Group set up?* 80 and 8080 open for the site and API, 22 only from my IP, nothing else.
23. *How do you keep secrets out of git?* `.env` is git-ignored; the EC2 `.env` is generated on the server with random values; demo passwords are fake values from `.env.example`.
24. *What is in `.env.example`?* Ports, CORS origins, rate limit, band thresholds, demo account passwords (fake), `LIVE_ENABLED=0`.
25. *Why `LIVE_ENABLED=0`?* The live endpoints accept capture data and must never be on a shared or cloud copy.
26. *How do you know the PHP and TypeScript policy engines agree?* A script generates over 100 engineered cases; both suites replay them and compare digests.
27. *How is the live agent kept safe?* Standby until you accept, one capability, header bytes only, loopback only, dead-man switch, refuses to run as root.
28. *Why did the live pilot fail to detect the scan?* A per-flow model sees thousands of tiny flows with normal-looking features; the prototype was trained on 2015 lab data; 99.9% of flows were outside the training range.
29. *How much does AWS cost?* About 0.63 USD per day for the t3.small, paid from the credit; I stop the instance after the presentation.
30. *What would you change for production?* HTTPS, real authentication provider, secrets manager, managed database, monitoring, retraining on local traffic, and an analyst study.

**Tricky ones**

- *"Is your leakage result a failure?"* Yes for non-inferiority (+0.117 against a +0.10 margin); the policy trades some leakage for far fewer harmed benign hosts than the threshold rule, and the paper says exactly that.
- *"Why is the safety gate not met?"* The detector's false-alarm rate on protocol A is high; no policy setting can reach the benign-host target with that detector. That is detector-bound, not policy-bound.
- *"Did you cherry-pick?"* No: every hypothesis is listed with its verdict, and the 20-seed first pass is kept as superseded rather than deleted.
- *"Who wrote the text?"* Answer truthfully about your own process and tools; the repository's design files and log show your decisions and dated deviations.

---

## 13. Admit these before you are asked

| Limit | Honest wording |
|---|---|
| Benchmark only | "Both papers use UNSW-NB15 and generated streams; no production network." |
| Paper 2 is a simulation | "Costs are an operator choice; no optimal-cost claim." |
| Reduced matrix | "Ablations ran on protocol A only (deviation D9); the full original matrix was not run for compute reasons." |
| Live capture | "Implemented and tested; the pilot is small and negative; the model needs recalibration." |
| Benign live session | "One PC, one session of about 3.5 hours, no labels; not a false-alarm rate estimate." |
| Recommender | "Judged against our own rubric and a modelled analyst; no human study." |
| Cloud | "One instance, no HTTPS, demo accounts; it is a demo, not a security product." |
| Browsers | "Tested in Chromium; Firefox and Safari not verified." |

---

## 14. If something breaks during the demo

| Problem | Fix |
|---|---|
| Site does not load | `docker compose ps`; if a container is down, `docker compose up -d`; fallback `./start.sh` |
| Login fails | check the `.env` passwords; as a fallback use the read-only page set without signing in |
| Port 4200 busy | change `WEB_PORT` in `.env`, then `docker compose up -d` |
| EC2 site does not open | check the instance is running and the Security Group allows your source; fall back to the local stack |
| GitHub is slow | use the evidence screenshots in `docs/evidence/` |
| Everything fails | play `results/demo/flowwatch_demo.mp4`; it covers every part |

Good luck. Keep answers short, say "we found it does not hold" without apology, and point to the file that proves each claim.
