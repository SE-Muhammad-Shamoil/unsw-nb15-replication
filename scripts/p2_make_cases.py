"""Generate the shared parity files for the prevention engine and recommender (P2-2, P2-6).

Writes (and copies to frontend/public/model/): prevention_cases.json, prevention_parity.json, recommender_cases.json.
The Python engine is the reference; the TypeScript engine must reproduce every expected record and digest exactly.
Deterministic: running this twice gives byte-identical files.
"""
import hashlib, json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service"))
from prevention import Engine, load_config  # noqa: E402
from prevention.config import canonical_json, config_hash  # noqa: E402
from prevention.recommender import recommend  # noqa: E402
from prevention.replay import run_ops  # noqa: E402
from prevention.validate import cidr_overlaps_protected, in_cidr, is_builtin_never, is_validated, parse_addr, parse_cidr, prefix_of  # noqa: E402

MODEL = ROOT / "ml-service/model"
PUB = ROOT / "frontend/public/model"
A, D = "198.51.100.5", "203.0.113.1"
NO_SLOW = {"l3b": {"strong_min": 10**6}}
V1 = {"l3_gate": "v1", "l3b": {"strong_min": 8}}


def ev(t, src=A, p=0.9, v=True, dst=D, typ=None):
    return {"op": "step", "event": {"t": t, "src": src, "dst": dst, "p": p, "validated": v, "type": typ}}


def burst(t0, src=A, n=4, gap=1000, **kw):
    return [ev(t0 + gap * i, src=src, **kw) for i in range(n)]


