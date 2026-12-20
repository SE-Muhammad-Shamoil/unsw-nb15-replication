"""Unit and property tests for the prevention engine (design sections 3 and 9)."""
import copy
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service"))

from prevention import ClockError, Engine, load_config  # noqa: E402
from prevention.config import canonical_json  # noqa: E402
from prevention.executors import EnforceRefused, LabNftExecutor, NullExecutor, SimExecutor  # noqa: E402
from prevention.validate import is_validated, parse_addr, prefix_of, validate_schema  # noqa: E402

A = "198.51.100.5"
D = "203.0.113.1"


def ev(t, src=A, p=0.9, v=True, dst=D, typ=None):
    return {"t": t, "src": src, "dst": dst, "p": p, "validated": v, "type": typ}


def run(engine, events):
    return [engine.step(e) for e in events]


def cfg(**o):
    return load_config(None, o)


# ------------------------------------------------------------------ helpers
def test_addresses_and_prefixes():
    assert parse_addr("198.51.100.5") == (4, (198 << 24) | (51 << 16) | (100 << 8) | 5)
    assert parse_addr("198.51.100.05") is None and parse_addr("1.2.3") is None and parse_addr("256.1.1.1") is None
    assert parse_addr("2001:db8::1") is not None and parse_addr("2001:db8::1::2") is None and parse_addr("nonsense") is None
    assert prefix_of("198.51.100.5") == "198.51.100.0/24"
    assert prefix_of("2001:db8:1:2::9") == "2001:db8:1::/48"
    assert prefix_of("not-an-address") == "not-an-address"


def test_is_validated():
    assert is_validated("tcp", 0.01) and not is_validated("tcp", 0) and not is_validated("udp", 0.5)


def test_schema_validates_and_rejects():
    assert load_config()["version"].startswith("policy-v2")
    with pytest.raises(ValueError):
        load_config(None, {"max_auto_level": 7})
    assert validate_schema({"a": 1}, {"type": "object", "additionalProperties": False, "properties": {}})


def test_clock_error():
    e = Engine(cfg())
    e.step(ev(1000))
    with pytest.raises(ClockError):
        e.step(ev(999))
    e.step(ev(1000))   # equal is fine


# ------------------------------------------------------------------ rules
def test_grades_and_l1():
    e = Engine(cfg())
    d = e.step(ev(0, p=0.1))
    assert d["grade"] == "none" and d["level_after"] == 0 and d["reasons"] == []
    d = e.step(ev(1, p=0.5))                 # weak: S=1
    assert d["grade"] == "weak" and d["level_after"] == 0
    d = e.step(ev(2, p=0.5))                 # two weak: S=2 -> L1
    assert d["level_after"] == 1 and d["reasons"] == ["L1_SCORE"]
    e2 = Engine(cfg())
    assert e2.step(ev(0, p=0.7))["level_after"] == 1      # one strong at the edge


def test_l2_ratio_and_burst_ladder():
    e = Engine(cfg())
    ds = run(e, [ev(1000 * i) for i in range(4)])
    assert [d["level_after"] for d in ds] == [1, 1, 2, 3]
    assert ds[2]["reasons"] == ["L2_RATIO"] and ds[3]["reasons"][0] == "L3_BURST"
    assert any(a["kind"] == "temp_block" and a["ttl_ms"] == 300000 for a in ds[3]["actions"])


def test_l2_ratio_blocked_by_benign_dilution():
    e = Engine(cfg())
    run(e, [ev(1000 * i, p=0.05) for i in range(20)])
    ds = run(e, [ev(30000 + 100 * i, p=0.9) for i in range(4)])
    assert ds[-1]["level_after"] <= 1       # 4 strong among 24 flows: ratio 17% < 30%


def test_gate_unvalidated_caps_at_rate_limit_and_suggests_block():
    e = Engine(cfg())
    ds = run(e, [ev(1000 * i, v=False) for i in range(6)])
    assert max(d["level_after"] for d in ds) == 2
    assert any("GATE_UNVALIDATED" in d["reasons"] for d in ds)
    assert any(s["step"] == "block_source" for d in ds for s in d["suggestions"])


def test_validation_gate_off_blocks_unvalidated():
    e = Engine(cfg(l3a={"valid_min": 0}))
    assert max(d["level_after"] for d in run(e, [ev(1000 * i, v=False) for i in range(4)])) == 3


def test_fanout_l2b_and_slow_l3b():
    e = Engine(cfg())
    ds = run(e, [ev(10000 * i, p=0.5, dst=f"203.0.113.{i + 1}") for i in range(6)])
    assert ds[-1]["level_after"] == 2 and "L2_FANOUT" in ds[-1]["reasons"]
    e = Engine(cfg())
    ds = run(e, [ev(40000 * i, p=0.9, dst=f"203.0.113.{i % 9 + 1}") for i in range(9)])   # strong_L reaches 8, valid, ratio 100%
    assert max(d["level_after"] for d in ds) == 3 and "L3_SLOW" in [r for d in ds for r in d["reasons"]]


