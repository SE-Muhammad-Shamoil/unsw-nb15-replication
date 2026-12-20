"""Shared helpers: address parsing, prefixes, protected sets, source validation and a small JSON-schema checker.

Addresses are opaque strings except for these functions. The TypeScript engine implements the same functions
(`prevention-engine.ts`) and both are tested on `prevention_cases.json`.
"""
from __future__ import annotations


def is_validated(proto: str, tcprtt: float) -> bool:
    """Source-validated flow: TCP and a measured handshake round trip (both legs seen; an off-path spoofer cannot make that)."""
    return proto == "tcp" and tcprtt > 0


def parse_addr(s: str):
    """Return (version, int) or None. Strict: IPv4 dotted quad without leading zeros, IPv6 hex groups with at most one '::'."""
    if not isinstance(s, str):
        return None
    if "." in s and ":" not in s:
        parts = s.split(".")
        if len(parts) != 4:
            return None
        v = 0
        for p in parts:
            if not p.isascii() or not p.isdigit() or len(p) > 3 or (len(p) > 1 and p[0] == "0"):
                return None
            n = int(p)
            if n > 255:
                return None
            v = (v << 8) | n
        return (4, v)
    if ":" in s and "." not in s:
        if s.count("::") > 1 or ":::" in s:
            return None
        if "::" in s:
            head, tail = s.split("::")
            hp = head.split(":") if head else []
            tp = tail.split(":") if tail else []
            if len(hp) + len(tp) > 7:
                return None
            groups = hp + ["0"] * (8 - len(hp) - len(tp)) + tp
        else:
            groups = s.split(":")
            if len(groups) != 8:
                return None
        v = 0
        for g in groups:
            if not (1 <= len(g) <= 4) or any(c not in "0123456789abcdefABCDEF" for c in g):
                return None
            v = (v << 16) | int(g, 16)
        return (6, v)
    return None


def prefix_of(s: str) -> str:
    """/24 for IPv4, /48 for IPv6; an invalid address is its own prefix."""
    a = parse_addr(s)
    if a is None:
        return s
    ver, v = a
    if ver == 4:
        return f"{(v >> 24) & 255}.{(v >> 16) & 255}.{(v >> 8) & 255}.0/24"
    g = [(v >> (16 * (7 - i))) & 0xFFFF for i in range(3)]
    return f"{g[0]:x}:{g[1]:x}:{g[2]:x}::/48"


def parse_cidr(s: str):
    """Return (version, network_int, bits) or None; a bare address is a host route."""
    if "/" in s:
        a, b = s.split("/", 1)
        if not b.isascii() or not b.isdigit():
            return None
        n = int(b)
    else:
        a, n = s, None
    p = parse_addr(a)
    if p is None:
        return None
    ver, v = p
    width = 32 if ver == 4 else 128
    if n is None:
        n = width
    if n > width:
        return None
    return (ver, v >> (width - n), n)


def in_cidr(addr, net) -> bool:
    """addr is (ver, int) from parse_addr, net from parse_cidr."""
    if addr is None or net is None or addr[0] != net[0]:
        return False
    width = 32 if addr[0] == 4 else 128
    return (addr[1] >> (width - net[2])) == net[1]


_NEVER = [parse_cidr(c) for c in (
    "127.0.0.0/8", "169.254.0.0/16", "224.0.0.0/4", "255.255.255.255/32", "0.0.0.0/32",
    "::1/128", "::/128", "fe80::/10", "ff00::/8")]


def is_builtin_never(s: str) -> bool:
    """Loopback, link-local, multicast, broadcast, unspecified. Compiled in; configuration cannot remove it."""
    a = parse_addr(s)
    return a is not None and any(in_cidr(a, n) for n in _NEVER)


def cidr_overlaps_protected(target: str, extra: list) -> bool:
    """True if a target (address or CIDR) is, or contains, a built-in or configured protected entry."""
    t = parse_cidr(target)
    if t is None:
        return False
    nets = list(_NEVER) + [c for c in (parse_cidr(x) for x in extra) if c]
    for n in nets:
        if n[0] != t[0]:
            continue
        # overlap iff the shorter prefix contains the longer
        bits = min(n[2], t[2])
        width = 32 if t[0] == 4 else 128
        # re-expand the network ints to full addresses
        na, ta = n[1] << (width - n[2]), t[1] << (width - t[2])
        if (na >> (width - bits)) == (ta >> (width - bits)):
            return True
    return False


# ---------------------------------------------------------------------------------------------- tiny JSON-schema checker
def validate_schema(inst, schema, path: str = "$") -> list[str]:
    """Subset of JSON Schema (type, enum, minimum, maximum, required, properties, additionalProperties, items). Returns errors."""
    errs: list[str] = []
    ty = schema.get("type")
    checks = {"object": dict, "array": list, "string": str, "boolean": bool}
    if ty == "integer":
        ok = isinstance(inst, int) and not isinstance(inst, bool)
    elif ty == "number":
        ok = isinstance(inst, (int, float)) and not isinstance(inst, bool)
    elif ty in checks:
        ok = isinstance(inst, checks[ty])
    else:
        ok = True
    if not ok:
        return [f"{path}: expected {ty}"]
    if "enum" in schema and inst not in schema["enum"]:
        errs.append(f"{path}: not in {schema['enum']}")
    if isinstance(inst, (int, float)) and not isinstance(inst, bool):
        if "minimum" in schema and inst < schema["minimum"]:
            errs.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and inst > schema["maximum"]:
            errs.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(inst, dict):
        for k in schema.get("required", []):
            if k not in inst:
                errs.append(f"{path}: missing {k}")
        props = schema.get("properties", {})
        for k, v in inst.items():
            if k in props:
                errs += validate_schema(v, props[k], f"{path}.{k}")
            elif schema.get("additionalProperties") is False:
                errs.append(f"{path}: unexpected key {k}")
    if isinstance(inst, list) and "items" in schema:
        for i, v in enumerate(inst):
            errs += validate_schema(v, schema["items"], f"{path}[{i}]")
    return errs
