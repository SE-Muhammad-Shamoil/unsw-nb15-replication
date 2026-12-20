"""Scenario generator, simulator, baselines, metrics and statistics (design section 15, P2-3 done-criteria (a)-(f))."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))

from ids.p2 import stats_p2 as S  # noqa: E402
from ids.p2.baselines import B0, B1, B2, B3, B4  # noqa: E402
from ids.p2.metrics import compute_metrics  # noqa: E402
from ids.p2.pool import Pool  # noqa: E402
from ids.p2.scenarios import CELL_IDS, Stream, make_stream  # noqa: E402
from ids.p2.sim import run_stream  # noqa: E402
from prevention.executors import SimExecutor  # noqa: E402


def toy_pool(n=3000, seed=1):
    r = np.random.default_rng(seed)
    cats = np.array(["Normal"] * (n // 2) + list(r.choice(["DoS", "Exploits", "Fuzzers", "Reconnaissance", "Analysis", "Generic"], n - n // 2)), dtype=object)
    y = (cats != "Normal").astype(np.int8)
    p = np.where(y == 1, r.beta(8, 1.5, n), r.beta(1, 9, n))
    v = np.where(y == 1, r.random(n) < 0.35, r.random(n) < 0.7)
    pe = np.where(y == 1, r.beta(2, 3, n), np.nan)
    return Pool(p, y, cats, v, None, pe)


POOL = toy_pool()


def test_a_seed_reproduces_byte_identical_stream():
    for cell in CELL_IDS:
        if cell == "LEG":
            continue
        a, b = make_stream(cell, POOL, 2, 5), make_stream(cell, POOL, 2, 5)
        assert a.digest() == b.digest()
        assert a.digest() != make_stream(cell, POOL, 2, 6).digest() or cell in ("E3",)   # E3 differs by rows only through the rng too
    assert make_stream("LEG", None, 0, 3).digest() == make_stream("LEG", None, 0, 3).digest()


def test_b_common_random_numbers_every_policy_sees_identical_streams():
    s = make_stream("MIX", POOL, 1, 1)
    d0 = s.digest()
    seen = []
    for pol in (B0(), B1(), B1("corroborate"), B2(0.7), B3(0.7), B4()):
        res = run_stream(s, pol)
        seen.append([(f[1], f[2], f[7]) for f in res.flows])
    assert s.digest() == d0                                  # no policy mutates the stream
    assert all(x == seen[0] for x in seen)                   # same flows, same order


def test_e_ground_truth_is_consistent():
    for cell in CELL_IDS:
        if cell in ("LEG", "E3"):
            continue
        s = make_stream(cell, POOL, 0, 1)
        assert s.t == sorted(s.t) and len(set(map(len, (s.t, s.src, s.dst, s.p, s.validated, s.typ, s.y, s.ep)))) == 1
        for e in s.episodes:
            idx = [i for i, x in enumerate(s.ep) if x == e["id"]]
            assert e["n"] == len(idx) and all(s.src[i] == e["src"] and s.y[i] == 1 for i in idx)
            assert all(e["start"] <= s.t[i] <= e["end"] for i in idx)
        hosts = {h["addr"] for h in s.hosts}
        assert all(v in hosts for v in s.victims)
        assert all(s.src[i] not in hosts for i, y in enumerate(s.y) if y == 1 and s.ep[i] >= 0 and s.episodes[s.ep[i]]["kind"] != "spoof")
        assert len(s.hosts) == 40 and sum(h["protected"] for h in s.hosts) == 2
        if cell.startswith("SP"):
            assert all(not s.validated[i] for i, e in enumerate(s.ep) if e >= 0) == (not cell.startswith("SPV"))
    nz = make_stream("NZ", POOL, 0, 0)
    assert sum(h["noisy"] for h in nz.hosts) == 10 and not nz.episodes


def test_g_documentation_addresses_only():
    s = make_stream("MIX", POOL, 0, 0)
    assert all(a.startswith(("192.0.2.", "198.51.100.", "203.0.113.")) for a in set(s.src) | set(s.dst))


def hand_stream(events, episodes, hosts, duration=100_000, victims=()):
    s = Stream("HAND", 0, 0, duration)
    for t, src, p, y, ep in events:
        s.t.append(t); s.src.append(src); s.dst.append("203.0.113.9"); s.p.append(p); s.validated.append(True); s.typ.append(None); s.y.append(y); s.ep.append(ep)
    s.episodes = episodes
    s.hosts = [{"addr": h, "noisy": False, "protected": False} for h in hosts]
    s.victims = list(victims)
    return s


def test_d_hand_computed_tiny_stream():
    A, H1, H2 = "198.51.100.5", "192.0.2.1", "192.0.2.2"
    ev = [(0, A, 0.9, 1, 0), (1000, A, 0.9, 1, 0), (2000, A, 0.9, 1, 0), (3000, A, 0.9, 1, 0), (4000, A, 0.9, 1, 0), (5000, A, 0.9, 1, 0),
          (500, H1, 0.1, 0, -1), (6000, H1, 0.1, 0, -1), (2500, H2, 0.1, 0, -1)]
    ev.sort()
    eps = [{"id": 0, "src": A, "kind": "burst", "type": "DoS", "start": 0, "end": 5000, "n": 6, "containable": True}]
    s = hand_stream(ev, eps, [H1, H2])
    res = run_stream(s, B2(0.5))                      # blocks A at its first flow (p >= 0.5), 15 min
    m = compute_metrics(s, res, 0.3, "B2")
    assert m["containment_rate"] == 1.0 and m["episodes"][0]["ttc_ms"] == 0
    assert m["episodes"][0]["afc"] == 1 and m["leaked_flows"] == 1 and m["leakage"] == pytest.approx(1 / 6)
    assert m["bhb"] == 0 and m["flagged"] == 6 and m["incidents"] == 1 and m["workload_ratio"] == pytest.approx(1 / 6)
    res0 = run_stream(s, B0())
    m0 = compute_metrics(s, res0, 0.3, "B0")
    assert m0["leakage"] == 1.0 and m0["containment_rate"] == 0.0 and m0["episodes"][0]["afc"] == 6
    assert m0["episodes"][0]["ttc_ms"] == 5000 and m0["incidents"] == 6                 # censored at the episode end, workload = flagged flows
    # benign host wrongly blocked: H1 sends a flagged flow
    ev2 = ev + [(7000, H1, 0.9, 0, -1)]; ev2.sort()
    s2 = hand_stream(ev2, eps, [H1, H2])
    m2 = compute_metrics(s2, run_stream(s2, B2(0.5)), 0.3, "B2")
    assert m2["bhb"] == 1 and m2["bhbr"] == 0.5 and m2["benign_host_minutes_blocked"] == pytest.approx((100_000 - 7000) / 60000)
    assert m2["cost_l10"] == pytest.approx(m2["leaked_flows"] + 10 * m2["benign_host_minutes_blocked"] + m2["incidents"])


def test_f_token_bucket_and_censoring():
    sim = SimExecutor(5000)
    sim.acts = {"a1": {"id": "a1", "level": 2, "target": "x", "kind": "rate_limit", "expires_at": 10**9}}
    got = [sim.disposition("x", "d", t) for t in (0, 1000, 4999, 5000, 5001, 10_000, 14_999, 15_000)]
    assert got == ["limit_pass", "limit_drop", "limit_drop", "limit_pass", "limit_drop", "limit_pass", "limit_drop", "limit_pass"]
    assert S.km_restricted_mean([2, 4, 6], [True, True, True], 10) == pytest.approx(2 + 2 * (2 / 3) + 2 * (1 / 3) + 4 * 0)
    # censored times: survival stays up
    assert S.km_restricted_mean([5, 5], [False, False], 5) == pytest.approx(5.0)
    assert S.km_restricted_mean([5, 5], [False, False], 8) == pytest.approx(8.0)
    assert S.km_restricted_mean([1, 3], [True, False], 4) == pytest.approx(1 + 0.5 * 2 + 0.5 * 1)


def test_closed_loop_e3_adversary_waits_out_block():
    """D6: fixed 7,200 s horizon, no cycle cap (the v1 cap of 6 cycles is gone)."""
    s = make_stream("E3", POOL, 0, 0)
    assert s.duration_ms == 7_200_000
    res = run_stream(s, B2(0.5))
    assert len(res.episodes) > 6 and all(e["n"] > 0 for e in res.episodes)
    ends = [e["end"] for e in res.episodes]
    starts = [e["start"] for e in res.episodes]
    assert all(starts[i + 1] >= ends[i] + 10_000 for i in range(len(starts) - 1))      # waited at least expiry + 10 s after the last flow
    assert max(f[1] for f in res.flows) < 7_200_000
    # open-loop policy B0 never blocks: full bursts of 30, then 60 s of rest, until the horizon
    r0 = run_stream(s, B0())
    assert len(r0.episodes) > 90 and all(e["n"] == 30 for e in r0.episodes[:-1])


def test_b4_protected_hosts_never_blocked_and_invariants():
    for cell in ("BG", "NZ", "SP_V5_R10", "MIX"):
        s = make_stream(cell, POOL, 0, 2)
        m = compute_metrics(s, run_stream(s, B4()), 0.3, "B4")
        assert m["protected_violations"] == 0
        assert m["max_concurrent_blocks"] <= 10


def test_stats_helpers():
    assert S.wilson(0, 20)[2] == pytest.approx(0.1611, abs=1e-3)
    assert S.clopper_lower(20, 20) == pytest.approx(0.05 ** (1 / 20), rel=1e-6)
    assert list(S.holm([0.01, 0.04, 0.03])) == pytest.approx([0.03, 0.06, 0.06])
    assert S.verdict(-0.05, -0.03, 0.025) == "improvement" and S.verdict(-0.03, -0.01, 0.025) == "small"
    assert S.verdict(-0.02, 0.01, 0.025) == "not distinguishable" and S.verdict(0.03, 0.06, 0.025) == "worse"
    rows = [dict(policy=p, cell="X", model_seed=m, scenario_seed=k, bhbr=base + m * 0.001 + (0.1 + 0.01 * (m % 3) if p == "A" else 0.0))
            for p in ("A", "B") for m in range(10) for k in range(4) for base in [0.2]]
    pdiff = S.paired_diff(pd.DataFrame(rows), "bhbr", "A", "B", "X", n_boot=200)
    assert pdiff["diff"] == pytest.approx(0.1 + 0.01 * 0.9) and pdiff["n_model_seeds"] == 10 and pdiff["lo"] <= pdiff["diff"] <= pdiff["hi"]
    assert S.stream_count_rule([0.0, 0.01, -0.01, 0.02], 0.025)["target"] == 0.0125


def test_c_legacy_scenario_reproduces_phase1_summary():
    from ids.p2.legacy import legacy_summary
    a = legacy_summary(20).set_index("variant")
    b = pd.read_csv(ROOT / "results/monitor/summary.csv").set_index("variant")
    for v in a.index:
        for c in a.columns:
            assert a.loc[v, c] == pytest.approx(b.loc[v, c], abs=1e-9), (v, c)
    assert a.loc["shipped policy", "normal_sources_blocked"] == pytest.approx(5.25)
    assert a.loc["block after 2nd alert (exploratory)", "normal_sources_blocked"] == pytest.approx(0.2)
