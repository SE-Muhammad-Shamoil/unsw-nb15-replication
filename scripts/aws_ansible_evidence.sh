#!/usr/bin/env bash
# Runs the monitoring playbook on the EC2 instance twice (changed, then unchanged) and pulls the evidence home.
# usage: scripts/aws_ansible_evidence.sh HOST KEY
set -euo pipefail
H="$1"; K="$2"; here="$(cd "$(dirname "$0")/.." && pwd)"; out="$here/docs/evidence"; mkdir -p "$out"
S="ssh -i $K -o StrictHostKeyChecking=accept-new ubuntu@$H"
$S 'sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ansible >/dev/null && cd /opt/ids/ansible && ansible-galaxy collection install -r requirements.yml >/dev/null'
$S 'cd /opt/ids/ansible && ansible-playbook install_monitoring.yml 2>&1 | tee ~/ansible_run1.txt | tail -12'
$S 'cd /opt/ids/ansible && ansible-playbook install_monitoring.yml 2>&1 | tee ~/ansible_run2.txt | tail -12'
scp -i "$K" "ubuntu@$H:~/ansible_run1.txt" "$out/aws_ansible_run1.txt"
scp -i "$K" "ubuntu@$H:~/ansible_run2.txt" "$out/aws_ansible_run2.txt"
$S 'uname -a; lsb_release -d; free -h; df -h /; nproc; sudo docker compose -f /opt/ids/compose.yaml ps' > "$out/ec2_specs.txt" 2>&1
echo "evidence written to $out"
