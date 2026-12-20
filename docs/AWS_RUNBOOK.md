# AWS runbook: deploy the IDS stack to EC2 (Modules 4 and 5)

You do the AWS console steps in your own browser, signed in to your own account. No AWS credentials ever go to the assistant or into this repository.
Everything else is scripted: `aws/user-data.sh` (server setup), `scripts/deploy_ec2.sh` (deploy and test), `ansible/` (monitoring packages in every container).

What runs on EC2: three containers (`ml` Flask model service, `php` API on 8080, `web` Angular site on 80), **replay and mock traffic only**. Live capture is local-only and is disabled (`LIVE_ENABLED=0`, no agent, no port 5055).

Budget: roughly **US$0.05 per hour while running** (about US$1.20 a day), about US$0.003 per hour for the disk when stopped. A 3-day marking window is well under US$5.

---

## 0. Before you start

- Install on your PC: `ssh`, `rsync`, `openssl`, `python3`, `curl` (all standard on Linux/macOS; on Windows use WSL).
- Find your public IP: open <https://checkip.amazonaws.com> in the browser. You need it for the Security Group (`203.0.113.7` in the examples below is a placeholder).

## 1. Region and billing alarm (do this first)

1. Top-right region selector: choose the region **closest to the people who will open the site** (for UNSW in Sydney: **Asia Pacific (Sydney) ap-southeast-2**; otherwise any region, e.g. us-east-1). Stay in the same region for every step below.
2. Billing alarm so a forgotten instance cannot surprise you:
   - Console search -> **Billing and Cost Management** -> **Billing preferences** -> tick **Receive CloudWatch billing alerts** (and **Receive PDF invoice / Free Tier alerts** by email) -> Save.
   - Console search -> **Budgets** -> **Create budget** -> **Use a template (simplified)** -> **Monthly cost budget** -> amount **10** USD, your e-mail -> Create. (Budgets work in every region and need no CloudWatch step; the classic CloudWatch billing alarm exists only in **us-east-1 (N. Virginia)**: **CloudWatch -> Alarms -> Create alarm -> Select metric -> Billing -> Total Estimated Charge**, threshold 5 USD, e-mail notification. Either one satisfies the step.)

## 2. Key pair

1. Console search -> **EC2** -> left menu **Network & Security -> Key Pairs** -> **Create key pair**.
2. Name `ids-key`, type **RSA** (or ED25519), format **.pem** -> Create. The browser downloads `ids-key.pem` once; AWS keeps only the public half.
3. On your PC protect it (SSH refuses open permissions):
   ```bash
   mkdir -p ~/.ssh && mv ~/Downloads/ids-key.pem ~/.ssh/ && chmod 400 ~/.ssh/ids-key.pem
   ```
4. **Never** commit, paste or upload this file anywhere except the GitHub secret in section 9 if you choose to use that workflow.

## 3. Security Group (least privilege)

EC2 -> **Network & Security -> Security Groups** -> **Create security group**

- Name `ids-sg`, description `IDS demo: ssh from owner, web and API`, VPC: the default VPC.
- **Inbound rules** (exactly these three):

| Type | Protocol | Port | Source | Why |
|---|---|---|---|---|
| SSH | TCP | 22 | **My IP** (`203.0.113.7/32`) | administration, deploy script, Ansible; never `0.0.0.0/0` |
| HTTP | TCP | 80 | Anywhere-IPv4 `0.0.0.0/0` | the Angular site (nginx) |
| Custom TCP | TCP | 8080 | Anywhere-IPv4 `0.0.0.0/0` | the PHP API: the browser calls it on the page's own host at port 8080 |

- **Outbound**: leave the default (all). The instance needs it to install packages and pull images.
- Nothing else: **no 5000** (the ML service is only reachable inside Docker and on `127.0.0.1`), **no 5055** (live agent, local-only), no 443 (no certificate in this demo; the site is plain HTTP, see "Limits" below).

If your home IP changes, edit the SSH rule (**Edit inbound rules -> My IP**).

