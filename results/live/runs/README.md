# INVALID files in this folder (2026-12-21)

The `pilot-20261221-055243-*.manifest.jsonl` files come from a smoke attempt in which the lab network could not be created
(`ip link add ... type veth` failed with "Unknown device type": the running kernel 7.3.8-arch1-1 has no module directory because
pacman installed 7.3.9, so `veth` cannot be loaded until the machine is rebooted). Every script in those runs failed with
"Network is unreachable", no pcap was recorded, and nothing was scored. Do not use them. After a reboot, run
`python scripts/live_session.py --runs 3 --gap 20` (it aborts early if the lab cannot be created).
