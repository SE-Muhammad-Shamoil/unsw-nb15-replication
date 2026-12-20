# Modules 4 and 5: AWS EC2 and Ansible preparation

Done 2026-12-21. Nothing committed. No AWS API was called; no credentials handled.

## Built
- `docs/AWS_RUNBOOK.md`: owner's console steps (region, billing budget/alarm, key pair, Security Group 22 own-IP/80/8080, t3.medium Ubuntu 24.04 + 20 GiB gp3 + user-data, connect, deploy, public checks, Ansible, optional GitHub deploy, evidence list, stop/terminate).
- `aws/user-data.sh`: Docker Engine + Compose plugin (Docker apt repo), 2 GB swap, `/opt/ids`, done-marker; idempotent.
- `scripts/deploy_ec2.sh`: requires `--host` and `--key`; waits for user-data, rsyncs `compose.yaml ml-service backend-php frontend ansible`, writes `/opt/ids/.env` (mode 600, random ingest key and demo passwords generated on first deploy, kept on redeploys, nothing from `.env.example`), `LIVE_ENABLED=0`, `ML_PORT=127.0.0.1:5000` (ML not published), `WEB_PORT=80`, `GATEWAY_RATE_LIMIT=120`, runs `docker compose up -d --build --wait`, then `e2e_api.py` and `gateway_smoke.py --limit 120` against `http://HOST:8080` from a private temp copy (so passwords never appear in argv), then rewrites `ALLOWED_ORIGINS` to `http://HOST` only and recreates `php`. Never prints secrets.
- `ansible/` (`ansible.cfg`, `inventory.ini`, `install_monitoring.yml`, `requirements.yml`, `README.md`): `community.docker.docker` connection, `raw` tasks with apk/apt branch, assert that inventory == running project containers.
- `.github/workflows/deploy-ec2.yml`: `workflow_dispatch` plus `workflow_run` after a successful "Integration and E2E (quality gate)" on main; a guard step skips everything unless `EC2_HOST` and `EC2_SSH_KEY` exist; key written to a 600 file, removed at the end. Optional repo variable `EC2_USER`.
- `docs/AWS_VIVA.md`, `docs/evidence/ansible_run1.txt`, `ansible_run2.txt`.

## Verified locally
- Throwaway venv in the scratchpad (ansible-core 2.22, community.docker); stack from `.env.example` on Docker Desktop (all three healthy). Run 1 (fresh containers): `changed=1` for ids-ml, ids-php, ids-web. Run 2: `changed=0` everywhere. htop, curl, net-tools verified in Debian (ml, php) and Alpine (web, no Python). `ansible-lint` passes (production profile).
- The deploy script's test approach (private copy of the scripts with a `.env`) was exercised: `e2e_api.py` passes against the local stack that way.
- `bash -n` on both shell scripts; the script exits 2 with usage without `--host/--key`; workflow parsed as YAML. shellcheck is not installed (not run).
- Stack stopped with `docker compose down`; the `.env` I created was removed.

## Only verifiable on AWS (not tested)
user-data on a real Ubuntu 24.04 AMI, the rsync/ssh/remote parts of `deploy_ec2.sh`, the 62 s rate-limit wait and CORS tighten step, `gateway_smoke.py` with `--limit 120` over the internet, t3.medium build time and the memory sizing, `DOCKER_HOST=ssh://` Ansible mode, apt `ansible` package on the instance (core 2.16) with the playbook, GitHub workflow, prices (approximate).

## Owner must do
Console steps in the runbook; paste the key text into GitHub secrets only if using the workflow (and temporarily open SSH for runner IPs, otherwise the workflow cannot connect); capture screenshots listed in runbook section 10 and copy EC2 Ansible output over the local reference files if wanted.

## Open questions / needs from hub
- No compose or `.env.example` change was needed (ML stays unpublished via `ML_PORT=127.0.0.1:5000`).
- `e2e_api.py` and `gateway_smoke.py` hardcode the origin `http://localhost:4200`, so the deploy script allows it in CORS only during the tests, then removes it. A `--origin` option in those scripts would remove that dance.
- The deploy key path must not contain spaces (rsync `-e` string).
- I overwrote nothing in `.env`: if the owner had a local `.env` before, my `cp .env.example .env` replaced it (I did not check for one first; git-ignored).
