# Live capture S0 probe (2026-12-21)

Read-only: `command -v`, `pacman -Q`, `pacman -Si`, `yay -Si/-Ss` (query only). Nothing was installed.
Python: system `python3` 3.14.10; project `.venv` 3.12.15 (xgboost 3.4.1, scikit-learn 1.10.0). The agent is stdlib only and must run on both.

| Tool | Installed | Repo (`pacman -Si`) | AUR (`yay`, query) | Role |
|---|---|---|---|---|
| python-scapy | no | extra 2.8.0-1 | n/a | not needed (agent has its own parser); optional pcap crafting |
| tshark (wireshark-cli) | **yes**, 5.0.1-1 (`dumpcap` already has `cap_net_raw,cap_net_admin`) | extra | n/a | V1 reference tool |
| tcpdump | no | extra 4.99.7-2 | n/a | owner records lab pcaps (S8) |
| nmap (and `nping`) | no | extra 7.993-2 | n/a | scan scripts (S9) |
| hping3 | no | extra `hping` 3.0.0-6 | n/a | optional SYN burst (nping covers it) |
| argus (network flow tool) | no | not in repos | **no**: the AUR package named `argus` (3.0-1) is an unrelated monitoring tool ("auxiliary reliable guardian undertaking system"); no `argus-clients` | not obtainable by package |
| zeek | no | not in repos | AUR `zeek` 8.0.6-1 (flagged out of date 2026-04-21; source build, slow) | optional protocol sanity only |
| setpriv (util-linux 2.42.4) | **yes** `/usr/bin/setpriv` | core | n/a | agent privilege drop |
| ip, unshare | yes | | | netns scripts |
| libpcap 1.11.1 | yes | core | | |
| yay | yes (`/usr/bin/yay`); paru no | | | |

## V1 reference-tool decision
Argus (the network flow tool from openargus.org) is **not obtainable from pacman or the AUR**. Per the decision note section 9, V1 uses **tshark plus formula identity checks** (`tshark -z conv,tcp/udp/ip` and field extraction for counts, bytes, times, handshake times). `sload`, `dload`, `sloss`, `dloss`, `sjit`, `djit` cannot be validated against an independent tool, so **`live_core` (21 features) ships**. Building Argus from source is possible but is the owner's decision, not scheduled.

## Exact install commands for the owner (sudo, not run)
Needed for S7/S8/S9 (lab, pcaps, scans):
```bash
sudo pacman -S --needed tcpdump nmap
```
Optional (SYN burst via hping, scapy for crafting):
```bash
sudo pacman -S --needed hping python-scapy
```
Not recommended / optional: `yay -S zeek` (large source build, out of date flag), Argus from source.
tshark is already installed (non-root capture needs the `wireshark` group; not required, V1 reads pcaps only).
