"""Live-capture feature spec: which of the 42 UNSW-NB15 features a local exporter can supply.

Source of truth: docs/handoff/03_live_capture_DECISION.md section 1.2 (copied, not re-derived).
Tiers: F faithful, A approximate, N not computable without payload, X excluded by validity.
The hub wires FEATURE_SETS into src/ids/data.py later (that file is deliberately not touched here).
"""
from __future__ import annotations

# The 42 feature columns in dataset order.
ALL_FEATURES: list[str] = [
    "dur", "proto", "service", "state", "spkts", "dpkts", "sbytes", "dbytes", "rate", "sttl", "dttl",
    "sload", "dload", "sloss", "dloss", "sinpkt", "dinpkt", "sjit", "djit", "swin", "stcpb", "dtcpb",
    "dwin", "tcprtt", "synack", "ackdat", "smean", "dmean", "trans_depth", "response_body_len",
    "ct_srv_src", "ct_state_ttl", "ct_dst_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm",
    "ct_dst_src_ltm", "is_ftp_login", "ct_ftp_cmd", "ct_flw_http_mthd", "ct_src_ltm", "ct_srv_dst",
    "is_sm_ips_ports",
]

# Tier of every Live-model feature (F faithful, A approximate).
TIER: dict[str, str] = {
    "dur": "F", "proto": "F", "state": "A", "spkts": "F", "dpkts": "F", "sbytes": "F", "dbytes": "F",
    "rate": "F", "sload": "A", "dload": "A", "sloss": "A", "dloss": "A", "sinpkt": "F", "dinpkt": "F",
    "sjit": "A", "djit": "A", "tcprtt": "F", "synack": "F", "ackdat": "F", "smean": "F", "dmean": "F",
    "ct_dst_ltm": "A", "ct_src_dport_ltm": "A", "ct_dst_sport_ltm": "A", "ct_dst_src_ltm": "A",
    "ct_src_ltm": "A", "is_sm_ips_ports": "F",
}

# The six rows marked "L only" in section 1.2: in the 27-feature model but not in the 21-feature core.
L_ONLY: list[str] = ["sload", "dload", "sloss", "dloss", "sjit", "djit"]

LIVE_FEATURES: list[str] = [f for f in ALL_FEATURES if f in TIER]
LIVE_CORE_FEATURES: list[str] = [f for f in LIVE_FEATURES if f not in L_ONLY]

# name -> (tier, reason)
EXCLUDED: dict[str, tuple[str, str]] = {
    "service": ("X/N", "Zeek assigns it from payload analysis; a port guess would map HTTPS to ssl, which is attack-only in UNSW (56 rows)"),
    "sttl": ("X", "testbed artefact: attacks sit at 254, normal at 31/62; a Linux laptop emits 64"),
    "dttl": ("X", "testbed artefact, same as sttl"),
    "swin": ("X", "takes only values 0 and 255 in UNSW: a copy of 'is TCP', already carried by proto"),
    "stcpb": ("X", "TCP initial sequence number: random identifier, OS specific, no behaviour"),
    "dtcpb": ("X", "TCP initial sequence number: random identifier, OS specific, no behaviour"),
    "dwin": ("X", "as swin"),
    "trans_depth": ("N", "HTTP pipeline depth: needs HTTP parsing"),
    "response_body_len": ("N", "needs HTTP parsing"),
    "ct_srv_src": ("A->X", "needs service; follows its exclusion"),
    "ct_state_ttl": ("X", "needs TTL bins"),
    "is_ftp_login": ("N", "FTP payload"),
    "ct_ftp_cmd": ("N", "FTP payload"),
    "ct_flw_http_mthd": ("N", "HTTP payload"),
    "ct_srv_dst": ("A->X", "needs service; follows its exclusion"),
}

CATEGORICAL_LIVE: list[str] = ["proto", "state"]

FEATURE_SETS: dict[str, list[str]] = {
    "all": ALL_FEATURES,
    "live": LIVE_FEATURES,
    "live_core": LIVE_CORE_FEATURES,
}
