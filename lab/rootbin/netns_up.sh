#!/usr/bin/env bash
# NEEDS ROOT (owner runs it: sudo lab/netns_up.sh). Creates ONLY the lab pair: netns flowlab-a with veth fl-a <-> fl-h.
# Host side 10.77.0.1, namespace side 10.77.0.2 (attacker) and 10.77.0.3 (benign client). No default route, no
# forwarding, no NAT: nothing in the namespace can reach any other network.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "needs root: sudo $0" >&2; exit 1; }
if ip netns list | grep -qw flowlab-a || ip link show fl-h >/dev/null 2>&1; then
  echo "lab already exists; run lab/netns_down.sh first" >&2; exit 1
fi
ip netns add flowlab-a
ip link add fl-h type veth peer name fl-a
ip link set fl-a netns flowlab-a
ip addr add 10.77.0.1/24 dev fl-h
ip link set fl-h up
ip netns exec flowlab-a ip addr add 10.77.0.2/24 dev fl-a
ip netns exec flowlab-a ip addr add 10.77.0.3/24 dev fl-a
ip netns exec flowlab-a ip link set fl-a up
ip netns exec flowlab-a ip link set lo up
echo "lab up. routes inside the namespace (must show only 10.77.0.0/24):"
ip netns exec flowlab-a ip route
ip netns exec flowlab-a ping -c 1 -W 1 10.77.0.1 >/dev/null && echo "veth reachable: ok"