## 4. Launch the instance

EC2 -> **Instances -> Launch instances**

| Field | Value | Reason |
|---|---|---|
| Name | `ids-demo` | |
| AMI | **Ubuntu Server 24.04 LTS (HVM), SSD** (64-bit x86) | brief requires Ubuntu or Amazon Linux |
| Instance type | **t3.medium** (2 vCPU, 4 GiB) | The Angular image build (`npm ci` + `ng build`) needs about 1.5-2 GiB and the three running containers about 0.7 GiB. t3.small (2 GiB) works only with the 2 GB swap that `user-data.sh` adds and builds slowly; t3.micro (1 GiB) fails. Price about US$0.042/h in us-east-1, about US$0.053/h in Sydney (check the EC2 pricing page: prices change). |
| Key pair | `ids-key` | |
| Network settings -> Edit | VPC default, **Auto-assign public IP: Enable**, **Select existing security group -> ids-sg** | |
| Storage | **20 GiB gp3** | images and build cache need about 8-10 GiB (the default 8 GiB is too small) |
| Advanced details -> **User data** | paste the complete contents of `aws/user-data.sh` | installs Docker Engine, the Compose plugin and swap |

Click **Launch instance**. After about a minute the instance shows **running** with a **Public IPv4 address** (and Public IPv4 DNS). Call it `<EC2_IP>`.

Wait about 3 minutes for user-data to finish. The deploy script waits for it automatically.

> No user-data? Connect (section 5) and run it by hand: `curl -fsSL` is not needed, just copy the file: `scp -i ~/.ssh/ids-key.pem aws/user-data.sh ubuntu@<EC2_IP>:~ && ssh -i ~/.ssh/ids-key.pem ubuntu@<EC2_IP> 'sudo bash user-data.sh'`.

## 5. Connect

```bash
ssh -i ~/.ssh/ids-key.pem ubuntu@<EC2_IP>
sudo tail -n 3 /var/log/ids-user-data.log   # should end with "user-data done: Docker version ..."
docker --version && docker compose version
exit
```

"Permission denied (publickey)": wrong key file or `chmod 400` missing. "Connection timed out": the SSH rule does not contain your current IP.

## 6. First deploy

From the repository root on your PC:

```bash
scripts/deploy_ec2.sh --host <EC2_IP> --key ~/.ssh/ids-key.pem
```

It copies the source to `/opt/ids`, writes the server's `.env` with freshly generated random secrets (ingest key and the two demo passwords; nothing from `.env.example`), runs `docker compose up -d --build --wait` (first build 5-10 minutes), then runs `scripts/e2e_api.py` and `scripts/gateway_smoke.py` against `http://<EC2_IP>:8080`, and finally limits CORS to `http://<EC2_IP>`. Repeating the command redeploys and keeps the secrets. `--skip-tests` skips the test step. Secrets are never printed.

Sign-in passwords for the screenshot (viewer and analyst):

```bash
ssh -i ~/.ssh/ids-key.pem ubuntu@<EC2_IP> "grep '^DEMO_' /opt/ids/.env"
```

## 7. Verify publicly

From your PC (and ideally also from a phone on mobile data, which proves it is open to the internet):

```bash
curl -s http://<EC2_IP>:8080/api/health
curl -sI http://<EC2_IP>/ | head -n 1                 # HTTP/1.1 200 OK
curl -s -o /dev/null -w "%{http_code}\n" http://<EC2_IP>:5000/health --max-time 5   # must fail (000): port 5000 is closed
```

In a browser open `http://<EC2_IP>/` : the Flowwatch site loads, sign in as `analyst` on the Alerts page (this proves the browser reaches the API on port 8080). Use `http://`, not `https://`.

## 8. Ansible: monitoring tools in every container

Run it on the instance (where the Docker daemon is):

The deploy script already copied `ansible/` to `/opt/ids/ansible`.

