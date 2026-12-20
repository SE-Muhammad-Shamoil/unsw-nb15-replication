#!/usr/bin/env bash
# Starts the Flowwatch capture agent with ONE privilege (CAP_NET_RAW), as YOUR user, not as root.
#   ./scripts/live-agent.sh [agent options]        e.g.  --iface wlan0   or   --dry-run
#   ./scripts/live-agent.sh --print-command        show the command without running anything
# It asks for sudo once (only to hand the capability to the agent), then drops to your user id/group with
# everything except net_raw removed from the permitted, inheritable, ambient and bounding sets, and no_new_privs set.
# The agent starts in STANDBY: no socket is opened and nothing is captured until you accept in the browser.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
agent="$here/../capture-agent/flowagent.py"
print_only=0
args=()
for a in "$@"; do
  if [ "$a" = "--print-command" ]; then print_only=1; else args+=("$a"); fi
done

if [ "$(id -u)" -ne 0 ]; then
  if [ "$print_only" = 1 ] && [ -z "${SUDO_UID:-}" ]; then
    uid="$(id -u)"; gid="$(id -g)"
  else
    echo "sudo is needed once, only to give the agent the net_raw capability (it will not run as root)." >&2
    exec sudo --preserve-env=PYTHONDONTWRITEBYTECODE -- "$0" "$@"
  fi
else
  if [ -z "${SUDO_UID:-}" ] || [ "${SUDO_UID}" = "0" ]; then
    echo "refusing to run as root without SUDO_UID: start this script as your normal user, it calls sudo itself." >&2
    exit 1
  fi
  uid="$SUDO_UID"; gid="${SUDO_GID:-$SUDO_UID}"
fi

cmd=(setpriv --reuid="$uid" --regid="$gid" --init-groups
     --inh-caps=+net_raw --ambient-caps=+net_raw --bounding-set=-all,+net_raw --no-new-privs
     env PYTHONDONTWRITEBYTECODE=1 python3 -I "$agent" "${args[@]}")
if [ "$print_only" = 1 ]; then printf '%q ' "${cmd[@]}"; echo; exit 0; fi
exec "${cmd[@]}"
