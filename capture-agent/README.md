# capture-agent

`flowagent.py`: Flowwatch's metadata-only flow exporter (single file, Python standard library only).

State of this build (S2): the **exporter core** only: IPv4 header parser (Ethernet, VLAN, Linux cooked, raw), classic pcap
reader/writer, flow table with Argus-like status records, the 27 live features, `state` map, `ct_*` window, timeouts,
partial-flow handling. It opens **no sockets and starts no threads**; the live runtime (AF_PACKET reader, sender, control
API, privilege wrapper) is build step S5 and is not here yet.

Offline use (no privileges): `python3 capture-agent/flowagent.py --pcap FILE --dry-run` prints one JSON record per flow.

How to audit: it reads only the first 96 bytes per packet, only IP and TCP/UDP/ICMP headers; payload length is derived from
header length fields and no payload byte is ever indexed. Tests: `tests/test_live_agent.py` (synthetic packets only).
