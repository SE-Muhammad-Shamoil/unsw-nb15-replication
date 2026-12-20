#!/usr/bin/env bash
# EC2 user-data for Ubuntu 24.04: installs Docker Engine + the Compose plugin, adds 2 GB swap
# (npm build of the Angular image is memory hungry) and prepares /opt/ids. Safe to run twice.
# Paste it in "Advanced details -> User data" when launching, or run it with: sudo bash user-data.sh
# Progress log: /var/log/ids-user-data.log
set -euo pipefail
exec > >(tee -a /var/log/ids-user-data.log) 2>&1
export DEBIAN_FRONTEND=noninteractive

echo "== $(date -u +%FT%TZ) user-data start"

# --- Docker Engine and Compose plugin from Docker's official apt repository ----------------
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y ca-certificates curl gnupg rsync
  install -m 0755 -d /etc/apt/keyrings
  if [ ! -s /etc/apt/keyrings/docker.asc ]; then
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
  fi
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl enable --now docker

# --- let the login user run docker without sudo (takes effect at the next login) ------------
if id ubuntu >/dev/null 2>&1; then
  usermod -aG docker ubuntu
fi

# --- 2 GB swap so a 2-4 GB instance survives the Angular build ------------------------------
if ! swapon --show | grep -q /swapfile; then
  if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
  fi
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# --- deploy folder owned by the login user ---------------------------------------------------
install -d -o ubuntu -g ubuntu /opt/ids 2>/dev/null || install -d /opt/ids

# --- marker the deploy script and the runbook check ------------------------------------------
touch /var/lib/ids-user-data.done
echo "== $(date -u +%FT%TZ) user-data done: $(docker --version); $(docker compose version)"
