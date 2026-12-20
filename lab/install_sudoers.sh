#!/usr/bin/env bash
# One-off installer (run as: sudo bash lab/install_sudoers.sh). Copies the five lab wrappers from lab/rootbin/ to a ROOT-OWNED
# folder and adds a sudoers rule that lets your user run exactly those five files without a password.
# Why root-owned copies: a passwordless rule on files you can edit would be a root escalation.
# Remove again with:  sudo rm -rf /usr/local/lib/ids-lab /etc/sudoers.d/ids-lab
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as: sudo bash $0" >&2; exit 1; }
user="${SUDO_USER:-}"; [ -n "$user" ] && [ "$user" != root ] || { echo "run it with sudo from your normal user" >&2; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; project="$(dirname "$here")"
dest=/usr/local/lib/ids-lab
install -d -m 0755 -o root -g root "$dest"
for f in netns_up.sh netns_down.sh ns-run lab-tcpdump agent-run; do
  sed "s#@PROJECT@#$project#g" "$here/rootbin/$f" > "$dest/$f"
  chown root:root "$dest/$f"; chmod 0755 "$dest/$f"
  bash -n "$dest/$f"
done
tmp="$(mktemp)"
printf '%s ALL=(root) NOPASSWD: %s/netns_up.sh, %s/netns_down.sh, %s/ns-run, %s/lab-tcpdump, %s/agent-run\n' "$user" "$dest" "$dest" "$dest" "$dest" "$dest" > "$tmp"
visudo -cf "$tmp"
install -m 0440 -o root -g root "$tmp" /etc/sudoers.d/ids-lab
rm -f "$tmp"
visudo -c
echo "installed. Allowed without password for $user: $(ls $dest | tr '\n' ' ')"