```bash
ssh -i ~/.ssh/ids-key.pem ubuntu@<EC2_IP>
sudo apt-get install -y ansible
cd /opt/ids/ansible
ansible-galaxy collection install -r requirements.yml
ansible-playbook install_monitoring.yml 2>&1 | tee ~/ansible_run1.txt   # installs, changed > 0
ansible-playbook install_monitoring.yml 2>&1 | tee ~/ansible_run2.txt   # changed=0 (idempotent)
```

Or from your PC without logging in: `export DOCKER_HOST=ssh://ubuntu@<EC2_IP>` (needs `ssh-add ~/.ssh/ids-key.pem` first), then `cd ansible && ansible-playbook install_monitoring.yml`. Details: `ansible/README.md`.

## 9. Optional: deploy from GitHub Actions

Workflow `.github/workflows/deploy-ec2.yml` (manual run: **Actions -> Deploy to EC2 -> Run workflow**; it also runs after a green quality gate on `main`). It does nothing unless both repository secrets exist:

1. GitHub repo -> **Settings -> Secrets and variables -> Actions -> New repository secret**.
2. `EC2_HOST` = `<EC2_IP>`; `EC2_SSH_KEY` = the full text of `ids-key.pem` including the `-----BEGIN` / `-----END` lines. Optional **variable** `EC2_USER` (default `ubuntu`).
3. The SSH rule in the Security Group allows only your IP, so a GitHub runner cannot connect. Either temporarily open 22 to `0.0.0.0/0` for the run (then close it again) or skip this section; the script from your own PC is the primary path. Say this honestly in the viva.
4. After a stop/start the public IP changes: update `EC2_HOST`.

## 10. Evidence to capture for the README

Put files in `docs/evidence/` and link them from the README (item 5 of the evidence list).

1. **EC2 specs**: console -> Instances -> select `ids-demo` -> *Details* tab (instance type, AMI, public IPv4, key pair, VPC) -> screenshot `ec2_instance.png`. Add `ssh ... 'uname -a; lsb_release -d; free -h; df -h /; nproc'` output as `ec2_specs.txt`.
2. **Security Group rules**: Security Groups -> `ids-sg` -> *Inbound rules* tab -> `sg_inbound.png` (shows 22 from your IP /32, 80, 8080 only).
3. **Live URL**: browser at `http://<EC2_IP>/` with the address bar visible, signed in and on the Alerts page -> `live_url.png`; also the terminal output of the section 7 `curl` commands -> `live_curl.txt`.
4. **Ansible output**: `ansible_run1.txt` (changes) and `ansible_run2.txt` (`changed=0`) from section 8; the repository already contains local reference runs with the same names in `docs/evidence/`.
5. `docker compose ps` on the instance -> `ec2_compose_ps.txt`.

## 11. Stop and teardown (avoid charges)

| Goal | Action | What stops costing |
|---|---|---|
| Pause between sessions | Instances -> select -> **Instance state -> Stop** | compute (about 95%); the 20 GiB disk (about US$1.6/month) and any Elastic IP still cost. **The public IP changes on the next start**: redeploy with the new IP (`scripts/deploy_ec2.sh` again, it re-points CORS) |
| Finished for good | Instances -> **Instance state -> Terminate** (this deletes the disk and the database) | everything for the instance |
| Cleanup | Key Pairs -> delete `ids-key`; Security Groups -> delete `ids-sg` (after the instance is gone); delete the local `.pem` | nothing billed, but tidy |

Check **Billing and Cost Management -> Bills** the next day to confirm nothing is running (also look in other regions via **EC2 Global view**).

## Limits and honest notes

- The site is HTTP only (no certificate), so `COOKIE_SECURE=0`. For a domain with HTTPS you would add a certificate (for example Caddy or an ALB) and set `COOKIE_SECURE=1`, `COOKIE_SAMESITE=None`, 443 in the Security Group.
- Demo accounts exist (`viewer`, `analyst`) with random passwords created at the first deploy; the data is replay/mock only.
- Packages installed by Ansible live in the running containers and disappear when a container is recreated (`docker compose up --build`). Re-run the playbook after a redeploy. Baking them into the images would be the permanent alternative.
