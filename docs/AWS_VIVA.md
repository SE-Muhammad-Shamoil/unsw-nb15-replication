# Viva notes: EC2 deployment and Ansible (Modules 4 and 5)

## 60-second story
The same three-container compose stack that runs on my laptop (`ml` Flask model, `php` API, `web` Angular on nginx) runs on one Ubuntu 24.04 EC2 instance. A script sets up the server, one script deploys and tests it over SSH, and an Ansible playbook installs the monitoring tools (htop, curl, net-tools) in every container in one execution and reports no change on the second run. The hosted demo replays recorded traffic; live capture is local only.

## What to show, in order
1. **Console: instance** (EC2 -> Instances -> `ids-demo` -> Details): Ubuntu 24.04, t3.medium, public IP, key pair.
2. **Console: Security Group** `ids-sg` inbound: 22 from my IP only, 80 and 8080 open; nothing else.
3. **Browser: live URL** `http://<EC2_IP>/`, sign in as analyst, open Alerts (proves the page talks to the API on 8080).
4. **Terminal: SSH and containers**
   ```bash
   ssh -i ~/.ssh/ids-key.pem ubuntu@<EC2_IP>
   docker --version && docker compose version
   cd /opt/ids && docker compose ps
   ```
5. **Public check from my laptop**: `curl -s http://<EC2_IP>:8080/api/health`, and `curl -m 5 http://<EC2_IP>:5000/health` fails (port closed).
6. **Ansible** (on the instance):
   ```bash
   cd /opt/ids/ansible
   cat inventory.ini
   ansible-playbook install_monitoring.yml   # changed=1 for ids-ml, ids-php, ids-web
   ansible-playbook install_monitoring.yml   # changed=0 everywhere (idempotent)
   docker exec ids-web htop --version; docker exec ids-php curl --version | head -n1; docker exec ids-ml netstat -V
   ```
7. **Redeploy**: `scripts/deploy_ec2.sh --host <EC2_IP> --key ~/.ssh/ids-key.pem` (repeatable, keeps the secrets), or the GitHub **Deploy to EC2** workflow.
8. Mention billing: stop or terminate after marking.

## Likely questions
- **Why t3.medium?** The Angular image build needs about 2 GiB; with the three runtime containers 4 GiB is comfortable. t3.small works only with swap and is slow; t3.micro fails.
- **Why these Security Group ports?** 22 for administration, restricted to my IP (a public SSH port gets brute-forced within minutes); 80 for the site; 8080 because the browser calls the PHP API directly on the page's host at port 8080. The ML service (5000) is deliberately closed and bound to `127.0.0.1`; it is reached only from the PHP container over the Docker network.
- **Why not HTTPS?** Scope and cost: no domain or certificate for a marking demo. It would need a certificate (Caddy or a load balancer), 443 in the group and `COOKIE_SECURE=1`. I state it as a limit.
- **How do you handle secrets?** The deploy script generates a random ingest key and demo passwords on the server (`.env`, mode 600), never prints them, and reuses them on redeploys. The key pair never enters the repository. In GitHub the key is an Actions secret and the workflow is skipped without it.
- **How does Ansible reach the containers without SSH?** `community.docker.docker` connection: `docker exec` through the Docker daemon on the instance. No SSH server or Python is needed inside the containers.
- **The web image is Alpine and has no Python. How does Ansible work there?** Fact gathering is off and the tasks use `raw`, which only needs `/bin/sh`; the script chooses `apk` or `apt-get`.
- **How is it idempotent?** Before installing, the script checks the package database (`dpkg-query` or `apk info -e`) and installs only missing packages; it prints a `CHANGED:` marker only then, and `changed_when` keys on it. The verify task has `changed_when: false`.
- **How do you know it covers every container?** Play 1 compares `docker ps` for the compose project with the inventory and fails on any difference.
- **Are the packages permanent?** No: they live in the container layer and vanish when the container is recreated. A permanent fix is putting them in the Dockerfiles; the task asks for configuration of running containers, so the playbook is re-run after a redeploy.
- **Why is live capture off on EC2?** It needs raw access to a user's own interfaces; the hosted site serves replay data only, and `LIVE_ENABLED=0` with no agent and no port 5055.
- **What if the IP changes?** A stopped and started instance gets a new public IP (no Elastic IP to avoid cost); rerun the deploy script with the new IP, which also resets the CORS origin.
- **Why can the GitHub workflow not SSH in by default?** Port 22 only allows my IP and GitHub runner IPs vary; the primary path is the script from my machine, the workflow is an optional extra (open 22 briefly if I use it).
- **What would you do in production?** Elastic IP or DNS, HTTPS, a private subnet for `ml`, an image registry instead of building on the instance, packages baked into images, Ansible over SSH to many hosts, remote state in S3 and CloudWatch alarms.
