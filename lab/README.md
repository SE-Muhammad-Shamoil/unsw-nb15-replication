# Flowwatch lab (live-capture validation)

A closed test network on your own machine: network namespace `flowlab-a` joined to the host by a veth pair
(`fl-a` inside, `fl-h` on the host). Addresses: host/target `10.77.0.1`, attacker `10.77.0.2`, benign client `10.77.0.3`.
There is no default route, no forwarding and no NAT: nothing in the lab can reach another network.

**Every script defaults to a dry run** (prints the plan, sends nothing). Traffic is sent only with `--execute`.
`guard.py` refuses any address outside `10.77.0.0/24` and `127.0.0.0/8`, host names, counts/rates over the caps
(20,000 SYN packets, 5,000 datagrams, 2,000 packets/s, 120 s), and any interface other than `lo`, `fl-h`, `fl-a`.
No script accepts a target as an argument. Attack scripts also refuse to run unless the only interfaces visible are
the lab ones (i.e. inside the namespace). Nothing is written to disk by the scripts; pcaps are recorded by you.

| File | Needs sudo? | What it does |
|---|---|---|
| `netns_up.sh` | **YES (root)** | creates only netns `flowlab-a` and veth `fl-a`/`fl-h`, addresses above |
| `netns_down.sh` | **YES (root)** | deletes only those |
| `guard.py` | no | limits and checks, imported by all scripts |
| `benign_http.py`, `benign_udp_echo.py`, `benign_dns.py` | no (run inside the namespace with sudo for `ip netns exec`) | server on the host side (`--role server`), client in the namespace (`--role client`) |
| `benign_ping.py` | no (ns entry needs sudo) | ICMP echo |
| `attack_nmap_connect.py` | ns entry needs sudo | `nmap -sT` of ports 1..N |
| `attack_nmap_syn.py` | **YES (raw sockets)** | `nmap -sS` |
| `attack_nmap_udp.py` | **YES (raw sockets)** | `nmap -sU --top-ports N` |
| `attack_syn_burst.py` | **YES (raw sockets)** | bounded `nping` SYN burst |
| `attack_udp_burst.py`, `attack_fuzz.py` | ns entry needs sudo | bounded UDP datagram burst / seeded random-byte datagrams |
| `../scripts/live_validate.py` | `--execute` needs sudo | plan (`--dry-run`), run orchestration, offline `--score PCAP` |

Entering the namespace is what needs root (`sudo ip netns exec flowlab-a ...`); the Python scripts themselves are unprivileged
except the ones marked raw sockets (nmap -sS/-sU and nping).

## Owner steps, in order
```bash
sudo pacman -S --needed tcpdump nmap          # one-off (see docs/handoff/03_live_capture_PROBE.md)
less lab/guard.py lab/netns_up.sh             # review: they are short
sudo lab/netns_up.sh
.venv/bin/python scripts/live_validate.py --dry-run
sudo lab/netns_down.sh                        # when finished
```
Recording a pcap of lab traffic (lab only, never your normal traffic): `sudo tcpdump -i fl-h -s 96 -w results/live/pcaps/NAME.pcap`
in another terminal while a script runs; then `scripts/live_validate.py --score results/live/pcaps/NAME.pcap --run-id ID --script NAME`.
