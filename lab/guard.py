"""Safety guard for every lab script. Nothing here sends traffic.

Rules (decision note section 3.2): only lab addresses (10.77.0.0/24 and 127.0.0.0/8, IPv4 literals, never a host
name), capped counts, rates and durations, only the lab interfaces, and no target taken from an argument, a file or
the network. Scripts default to a dry run and only act with --execute.
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import re
import sys

LAB_NET = ipaddress.ip_network("10.77.0.0/24")
LOOPBACK = ipaddress.ip_network("127.0.0.0/8")
NETNS = "flowlab-a"
HOST_IF, NS_IF = "fl-h", "fl-a"
HOST_ADDR, ATTACKER_ADDR, BENIGN_ADDR = "10.77.0.1", "10.77.0.2", "10.77.0.3"
ALLOWED_IFACES = frozenset({"lo", HOST_IF, NS_IF})

MAX_PACKETS = 20000      # SYN burst
MAX_DATAGRAMS = 5000     # UDP burst and fuzzer
MAX_RATE_PPS = 2000
MAX_DURATION_S = 120
MAX_PORTS = 1024
MAX_REQUESTS = 2000      # benign loops
MODES = ("netns", "lo")


class GuardError(ValueError):
    """Raised for anything outside the lab's limits. Scripts let it propagate: a refusal is a hard stop."""


_DOTTED = re.compile(r"^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$")


def check_ip(addr: object) -> str:
    if not isinstance(addr, str) or not _DOTTED.match(addr):
        raise GuardError(f"refused: {addr!r} is not an IPv4 literal (host names are never accepted)")
    ip = ipaddress.IPv4Address(addr)
    if ip in LAB_NET or ip in LOOPBACK:
        return addr
    raise GuardError(f"refused: {addr} is outside the lab (10.77.0.0/24, 127.0.0.0/8)")


def check_port(port: object) -> int:
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise GuardError(f"refused: bad port {port!r}")
    return port


def _cap(value: object, cap: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise GuardError(f"refused: {name} must be a positive integer, got {value!r}")
    if value > cap:
        raise GuardError(f"refused: {name}={value} is over the cap of {cap}")
    return value


def check_count(n: object, cap: int, name: str = "count") -> int:
    return _cap(n, cap, name)


def check_rate(r: object) -> int:
    return _cap(r, MAX_RATE_PPS, "rate")


def check_duration(s: object) -> int:
    return _cap(s, MAX_DURATION_S, "duration")


def check_iface(name: object) -> str:
    if name not in ALLOWED_IFACES:
        raise GuardError(f"refused: interface {name!r} is not a lab interface {sorted(ALLOWED_IFACES)}")
    return name  # type: ignore[return-value]


def visible_interfaces() -> set[str]:
    return set(os.listdir("/sys/class/net"))


def check_isolated(mode: str) -> None:
    """In netns mode the script must run inside the lab namespace, where only lo and fl-a exist: from there nothing
    else can be reached. (Reads sysfs, needs no privilege.) Loopback mode only ever targets 127.0.0.0/8."""
    if mode == "lo":
        return
    extra = visible_interfaces() - ALLOWED_IFACES
    if extra:
        raise GuardError(f"refused: not inside the lab namespace, extra interfaces visible: {sorted(extra)}. "
                         f"Run through: sudo /usr/local/lib/ids-lab/ns-run python3 <script> --execute")


def endpoints(mode: str, role: str) -> tuple[str | None, str]:
    """(source address to bind or None, destination address). Fixed constants: never from user input."""
    if mode not in MODES:
        raise GuardError(f"refused: unknown mode {mode!r}")
    if mode == "lo":
        return None, check_ip("127.0.0.1")
    if role == "server":
        return None, check_ip(HOST_ADDR)
    src = ATTACKER_ADDR if role == "attacker" else BENIGN_ADDR
    return check_ip(src), check_ip(HOST_ADDR)


def base_parser(description: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--mode", choices=MODES, default="netns", help="netns (veth lab, default) or lo (loopback)")
    ap.add_argument("--execute", action="store_true", help="really send traffic (default: dry run, nothing is sent)")
    ap.add_argument("--dry-run", action="store_true", help="explicit dry run (the default)")
    return ap


def finish(args: argparse.Namespace, plan: list[str], runner, role: str = "attacker") -> int:  # role: attacker|client|server
    """Print the plan; run `runner()` only with --execute and only if the isolation check passes."""
    for line in plan:
        print(("PLAN: " if not args.execute or args.dry_run else "RUN:  ") + line)
    if args.dry_run or not args.execute:
        print("DRY RUN: nothing was sent.")
        return 0
    if role != "server":  # servers bind one explicit lab address on the host; clients/attackers must be in the namespace
        check_isolated(args.mode)
    runner()
    return 0


def main_guard(fn) -> int:
    try:
        return fn()
    except GuardError as e:
        print(e, file=sys.stderr)
        return 3