def test_max_auto_level_caps_and_suggests():
    e = Engine(cfg(max_auto_level=2))
    ds = run(e, [ev(1000 * i) for i in range(6)])
    assert max(d["level_after"] for d in ds) == 2 and "MAX_AUTO_LEVEL" in ds[3]["reasons"]
    assert any(s["step"] in ("block_source", "extend_block") for d in ds for s in d["suggestions"]) or e.suggestions


def test_protected_never_above_level_1():
    c = cfg(protected={"allow_list": [{"entry": "192.0.2.0/24", "owner": "ops", "reason": "gateway"}], "gateway": ["198.51.100.1"]})
    e = Engine(c)
    for k, src in enumerate(("192.0.2.7", "198.51.100.1", "127.0.0.1", "169.254.1.1", "224.0.0.5")):
        ds = run(e, [ev(5_000_000 * (k + 1) + 1000 * i, src=src) for i in range(8)])
        assert max(d["level_after"] for d in ds) == 1 and "PROTECTED" in ds[-1]["reasons"]


def test_criticality_lowers_threshold():
    base = Engine(cfg(l3a={"strong_min": 5}))
    assert max(d["level_after"] for d in run(base, [ev(1000 * i) for i in range(4)])) == 2
    e = Engine(cfg(criticality={D: 3}, l3a={"strong_min": 5}))
    ds = run(e, [ev(1000 * i) for i in range(4)])
    assert ds[-1]["level_after"] == 3 and "CRIT_MODULATED" in ds[-1]["reasons"]


def _block_then_expire(e, start, src=A, n=4):
    ds = run(e, [ev(start + 1000 * i, src=src) for i in range(n)])
    return [a for d in ds for a in d["actions"] if a["kind"] == "temp_block" and a["status"] == "would_apply"][0]


NO_SLOW = {"l3b": {"strong_min": 10**6}}      # the long-window rule would otherwise re-block at once (a finding, see notes)


def test_ttl_expiry_repeat_offender_doubling():
    e = Engine(cfg(**NO_SLOW))
    b1 = _block_then_expire(e, 0)
    assert b1["ttl_ms"] == 300000
    d = e.step(ev(b1["expires_at"] + 1, p=0.05))
    assert any(a["status"] == "expired" and a["id"] == b1["id"] for a in d["actions"]) and d["level_after"] == 0
    b2 = _block_then_expire(e, b1["expires_at"] + 100_000)
    assert b2["ttl_ms"] == 600000
    e.step(ev(b2["expires_at"] + 1, p=0.05))
    b3 = _block_then_expire(e, b2["expires_at"] + 100_000)
    assert b3["ttl_ms"] == 1200000
    e.step(ev(b3["expires_at"] + 1, p=0.05))
    b4 = _block_then_expire(e, b3["expires_at"] + 100_000)
    assert b4["ttl_ms"] == 1800000                      # capped at 30 min


def test_no_repeat_memory_ablation():
    e = Engine(cfg(memory={"offence_ms": 0}, **NO_SLOW))
    b1 = _block_then_expire(e, 0)
    e.step(ev(b1["expires_at"] + 1, p=0.05))
    assert _block_then_expire(e, b1["expires_at"] + 100_000)["ttl_ms"] == 300000


def test_probation_halves_evidence():
    c = cfg(l3a={"strong_min": 5}, **NO_SLOW)
    e = Engine(c)
    b1 = _block_then_expire(e, 0, n=5)
    t = b1["expires_at"] + 5000                          # inside probation (1 h)
    ds = [e.step(ev(t + 1000 * i, p=(0.9 if i < 3 else 0.05))) for i in range(4)]
    assert ds[-1]["level_after"] == 3 and "PROBATION" in ds[-1]["reasons"]
    e2 = Engine(c)                                       # no history: 3 strong of 4 is not enough for strong_min 5
    assert run(e2, [ev(1000 * i, p=(0.9 if i < 3 else 0.05)) for i in range(4)])[-1]["level_after"] == 2


def test_circuit_breaker_rate():
    e = Engine(cfg())
    n_blocks = 0
    for k in range(6):
        ds = run(e, [ev(k * 10 + i, src=f"198.51.{100 + k}.7") for i in range(4)])    # distinct /24s
        n_blocks += any(a["kind"] == "temp_block" for d in ds for a in d["actions"])
        if k >= 4:
            assert "BREAKER_RATE" in ds[-1]["reasons"] and ds[-1]["breaker"] and ds[-1]["level_after"] == 2
    assert n_blocks == 4