def handcrafted():
    c = []
    def add(name, ops, **ov):
        c.append({"name": name, "overrides": ov, "ops": ops})
    add("grades_and_l1", [ev(0, p=0.1), ev(1, p=0.5), ev(2, p=0.5), ev(3, p=0.7), ev(4, p=0.3), ev(5, p=0.2999)])
    add("burst_ladder", burst(0, n=6))
    add("burst_ladder_types", burst(0, n=6, typ="DoS"))
    add("dilution", [ev(1000 * i, p=0.05) for i in range(20)] + burst(30000, n=4, gap=100))
    add("gate_unvalidated", burst(0, n=7, v=False))
    add("gate_off", burst(0, n=5, v=False), l3_gate="off")
    add("gate_v1_arm", burst(0, n=7, v=False) + [ev(20_000 + 1000 * i) for i in range(2)], **V1)
    add("verify_source", burst(0, n=7, v=False), suggestions={"max_open_per_source": 5})
    victim = ([ev(600_000 * k + 1, src="192.0.2.50") for k in range(4)] + [ev(150_000 * j + 7, src="192.0.2.50", p=0.05) for j in range(22)]
              + [ev(1000 * i + 3, src="192.0.2.50", v=False, p=0.99) for i in range(1, 400)])
    add("spoof_victim_flood", sorted(victim, key=lambda o: o["event"]["t"]))
    add("spoof_victim_flood_v1_arm", sorted(victim, key=lambda o: o["event"]["t"]), **V1)
    add("crit_validated_only", [ev(1000 * i, v=False) for i in range(6)] + [ev(10_000 + 1000 * i, dst="203.0.113.9") for i in range(3)],
        criticality={D: 3}, l3a={"strong_min": 5}, **NO_SLOW)
    add("validated_dilution", [ev(0), ev(1000), ev(2000, p=0.1), ev(3000, p=0.1)] + [ev(4000 + 100 * i, v=False) for i in range(20)])
    add("fanout_l2b", [ev(10000 * i, p=0.5, dst=f"203.0.113.{i + 1}") for i in range(7)])
    add("slow_l3b", [ev(40000 * i, p=0.9, dst=f"203.0.113.{i % 9 + 1}") for i in range(10)])
    add("cap_level2", burst(0, n=6), max_auto_level=2)
    add("cap_level1", burst(0, n=6), max_auto_level=1)
    add("cap_level0", burst(0, n=6), max_auto_level=0)
    add("allow_list", [ev(1000 * i, src="192.0.2.7") for i in range(7)], protected={"allow_list": [{"entry": "192.0.2.0/24", "owner": "ops"}]})
    add("builtin_never", [ev(1000 * i, src=s) for s in ("127.0.0.1", "169.254.9.9", "224.0.0.9", "0.0.0.0", "255.255.255.255", "::1", "fe80::1", "ff02::1") for i in range(0, 1)] + [ev(10_000 + 1000 * i, src=s) for s in ("127.0.0.1",) for i in range(6)])
    add("gateway_dns", [ev(1000 * i, src="198.51.100.1") for i in range(6)] + [ev(20_000 + 1000 * i, src="198.51.100.2") for i in range(6)],
        protected={"gateway": ["198.51.100.1"], "dns": ["198.51.100.0/31"]})
    add("crit_modulated", burst(0, n=4), criticality={D: 3}, l3a={"strong_min": 5})
    add("crit_not_applied", burst(0, n=4), l3a={"strong_min": 5})
    ops = burst(0)
    # ttl doubling needs expiry-time knowledge: use fixed times (default TTL 300 s, then 600 s, 1200 s, 1800 s)
    ops += [ev(301_000, p=0.05)] + burst(400_000)
    ops += [ev(1_001_000, p=0.05)] + burst(1_100_000)
    ops += [ev(2_301_000, p=0.05)] + burst(2_400_000)
    ops += [ev(4_201_000, p=0.05)] + burst(4_300_000)
    add("ttl_doubling", ops, **NO_SLOW)
    add("no_repeat_memory", ops, memory={"offence_ms": 0}, **NO_SLOW)
    add("probation", burst(0, n=5) + [ev(305_000 + 1000 * i, p=(0.9 if i < 3 else 0.05)) for i in range(4)], l3a={"strong_min": 5}, **NO_SLOW)
    add("breaker_rate", [e for k in range(6) for e in burst(k * 10, src=f"198.51.{100 + k}.7")])
    add("breaker_prefix", [e for k in range(3) for e in burst(k * 10, src=f"198.51.100.{k + 1}")])
    add("breaker_active", burst(0, src="198.51.100.1") + burst(10, src="198.51.101.1"), budget={"max_active_blocks": 1})
    big = 10**9
    add("no_breaker_a4", [e for k in range(8) for e in burst(k * 10, src=f"198.51.{k}.1")], budget={"max_active_blocks": big, "max_new_blocks_10min": big, "max_blocks_per_prefix24_10min": big})
    add("ipv6_prefix", [e for k in range(3) for e in burst(k * 10, src=f"2001:db8:1:{k}::9")])
    add("invalid_addresses", burst(0, src="not-an-address") + burst(100, src="not-an-address"))
    add("approve_undo_hold", burst(0, n=5) + [
        {"op": "approve", "id": "s1", "analyst": "ana", "ttl_ms": None, "t": 6000},
        {"op": "approve", "id": "s2", "analyst": "ana", "ttl_ms": 1000, "t": 6100},
        {"op": "undo", "id": "a3", "analyst": "ana", "t": 7000}, ev(8000), ev(9000), ev(10_000),
        {"op": "undo", "id": "nope", "analyst": "ana", "t": 11_000}, {"op": "dismiss", "id": "s3", "t": 12_000}, {"op": "dismiss", "id": "s3", "t": 12_100},
        {"op": "advance", "t": 5_000_000}], max_auto_level=2)
    add("approve_block_source_big_ttl", burst(0, n=6, v=False) + [{"op": "approve", "id": "s4", "analyst": "ana", "ttl_ms": 10**12, "t": 7000}, ev(8000), {"op": "advance", "t": 200_000_000}])
    add("approve_protected", burst(0, n=6, src="198.51.100.9") + [{"op": "approve", "id": "s4", "analyst": "ana", "ttl_ms": None, "t": 7000}],
        max_auto_level=2, protected={"allow_list": [{"entry": "198.51.100.9"}]})
    add("suggestion_caps", [e for k in range(6) for e in burst(k * 10, src=f"198.51.{k}.5", n=3)], suggestions={"max_open_per_source": 1, "max_new_per_hour": 3})
    add("l2_total_cap", [ev(10_000 * i) for i in range(30)], max_auto_level=2, ttl={"l2_ms": 20_000, "l2_total_cap_ms": 60_000})
    add("clock_error", [ev(1000), ev(2000), ev(1500), ev(2000)])
    add("clock_error_analyst", [ev(1000), {"op": "undo", "id": "a1", "analyst": "x", "t": 10}, {"op": "advance", "t": 5}])
    add("rec_dos_upstream", burst(0, n=6, typ="DoS"), max_auto_level=2)
    add("rec_isolate_backdoor", burst(0, n=6, typ="Backdoor"), criticality={D: 3}, max_auto_level=2)
    add("rec_subnet_rotating", [e for k in range(4) for e in burst(k * 5000, src=f"198.51.100.{k + 20}", typ="Exploits")], budget={"max_new_blocks_10min": 1})
    add("rec_dismiss_weak", [ev(1000 * i, p=0.5) for i in range(5)])
    add("weak_only_fanout_ratio", [ev(1000 * i, p=(0.5 if i % 2 else 0.1), dst=f"203.0.113.{i % 7}") for i in range(14)])
    add("band_variants", burst(0, n=6, p=0.4), band={"t_lo": 0.35, "t_hi": 0.45}, max_auto_level=3)
    add("windows_30s", burst(0, n=8, gap=7000), windows={"short_ms": 30000})
    add("windows_120s", burst(0, n=8, gap=15000), windows={"short_ms": 120000})
    add("long_window_slide", [ev(1_000_000 * i, p=0.9) for i in range(6)])
    add("incident_merge_gap", burst(0, n=3) + [ev(700_000, p=0.9), ev(701_000, p=0.9)] + [ev(2_000_000, p=0.9), ev(2_001_000, p=0.9)])
    return c


