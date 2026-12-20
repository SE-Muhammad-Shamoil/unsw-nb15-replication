#!/usr/bin/env bash
# NEEDS ROOT (owner runs it: sudo lab/netns_down.sh). Deletes ONLY netns flowlab-a and veth fl-h.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "needs root: sudo $0" >&2; exit 1; }
ip netns del flowlab-a 2>/dev/null || true
ip link del fl-h 2>/dev/null || true
echo "lab down."