def test_circuit_breaker_prefix_and_active_and_a4():
    e = Engine(cfg())
    got = []
    for k in range(3):                                   # same /24: the third is refused (max 2)
        ds = run(e, [ev(k * 10 + i, src=f"198.51.100.{k + 1}") for i in range(4)])
        got.append(any(a["kind"] == "temp_block" for d in ds for a in d["actions"]))
    assert got == [True, True, False]
    e = Engine(cfg(budget={"max_active_blocks": 1}))
    ds = run(e, [ev(i, src="198.51.100.1") for i in range(4)] + [ev(10 + i, src="198.51.101.1") for i in range(4)])
    assert "BREAKER_ACTIVE" in ds[-1]["reasons"]
    big = 10**9
    e = Engine(cfg(budget={"max_active_blocks": big, "max_new_blocks_10min": big, "max_blocks_per_prefix24_10min": big}))
    for k in range(20):
        run(e, [ev(k * 10 + i, src=f"198.51.{k}.1") for i in range(4)])
    assert sum(1 for a in e.active.values() if a["level"] == 3) == 20     # A4: budgets removed


def test_analyst_approve_undo_hold_dismiss():
    e = Engine(cfg(max_auto_level=2))
    ds = run(e, [ev(1000 * i) for i in range(5)])
    sid = next(s["id"] for d in ds for s in d["suggestions"] if s["step"] == "block_source")
    r = e.approve(sid, "ana", None, 6000)
    assert r["ok"] and r["action"]["level"] == 4 and e.active[r["action"]["id"]]["ttl_ms"] == 3_600_000
    assert e.audit[-1]["analyst"] == "ana"
    aid = r["action"]["id"]
    assert e.level_of(A) == 4
    assert e.undo(aid, "ana", 7000)["ok"] and e.level_of(A) == 0
    assert e.step(ev(8000))["level_after"] <= 1        # hold: no automatic action above level 1
    assert e.undo("nope", "ana", 9000)["error"] == "UNKNOWN_ACTION"
    open_ids = [s["id"] for s in e.suggestions.values() if s["status"] == "suggested"]
    assert e.dismiss(open_ids[0], 9500)["ok"] and not e.dismiss(open_ids[0], 9600)["ok"]
    with pytest.raises(ClockError):
        e.undo(aid, "ana", 1)


def test_approve_refuses_protected_and_caps_ttl():
    e = Engine(cfg(max_auto_level=2, protected={"allow_list": [{"entry": "198.51.100.5"}]}))
    run(e, [ev(1000 * i, src="198.51.100.9") for i in range(5)])
    sid = next(s["id"] for s in e.suggestions.values() if s["step"] == "block_source")
    r = e.approve(sid, "ana", 10**12, 6000)
    assert r["ok"] and e.active[r["action"]["id"]]["ttl_ms"] == 86_400_000
    e.suggestions[sid].update(src="198.51.100.5", target="198.51.100.5", status="suggested")
    assert e.approve(sid, "ana", None, 7000)["error"] == "PROTECTED_TARGET"


def test_suggestion_caps():
    e = Engine(cfg(suggestions={"max_open_per_source": 1, "max_new_per_hour": 3}))
    for k in range(6):
        run(e, [ev(k * 10 + i, src=f"198.51.{k}.5") for i in range(3)])
    assert len(e.suggestions) == 3


def test_l2_total_cap():
    e = Engine(cfg(max_auto_level=2))
    for i in range(400):
        e.step(ev(10_000 * i))
    assert all(a["expires_at"] - a["chain"] <= 3_600_000 for a in e.active.values())


# ------------------------------------------------------------------ executors
def _stream(seed, n=300):
    r = random.Random(seed)
    t, out = 0, []
    for _ in range(n):
        t += r.randint(0, 3000)
        src = f"198.51.100.{r.randint(1, 6)}" if r.random() < 0.6 else f"192.0.2.{r.randint(1, 9)}"
        out.append(ev(t, src=src, p=r.choice([0.05, 0.2, 0.5, 0.9, 0.99]), v=r.random() < 0.7, dst=f"203.0.113.{r.randint(1, 8)}"))
    return out


def test_decision_log_identical_across_executors():
    logs = []
    for ex in (None, NullExecutor(), SimExecutor()):
        e = Engine(cfg(), executor=ex)
        run(e, _stream(7, 800))
        logs.append(e.log_text())
    assert logs[0] == logs[1] == logs[2] and len(logs[0]) > 1000


def test_sim_executor_dispositions():
    sim = SimExecutor()
    e = Engine(cfg(), executor=sim)
    run(e, [ev(1000 * i) for i in range(4)])
    assert sim.disposition(A, D, 4500) == "drop"
    assert sim.disposition("198.51.100.99", D, 4500) == "pass"
    assert sim.disposition(A, D, 10**7) == "pass"      # expired
    s2 = SimExecutor()
    e2 = Engine(cfg(max_auto_level=2), executor=s2)
    run(e2, [ev(1000 * i) for i in range(4)])
    assert [s2.disposition(A, D, t) for t in (4000, 5000, 8999, 9000)] == ["limit_pass", "limit_drop", "limit_drop", "limit_pass"]