def random_cases(n=64):
    out = []
    for seed in range(n):
        r = random.Random(7000 + seed)
        ov = {"max_auto_level": r.choice([1, 2, 3, 3, 3]), "windows": {"short_ms": r.choice([30000, 60000, 120000])},
              "l3a": {"strong_min": r.choice([2, 3, 4, 5]), "ratio_pct": r.choice([40, 60, 70])},
              "l3_gate": r.choice(["validated", "validated", "validated", "off", "v1"]),
              "l2a": {"score_min": r.choice([3, 4, 6])}}
        if r.random() < 0.4:
            ov["protected"] = {"allow_list": [{"entry": "192.0.2.0/24"}], "gateway": ["198.51.100.1"]}
        if r.random() < 0.3:
            ov["criticality"] = {"203.0.113.2": 3, "203.0.113.3": 2}
        if r.random() < 0.3:
            ov["budget"] = {"max_new_blocks_10min": r.choice([1, 2, 4]), "max_active_blocks": r.choice([2, 10])}
        if r.random() < 0.2:
            ov["band"] = {"t_lo": 0.2, "t_hi": 0.6}
        pool = [f"198.51.100.{i}" for i in range(1, 5)] + ["198.51.101.4", "198.51.102.4", "192.0.2.5", "127.0.0.1", "2001:db8:5:1::7", "2001:db8:5:2::7", "bad-addr"]
        types = [None, None, "DoS", "Exploits", "Backdoor", "Fuzzers", "Generic", "Reconnaissance"]
        t, ops = 0, []
        cfg = load_config(None, ov)
        eng = Engine(cfg)
        for _ in range(26):
            t += r.choice([0, 100, 700, 2000, 9000, 40_000, 400_000])
            ops.append(ev(t, src=r.choice(pool), p=r.choice([0.0, 0.1, 0.35, 0.5, 0.65, 0.75, 0.95]), v=r.random() < 0.6,
                          dst=f"203.0.113.{r.randint(1, 6)}", typ=r.choice(types)))
            run_ops(eng, ops[-1:])
            if r.random() < 0.12 and eng.suggestions:
                s = r.choice(list(eng.suggestions))
                op = r.choice(["approve", "dismiss"])
                ops.append({"op": "approve", "id": s, "analyst": "ana", "ttl_ms": r.choice([None, 60000]), "t": t} if op == "approve" else {"op": "dismiss", "id": s, "t": t})
                run_ops(eng, ops[-1:])
            if r.random() < 0.08 and eng.active:
                a = r.choice(list(eng.active))
                ops.append({"op": "undo", "id": a, "analyst": "ana", "t": t})
                run_ops(eng, ops[-1:])
        out.append({"name": f"random_{seed:02d}", "overrides": ov, "ops": ops})
    return out


