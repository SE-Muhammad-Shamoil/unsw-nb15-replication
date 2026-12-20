# Ansible: monitoring tools in every container

`install_monitoring.yml` installs and verifies **htop, curl and net-tools** in every running container of the compose project `ids` (`ids-ml`, `ids-php`, `ids-web`) in one execution.

| File | Purpose |
|---|---|
| `inventory.ini` | one host per container, connection `community.docker.docker` (`docker exec`), user `root` |
| `install_monitoring.yml` | play 1 checks that the inventory equals the running containers of the project; play 2 installs and verifies |
| `ansible.cfg` | inventory path, no fact gathering needs, task timing |
| `requirements.yml` | collections `community.docker`, `ansible.posix` |

## Run (on the EC2 instance, or on a PC with Docker)

```bash
sudo apt-get install -y ansible          # or: pipx install ansible-core
cd ansible
ansible-galaxy collection install -r requirements.yml
docker compose -f ../compose.yaml up -d --wait   # the stack must be running (from /opt/ids on EC2)
ansible-playbook install_monitoring.yml          # first run: changed=1 per container
ansible-playbook install_monitoring.yml          # second run: changed=0
```

From a PC against EC2 (the Docker CLI honours `DOCKER_HOST`): `ssh-add ~/.ssh/ids-key.pem; export DOCKER_HOST=ssh://ubuntu@<EC2_IP>; ansible-playbook install_monitoring.yml`. Play 1 runs `docker ps` the same way.

## How it works

- The containers are different: `ml` and `php` are Debian (apt), `web` is Alpine (apk) with **no Python**. Therefore `gather_facts: false` and the tasks use the `raw` module, which needs only `/bin/sh`. One shell block picks `apk` or `apt-get`, installs only what is missing and prints `CHANGED:<packages>` only when it installed something; `changed_when` reads that marker, which makes the second run `changed=0`.
- The verify task runs `htop --version`, `curl --version`, `netstat -V` and checks `ifconfig` exists; it never reports `changed`.
- The assert in play 1 fails if a running container of the project is not in the inventory (so the playbook really covers *every* container) or an inventory host is not running.
- Installed packages live in the container's writable layer: recreating a container (`docker compose up --build`, `--force-recreate`) removes them; run the playbook again.
- Reference output from a local run: `docs/evidence/ansible_run1.txt` and `ansible_run2.txt`.