def test_lab_executor_refusals():
    ok_env = {"FLOWWATCH_ENFORCE_LAB": "1"}
    with pytest.raises(EnforceRefused, match="ENV_FLAG_ABSENT"):
        LabNftExecutor(env={}, lab_target="lab-gateway").check("198.51.100.5")
    with pytest.raises(EnforceRefused, match="LAB_PROFILE_NOT_RUNNING"):
        LabNftExecutor(env=ok_env, lab_target=None).check("198.51.100.5")
    with pytest.raises(EnforceRefused, match="LIVE_CAPTURE"):
        LabNftExecutor(env=ok_env, lab_target="lab-gateway", source_kind="pc").check("198.51.100.5")
    ex = LabNftExecutor(env=ok_env, lab_target="lab-gateway")
    ex.check("198.51.100.5"); ex.check("203.0.113.0/24")
    for bad in ("192.168.1.10", "10.0.0.1", "198.51.100.0/23", "8.8.8.8", "garbage", "198.51.101.1"):
        with pytest.raises(EnforceRefused, match="TARGET_OUTSIDE"):
            ex.check(bad)


# ------------------------------------------------------------------ property tests (seeded; invariants I1-I5, I8)
def _rand_stream(r, n=120):
    t, out = 0, []
    pool = [f"198.51.100.{i}" for i in range(1, 7)] + [f"198.51.{101 + i}.9" for i in range(4)] + ["192.0.2.5", "127.0.0.1", "192.0.2.77"]
    for _ in range(n):
        t += r.choice([0, 1, 50, 800, 3000, 20_000, 400_000])
        out.append(ev(t, src=r.choice(pool), p=r.choice([0.0, 0.2, 0.5, 0.75, 0.99]), v=r.random() < 0.6, dst=f"203.0.113.{r.randint(1, 5)}"))
    return out


def test_invariants_on_random_streams():
    c = cfg(protected={"allow_list": [{"entry": "192.0.2.0/24"}], "gateway": []}, criticality={"203.0.113.2": 3})
    bg = c["budget"]
    for seed in range(1000):
        r = random.Random(seed)
        e = Engine(c)
        events = _rand_stream(r, 120)
        starts: list[tuple[int, str]] = []
        for evn in events:
            d = e.step(evn)
            f = d["features"]
            if evn["src"].startswith("192.0.2.") or evn["src"] == "127.0.0.1":          # I1
                assert d["level_after"] <= 1 and all(a["level"] <= 1 for a in e.srcs[evn["src"]].acts)
            for a in d["actions"]:
                if a["status"] != "would_apply":
                    continue
                assert a["expires_at"] > d["t"] and a["level"] <= 3                      # I2, I5 (no analyst here)
                if a["level"] == 3:
                    assert a["ttl_ms"] <= c["ttl"]["l3_cap_ms"]
                    starts.append((d["t"], evn["src"]))
                    assert (f["valid_strong"] >= c["l3a"]["valid_min"] and "L3_BURST" in d["reasons"]) or \
                           (f["valid_strong_L"] >= c["l3b"]["valid_min"] and "L3_SLOW" in d["reasons"])   # I4
                if a["level"] == 2:
                    assert a["expires_at"] - e.active[a["id"]]["chain"] <= c["ttl"]["l2_total_cap_ms"]
            assert sum(1 for a in e.active.values() if a["level"] == 3) <= bg["max_active_blocks"]   # I3
            recent = [b for b in starts if b[0] > d["t"] - bg["window_ms"]]
            assert len(recent) <= bg["max_new_blocks_10min"]
            for b in recent:
                assert sum(1 for x in recent if prefix_of(x[1]) == prefix_of(b[1])) <= bg["max_blocks_per_prefix24_10min"]
        e2 = Engine(c)                                                                   # I8
        run(e2, events)
        assert e.log_text() == e2.log_text()
        if seed % 50 == 0:
            e3 = Engine(c, executor=SimExecutor())
            run(e3, events)
            assert e3.log_text() == e.log_text()


def test_i5_level4_only_via_approval():
    e = Engine(cfg(max_auto_level=2))
    for evn in _rand_stream(random.Random(3), 300):
        e.step(evn)
    for s in list(e.suggestions.values())[:5]:
        e.approve(s["id"], "ana", None, e.last_t)
    for a in e.active.values():
        if a["level"] >= 4:
            assert any(x["op"] == "approve" and x["action"] == a["id"] for x in e.audit)