def with_expected(cases):
    for c in cases:
        eng = Engine(load_config(None, c["overrides"]))
        c["expected"] = run_ops(eng, c["ops"])
        steps = [r for r in c["expected"] if "features" in r]
        c["digest"] = hashlib.sha256("\n".join(canonical_json(d) for d in steps).encode()).hexdigest()
    return cases


def helpers():
    addrs = ["198.51.100.5", "198.51.100.05", "1.2.3", "256.1.1.1", "2001:db8::1", "2001:db8:1:2:3:4:5:6", "2001:db8::1::2", "::1", "::", "fe80::1", "ff02::1",
             "127.0.0.1", "169.254.0.5", "224.0.0.1", "255.255.255.255", "0.0.0.0", "10.0.0.1", "nonsense", "2001:db8:abcd:1::9", "1:2:3:4:5:6:7:8:9", "::ffff:1.2.3.4", ""]
    return {
        "is_validated": [[p, r, is_validated(p, r)] for p, r in [("tcp", 0.01), ("tcp", 0), ("udp", 0.5), ("tcp", 1e-9), ("icmp", 0)]],
        "prefix_of": [[a, prefix_of(a)] for a in addrs],
        "builtin_never": [[a, is_builtin_never(a)] for a in addrs],
        "parse_ok": [[a, parse_addr(a) is not None] for a in addrs],
        "overlap": [[t, cidr_overlaps_protected(t, ["198.51.100.1", "203.0.113.0/28"])] for t in
                    ["198.51.100.0/24", "198.51.101.0/24", "203.0.113.16/28", "203.0.113.0/24", "127.0.0.0/8", "10.0.0.0/8", "fe80::/10", "2001:db8::/32", "bad"]],
    }


def parity_streams():
    outs = []
    for k in range(3):
        r = random.Random(500 + k)
        hosts = [f"192.0.2.{i}" for i in range(1, 41)]
        servers = [f"203.0.113.{i}" for i in range(1, 61)]
        events, t = [], 0
        attackers = [f"198.51.100.{i}" for i in range(10, 40)]
        spoof_victims = hosts[:5]
        while len(events) < 5000:
            t += r.randint(1, 800)
            u = r.random()
            if u < 0.68:
                src = r.choice(hosts); p = r.choice([0.01, 0.02, 0.05, 0.1, 0.2, 0.31, 0.45, 0.9]) if r.random() < 0.1 else r.random() * 0.25
                v = r.random() < 0.7; typ = None
                events.append([t, src, r.choice(servers), round(p, 4), v, typ])
            elif u < 0.9:
                src = attackers[(t // 40_000) % len(attackers)]
                typ = r.choice(["DoS", "Exploits", "Fuzzers", "Backdoor", "Generic", None])
                events.append([t, src, servers[(t // 60_000) % 60], round(0.55 + r.random() * 0.45, 4), r.random() < 0.4, typ])
            else:
                src = r.choice(spoof_victims) if k != 2 else f"2001:db8:9:{r.randint(1, 3)}::{r.randint(1, 9)}"
                events.append([t, src, servers[0], round(0.7 + r.random() * 0.3, 4), False, None])
        outs.append(events)
    overrides = [{}, {"max_auto_level": 2, "criticality": {"203.0.113.1": 3, "203.0.113.2": 2}},
                 {"budget": {"max_new_blocks_10min": 6, "max_blocks_per_prefix24_10min": 3}, "protected": {"allow_list": [{"entry": "192.0.2.0/27"}], "gateway": ["198.51.100.10"]}}]
    res = []
    for k, (events, ov) in enumerate(zip(outs, overrides)):
        eng = Engine(load_config(None, ov))
        for e in events:
            eng.step({"t": e[0], "src": e[1], "dst": e[2], "p": e[3], "validated": e[4], "type": e[5]})
        res.append({"name": f"parity_stream_{k}", "overrides": ov, "events": events, "n": len(events),
                    "digest": hashlib.sha256(eng.log_text().encode()).hexdigest(),
                    "blocks_started": sum(1 for d in eng.log for a in d["actions"] if a["kind"] == "temp_block" and a["status"] == "would_apply"),
                    "suggestions": len(eng.suggestions)})
    return res


def rec_cases():
    cfg = load_config()
    r = random.Random(11)
    types = [None, "DoS", "Exploits", "Backdoor", "Shellcode", "Worms", "Fuzzers", "Analysis", "Generic", "Reconnaissance"]
    cases = []
    for i in range(48):
        strong_l = r.choice([0, 0, 1, 2, 3, 5, 8, 12]); weak_l = r.choice([0, 1, 3, 6])
        strong = min(strong_l, r.choice([0, 1, 2, 3, 4])); weak = min(weak_l, r.choice([0, 1, 2]))
        f = {"N": strong + weak + r.choice([0, 3, 9]), "strong": strong, "weak": weak, "valid_strong": min(strong, r.choice([0, 1, 2, 4])), "S": 0,
             "N_L": strong_l + weak_l + r.choice([0, 5]), "strong_L": strong_l, "weak_L": weak_l, "valid_strong_L": min(strong_l, r.choice([0, 1, 3, 6])), "dst_L": r.choice([1, 2, 6])}
        f["S"] = 2 * strong + weak
        f["N_v"] = min(f["N"], f["valid_strong"] + r.choice([0, 1, 3])); f["N_vL"] = min(f["N_L"], f["valid_strong_L"] + r.choice([0, 2, 5]))
        f["inc_S"] = r.choice([0, 1, 2, 3, 4, 7, 8, 12, 16, 30]); f["inc_strong_pm"] = r.choice([0, 50, 100, 299, 300, 450, 600, 1000])
        f["inc_valid"] = r.choice([0, 1])
        ctx = {"level": r.choice([0, 1, 2, 3]), "type": r.choice(types), "crit": r.choice([1, 2, 3]), "features": f, "has_l3": r.random() < 0.4,
               "auto_active": r.random() < 0.5, "subnet_sources": r.choice([0, 1, 3, 5]), "withheld": r.random() < 0.3,
               "gate_withheld": r.random() < 0.3}
        cases.append({"name": f"rec_{i:02d}", "ctx": ctx, "expected": recommend(cfg, ctx)})
    return cases


def write(name, obj):
    text = json.dumps(obj, separators=(",", ":"), ensure_ascii=True) + "\n"
    for d in (MODEL, PUB):
        (d / name).write_text(text)
    return len(text)


def main():
    cfg = load_config()
    cases = with_expected(handcrafted() + random_cases())
    sizes = {}
    sizes["cases"] = write("prevention_cases.json", {"version": 1, "config_hash": config_hash(cfg), "helpers": helpers(), "cases": cases})
    sizes["parity"] = write("prevention_parity.json", {"version": 1, "config_hash": config_hash(cfg), "streams": parity_streams()})
    sizes["rec"] = write("recommender_cases.json", {"version": 1, "config_hash": config_hash(cfg), "cases": rec_cases()})
    (PUB / "prevention_policy.json").write_text((MODEL / "prevention_policy.json").read_text())
    (PUB / "recommender_rubric.json").write_text((MODEL / "recommender_rubric.json").read_text())
    print(len(cases), "cases", sizes)


if __name__ == "__main__":
    main()
