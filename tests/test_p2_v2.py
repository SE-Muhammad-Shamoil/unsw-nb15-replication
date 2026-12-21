"""Simulator v2 (Deviations D3 to D8, I9): hand-computed tiny streams, generator v2 properties, BG-v1 byte identity, arms."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "tests"))

from ids.p2 import engine_adapter as EA  # noqa: E402
from ids.p2 import stats_p2 as S  # noqa: E402
from ids.p2.baselines import B0, B2, B4, PolicyBase  # noqa: E402
from ids.p2.metrics import PAL_MARGIN, compute_metrics, dispersion, episode_metrics, incident_coverage  # noqa: E402
from ids.p2.pool import Pool  # noqa: E402
from ids.p2.scenarios import ALL_CELLS, CELL_IDS, Stream, make_stream, _ClassModel  # noqa: E402
from ids.p2.sim import i9_check, run_stream, without_forged  # noqa: E402
from prevention.executors import SimExecutor  # noqa: E402
from test_p2_sim import POOL, hand_stream, toy_pool  # noqa: E402

# digests of the v1 generator (the code as of the pilot, tag paper2-design-v1) on toy_pool(), (model_seed, scenario_seed)
V1_DIGESTS = {
    "BG/0/0": "100c2c083bdb2d74370781be43494749f61d6a5f804cbde636ec5f6c8a8edb94",
    "BG/2/5": "6c5b6ee76cea364041c32bc6c4099c6685d0f7db9d33d7d691fd06e4cb17af64",
    "NZ/0/0": "104e7ab476b5695d6507210268eceffc15d7deda7f43f95b435ef6d12c67b4b8",
    "NZ/2/5": "2b58a628a1da62a8bad8ce2aefcbd7982b7ae8078cd6a3a59528f2091687ab32",
}


class Scripted(PolicyBase):
    """Policy with scripted dispositions and intervals, for hand-computed metrics."""
    name = "S"

    def __init__(self, disp, intervals, out=None):
        self.disp, self.ivs, self.extra = disp, intervals, out or {}

    def flow(self, t, src, dst, p, validated, typ):
        self.seq += 1
        return self.disp.get(self.seq, "pass")

    def finish(self, T):
        o = super().finish(T)
        o["intervals"] = self.ivs
        o.update(self.extra)
        return o


def iv(src, level, start, end, seq=0, effective=True):
    return {"src": src, "level": level, "start": start, "end": end, "auto": True, "kind": "x", "effective": effective, "seq": seq}


# ------------------------------------------------------------------------------------------------ D3 generator
def test_bgv1_reproduces_v1_streams_byte_for_byte():
    import json
    gold = json.loads((ROOT / "tests/data/p2_v1_digests.json").read_text())
    assert len(gold) == 22
    for k, want in gold.items():
        cell, m, s = k.split("/")
        st = make_stream(cell + "-v1", POOL, int(m), int(s))
        assert st.digest() == want, k
        assert st.variant == "v1" and st.label == cell + "-v1"


def test_bgv1_reproduces_pilot_digests_on_the_light_pool():
    runs = ROOT / "results/paper2/pilot/runs.csv"
    cache = ROOT / "results/paper2/pilot/pool_light.npz"
    if not (runs.exists() and cache.exists() and (ROOT / "dataset/testing-set.csv").exists()):
        pytest.skip("pilot files or the dataset are not present (the dataset is not in git)")
    from ids.p2.pool import build_light_pool
    df = pd.read_csv(runs)
    df = df[(df.policy == "B0") & (df.cell.isin(["BG", "NZ", "MIX", "SP_V5_R10"])) & (df.scenario_seed < 2) & (df.model_seed < 2)]
    base = build_light_pool(cache)
    pools = {m: base.subsample(np.random.default_rng([m, 99]), 0.5) for m in (0, 1)}
    assert len(df) == 16
    for _, r in df.iterrows():
        st = make_stream(r.cell + "-v1", pools[int(r.model_seed)], int(r.model_seed), int(r.scenario_seed), 0.3)
        assert st.digest()[:12] == r.stream_digest, (r.cell, r.model_seed, r.scenario_seed)


def class_pool(n=20000, seed=3):
    """Normal rows in three service classes with very different false-positive rates + a tiny class that must be merged."""
    r = np.random.default_rng(seed)
    cls = np.array(["tcp|FIN|http"] * 6000 + ["udp|CON|dns"] * 6000 + ["udp|INT|-"] * 3000 + ["tcp|RST|tiny"] * 10 + ["tcp|FIN|ftp"] * 20 + ["icmp|ECO|-"] * 5, dtype=object)
    cls = np.concatenate([cls, np.array(["tcp|FIN|http"] * (n - len(cls)), dtype=object)])[:n]
    fp = {"tcp|FIN|http": 0.05, "udp|CON|dns": 0.0, "udp|INT|-": 0.7, "tcp|RST|tiny": 0.9, "tcp|FIN|ftp": 0.5, "icmp|ECO|-": 0.5}
    p = np.array([0.5 if r.random() < fp[c] else 0.05 for c in cls])
    n_a = 3000
    cat = np.array(["Normal"] * n + list(r.choice(["DoS", "Exploits", "Fuzzers"], n_a)), dtype=object)
    y = (cat != "Normal").astype(np.int8)
    p = np.concatenate([p, r.beta(8, 1.5, n_a)])
    tc = np.concatenate([cls, np.array(["tcp|FIN|http"] * n_a, dtype=object)])
    v = np.concatenate([r.random(n) < 0.7, r.random(n_a) < 0.35])
    return Pool(p, y, cat, v, None, None, {}, tc)


def test_class_merging_and_shares():
    cm = _ClassModel(class_pool())
    # tiny classes (10, 20, 5 rows) are merged: tcp|RST|tiny + tcp|FIN|ftp -> "tcp|other" (30 rows); icmp|ECO|- -> "icmp|other" -> "other"
    assert "tcp|RST|tiny" not in cm.classes and "tcp|FIN|ftp" not in cm.classes
    assert "tcp|other" in cm.classes and "other" in cm.classes and "icmp|other" not in cm.classes
    assert cm.pi.sum() == pytest.approx(1.0) and len(cm.rows) == 20000


def test_v2_hosts_are_heterogeneous_and_preserve_the_pool_rate():
    pool = class_pool()
    t_lo = 0.3
    pool_rate = float((pool.p[pool.normal_idx] >= t_lo).mean())
    v1_sd, v2_sd, rates = [], [], []
    for sc in range(6):
        for variant in ("", "-v1"):
            s = make_stream("BG" + variant, pool, 0, sc, t_lo)
            d = dispersion(s, t_lo)
            if variant:
                v1_sd.append(d["fp_share_sd_nonnoisy"] / d["fp_share_sd_binomial"])
            else:
                v2_sd.append(d["fp_share_sd_nonnoisy"] / d["fp_share_sd_binomial"])
                nn = [i for i, h in enumerate(s.hosts) if not h["noisy"]]
                a = {h["addr"] for h in s.hosts if not h["noisy"]}
                fl = [(p >= t_lo) for sr, p, y in zip(s.src, s.p, s.y) if sr in a and y == 0]
                rates.append(np.mean(fl))
    assert np.mean(v1_sd) < 1.4            # v1: binomial spread (the pilot's finding: SD about equal to the binomial SD)
    assert np.mean(v2_sd) > 2.5            # v2: clearly over-dispersed host false-positive shares
    assert np.mean(rates) == pytest.approx(pool_rate, abs=0.03)     # E[w_h] = pi: the pool's per-flow rate is preserved in expectation


def test_v2_working_sets_and_determinism():
    pool = class_pool()
    s = make_stream("BG", pool, 1, 4, 0.3)
    assert make_stream("BG", pool, 1, 4, 0.3).digest() == s.digest() and s.variant == "v2" and s.label == "BG"
    idx = {a: i for i, a in enumerate(s.servers)}
    share = []
    for h in s.hosts:
        assert 1 <= len(h["ws"]) <= 60 and len(set(h["ws"])) == len(h["ws"])
        d = [idx[x] for sr, x in zip(s.src, s.dst) if sr == h["addr"]]
        if len(d) > 30:
            share.append(np.mean([x in set(h["ws"]) for x in d]))
    assert np.mean(share) > 0.88                                     # 0.9 to the working set (+ chance hits of the 0.1 uniform part)
    ws_sizes = [len(h["ws"]) for h in s.hosts]
    assert 2 <= np.mean(ws_sizes) <= 9                               # 1 + Poisson(4), mean 5
    # fan-out: a typical host contacts few distinct servers (v1 contacted about 6 per hour per host at 0.1/s... all 60 servers)
    v1 = make_stream("BG-v1", pool, 1, 4, 0.3)
    fan = lambda st: np.mean([len({d for sr, d in zip(st.src, st.dst) if sr == h["addr"]}) for h in st.hosts if not h["noisy"]])  # noqa: E731
    assert fan(s) < 0.5 * fan(v1)


def test_all_cells_and_labels():
    assert len(CELL_IDS) == 24 and ALL_CELLS[-1] == "BG-v1" and len(ALL_CELLS) == 25
    for c in ("BG", "NZ", "MIX", "SP_V5_R10", "E4"):
        make_stream(c, class_pool(), 0, 0, 0.3)


# ------------------------------------------------------------------------------------------------ D4 metrics
def test_bfl_host_minutes_and_hosts_rate_limited_hand_computed():
    H1, H2, A = "192.0.2.1", "192.0.2.2", "198.51.100.5"
    # H1: 4 benign flows; 1 dropped by L3 (seq order), 1 refused by the bucket; H2: 2 flows, both pass; A is an attacker
    ev = [(1000, H1, 0.1, 0, -1), (2000, H1, 0.1, 0, -1), (3000, H1, 0.1, 0, -1), (4000, H1, 0.1, 0, -1),
          (1500, H2, 0.1, 0, -1), (2500, H2, 0.1, 0, -1), (500, A, 0.9, 1, 0)]
    ev.sort()
    # processing order: 500 A, 1000 H1, 1500 H2, 2000 H1, 2500 H2, 3000 H1, 4000 H1  -> seq 0..6
    eps = [{"id": 0, "src": A, "kind": "burst", "type": "DoS", "start": 500, "end": 500, "n": 1, "containable": True}]
    s = hand_stream(ev, eps, [H1, H2], duration=600_000)
    ivs = [iv(H1, 2, 1000, 61_000, seq=1, effective=True), iv(H1, 3, 3000, 123_000, seq=5)]
    res = run_stream(s, Scripted({3: "limit_drop", 5: "drop", 6: "drop"}, ivs))
    m = compute_metrics(s, res, 0.3, "S")
    assert m["bfl_flows"] == 6 and m["bfl_dropped_l3"] == 2 and m["bfl_refused_l2"] == 1
    assert m["bfl"] == pytest.approx(3 / 6) and m["benign_limited_share"] == pytest.approx(3 / 6)
    assert m["benign_host_minutes_l2"] == pytest.approx(1.0)            # [1000, 61000) = 60 s
    assert m["benign_hosts_ratelimited"] == 1 and m["benign_hosts_ratelimited_share"] == pytest.approx(0.5)
    assert m["benign_host_minutes_blocked"] == pytest.approx(120 / 60) and m["bhb"] == 1


def test_forged_flows_are_not_benign_flow_loss_and_victim_metrics():
    V, H, A = "192.0.2.5", "192.0.2.6", "198.51.100.7"
    ev = [(100, V, 0.1, 0, -1), (200, V, 0.9, 1, 0), (300, V, 0.9, 1, 0), (400, V, 0.1, 0, -1), (500, H, 0.1, 0, -1)]
    eps = [{"id": 0, "src": V, "kind": "spoof", "type": None, "start": 200, "end": 300, "n": 2, "containable": False}]
    s = hand_stream(ev, eps, [V, H], victims=[V])
    # seq: 0 V100 genuine pass, 1 V200 forged dropped (limit_drop), 2 V300 forged limit_drop, 3 V400 genuine limit_drop, 4 H500 pass
    res = run_stream(s, Scripted({1: "limit_drop", 2: "limit_drop", 3: "limit_drop"}, [iv(V, 2, 150, 10_000, seq=0)]))
    m = compute_metrics(s, res, 0.3, "S")
    assert m["bfl_flows"] == 3 and m["bfl"] == pytest.approx(1 / 3)                          # forged flows excluded
    assert m["benign_limited_share"] == pytest.approx(3 / 5)                                  # the v1 quantity counted them
    assert m["victims_ratelimited"] == 1 and m["victims_blocked"] == 0
    assert m["victims_bfl"] == pytest.approx(1 / 2)                                           # victim's genuine flows: 100 pass, 400 refused


def test_token_bucket_pass_share_matches_analytic_formula():
    for r in (0.1, 0.5, 1.0):
        rng = np.random.default_rng(int(r * 100))
        sim = SimExecutor(5000)
        sim.acts = {"a": {"id": "a", "level": 2, "target": "x", "kind": "rate_limit", "expires_at": 10**12}}
        t = np.cumsum(rng.exponential(1000 / r, size=60_000)).astype(np.int64)
        got = [sim.disposition("x", "d", int(x)) for x in t]
        share = np.mean([g == "limit_pass" for g in got])
        assert share == pytest.approx(S.token_bucket_pass_share(r), abs=0.012), r
    assert S.token_bucket_pass_share(0.1) == pytest.approx(2 / 3) and S.token_bucket_pass_share(1.0) == pytest.approx(1 / 6)


# ------------------------------------------------------------------------------------------------ D5 effective containment
def fl(times, disps, src="a"):
    return [(i, t, src, 1, 0, d, False, 0.9) for i, (t, d) in enumerate(zip(times, disps))]


def test_effective_containment_hand_computed():
    # slow scan, one flow per 45 s: an L2 action at the 3rd flow does not stop it (bucket 5 s): PAL = 1 -> not contained by that action;
    # a block at the 8th flow (t = 315 s) leaves flows 9 and 10 dropped: PAL = 0 -> contained, TTC_eff = 315 s
    t = [45_000 * i for i in range(10)]
    d = ["pass"] * 3 + ["limit_pass"] * 5 + ["drop"] * 2
    a2 = {"start": t[2], "end": 10**9, "seq": 2, "level": 2}
    a3 = {"start": t[7], "end": 10**9, "seq": 7, "level": 3}
    r = episode_metrics(fl(t, d), [a2])
    assert r["contained"] is False and r["ttc_ms"] == 405_000 and r["afc"] == 10 and r["reached2"] and not r["reached3"]
    assert r["pal_first"] == pytest.approx(5 / 7)                                              # PAL(a2): 5 passes among the 7 later flows
    assert r["ttc_ms"] == 405_000 and r["tta2_ms"] == 90_000
    r = episode_metrics(fl(t, d), [a2, a3])
    assert r["contained"] and r["ttc_ms"] == 315_000 and r["pal"] == 0.0 and r["afc"] == 8
    assert r["tta2_ms"] == 90_000 and r["tta3_ms"] == 315_000 and r["reached3"] and r["leaked"] == 8


def test_pal_threshold_is_inclusive_and_right_censoring():
    t = list(range(0, 11_000, 1000))                                         # 11 flows at 0, 1 s, ..., 10 s
    d = ["pass"] * 1 + ["drop"] * 9 + ["pass"]                               # after a = 0: 10 remaining flows, exactly 1 passes -> PAL = 0.10
    r = episode_metrics(fl(t, d), [{"start": 0, "end": 10**9, "seq": 0, "level": 2}])
    assert PAL_MARGIN == 0.10 and r["contained"] and r["ttc_ms"] == 0
    d2 = ["pass"] * 1 + ["drop"] * 8 + ["pass"] * 2                          # 2 of 10 pass -> 0.2 > 0.1 -> censored at f_n - f_1
    r = episode_metrics(fl(t, d2), [{"start": 0, "end": 10**9, "seq": 0, "level": 2}])
    assert not r["contained"] and r["ttc_ms"] == 10_000 and r["afc"] == 11
    # an action at the last flow has no remaining flows: PAL = 0 (contained, TTC_eff = f_n - f_1)
    r = episode_metrics(fl(t, d2), [{"start": 10_000, "end": 10**9, "seq": 10, "level": 3}])
    assert r["contained"] and r["ttc_ms"] == 10_000
    # an action after the episode or without actions: not contained
    assert not episode_metrics(fl(t, d2), [{"start": 20_000, "end": 10**9, "seq": 99, "level": 3}])["contained"]
    assert not episode_metrics(fl(t, d2), [])["contained"]
    # earliest qualifying start wins even if an earlier action does not qualify; an action in force at f_1 counts with a = f_1
    r = episode_metrics(fl(t, ["pass"] * 3 + ["drop"] * 8), [{"start": -5000, "end": 10**9, "seq": -1, "level": 2}])
    assert not r["contained"]                                          # 2 of the 10 flows after f_1 pass: PAL 0.2
    r = episode_metrics(fl(t, ["drop"] * 11), [{"start": -5000, "end": 10**9, "seq": -1, "level": 3}])
    assert r["contained"] and r["ttc_ms"] == 0 and r["afc"] == 0


def test_compute_metrics_uses_effective_containment_and_ttas():
    A, H = "198.51.100.5", "192.0.2.1"
    t = [0, 1000, 2000, 3000, 4000, 5000]
    ev = [(x, A, 0.9, 1, 0) for x in t] + [(500, H, 0.1, 0, -1)]
    ev.sort()
    eps = [{"id": 0, "src": A, "kind": "burst", "type": "DoS", "start": 0, "end": 5000, "n": 6, "containable": True}]
    s = hand_stream(ev, eps, [H])
    # processing seq: A0=0, H500=1, A1000=2, A2000=3, A3000=4, A4000=5, A5000=6. L2 at A2000 (seq 3): later flows A3000 pass, A4000 drop, A5000 drop
    res = run_stream(s, Scripted({5: "limit_drop", 6: "limit_drop"}, [iv(A, 2, 2000, 10**6, seq=3)]))
    m = compute_metrics(s, res, 0.3, "S")
    e = m["episodes"][0]
    # R = flows after t=2000: 3 flows, 1 passes -> PAL 1/3 > 0.1: not contained; v1 would have said contained at 2000
    assert not e["contained"] and e["ttc_ms"] == 5000 and e["tta2_ms"] == 2000 and not e["reached3"] and e["tta3_ms"] == 5000
    assert m["containment_rate"] == 0.0 and m["tta2_rate"] == 1.0 and m["tta3_rate"] == 0.0 and m["leaked_flows"] == 4


# ------------------------------------------------------------------------------------------------ D6 relative leakage
def test_relative_leakage_hand_computed():
    A, H = "198.51.100.5", "192.0.2.1"
    ev = [(i * 1000, A, 0.9, 1, 0) for i in range(10)] + [(50, H, 0.1, 0, -1)]
    ev.sort()
    eps = [{"id": 0, "src": A, "kind": "burst", "type": "DoS", "start": 0, "end": 9000, "n": 10, "containable": True}]
    s = hand_stream(ev, eps, [H])
    b0 = compute_metrics(s, run_stream(s, B0()), 0.3, "B0")
    assert b0["leaked_flows"] == 10
    m = compute_metrics(s, run_stream(s, B2(0.5)), 0.3, "B2", b0_leaked=b0["leaked_flows"])
    assert m["leaked_flows"] == 1 and m["rl"] == pytest.approx(0.1) and m["rl_pp"] == pytest.approx(10.0)
    assert np.isnan(compute_metrics(s, run_stream(s, B0()), 0.3, "B0")["rl"])                 # no reference given


def test_e3_horizon_no_cap_and_factorial_arms_run():
    s = make_stream("E3", POOL, 0, 3)
    runs = {}
    for name, pol in (("B0", B0()), ("B4", B4()), ("A6", B4(arm="A6")), ("A7", B4(arm="A7")), ("A6A7", B4(arm="A6+A7"))):
        res = run_stream(s, pol)
        runs[name] = (res, compute_metrics(s, res, 0.3, name))
    b0 = runs["B0"][1]["leaked_flows"]
    assert b0 > 2500                                                   # ~100 cycles of 30 flows in 7,200 s
    assert max(f[1] for f in runs["B4"][0].flows) < 7_200_000
    for k in ("B4", "A6", "A7", "A6A7"):
        mk = compute_metrics(s, runs[k][0], 0.3, k, b0_leaked=b0)
        assert 0 <= mk["rl"] < 1 and mk["rl_pp"] == pytest.approx(100 * mk["leaked_flows"] / b0)
    # with repeat memory off, block lengths never double: all L3 actions of A6A7 have the base TTL (300 s)
    ttl = {iv["end"] - iv["start"] for iv in runs["A6A7"][0].out["intervals"] if iv["level"] == 3}
    assert ttl and all(x <= 300_000 for x in ttl)


# ------------------------------------------------------------------------------------------------ D8
def test_breaker_rising_edges():
    assert EA.breaker_trips([]) == 0
    assert EA.breaker_trips([1000]) == 1
    # a decision more than 600,000 ms after the previous one starts a new trip; exactly 600,000 ms is the same trip
    assert EA.breaker_trips([0, 1000, 2000, 602_000, 700_000, 1_400_000]) == 2        # 602,000 - 2000 = 600,000: same trip; 1,400,000 - 700,000: new
    assert EA.breaker_trips([0, 1000, 2000]) == 1
    assert EA.breaker_trips([0, 600_000]) == 1 and EA.breaker_trips([0, 600_001]) == 2
    assert EA.breaker_trips([0, 500_000, 1_000_000, 1_500_000]) == 1          # chained gaps below 10 min stay one trip
    assert EA.breaker_trips([1_500_000, 0, 500_000, 1_000_000, 3_000_000]) == 2


def test_incident_coverage_hand_computed():
    A, V, H = "198.51.100.5", "192.0.2.5", "192.0.2.6"
    s = Stream("X", 0, 0, 100_000)
    s.episodes = [{"id": 0, "src": A, "kind": "burst", "type": "DoS", "start": 0, "end": 100, "n": 1, "containable": True},
                  {"id": 1, "src": V, "kind": "spoof", "type": None, "start": 0, "end": 100, "n": 1, "containable": False}]
    flows = [(0, 50, A, 1, 0, "pass", False, 0.9), (1, 60, V, 1, 1, "pass", True, 0.9), (2, 70, H, 0, -1, "pass", True, 0.9)]
    recs = [{"src": A, "start": 40, "last": 80, "has_suggestion": False},      # attack incident, no suggestion
            {"src": V, "start": 55, "last": 65, "has_suggestion": True},       # spoof victim incident (attack flow forged)
            {"src": V, "start": 100_000, "last": 100_001, "has_suggestion": False},   # no attack flow inside its window: benign
            {"src": H, "start": 60, "last": 80, "has_suggestion": False}]      # benign
    c = incident_coverage(s, flows, recs)
    assert c == {"attack_incidents": 2, "attack_incidents_no_suggestion": 1, "attack_incidents_nonspoof": 1,
                 "attack_incidents_nonspoof_no_suggestion": 1}


def test_cap_withheld_and_attack_incidents_without_suggestion_from_the_engine():
    """With the hourly suggestion cap at 1, later incidents (here an attacker's) get nothing and the withheld candidates are counted."""
    hosts = [f"192.0.2.{i}" for i in range(1, 6)]
    A = "198.51.100.9"
    ev = []
    for k, h in enumerate(hosts[:3]):                     # three benign hosts with a flagged burst early
        ev += [(1000 * k + 100 * j, h, 0.5, 0, -1) for j in range(6)]
    ev += [(20_000 + 200 * j, A, 0.95, 1, 0) for j in range(8)]
    ev.sort()
    eps = [{"id": 0, "src": A, "kind": "burst", "type": "DoS", "start": 20_000, "end": 21_400, "n": 8, "containable": True}]
    s = hand_stream(ev, eps, hosts, duration=60_000)
    s.gateway = s.admin = None
    pol = B4(overrides={"suggestions": {"max_new_per_hour": 1}})
    res = run_stream(s, pol)
    m = compute_metrics(s, res, 0.3, "B4")
    assert m["suggestions"] == 1 and m["suggestions_cap_withheld"] > 0
    assert m["attack_incidents"] == 1 and m["attack_incidents_no_suggestion"] == 1
    # with the default cap the attacker's incident is suggested
    m2 = compute_metrics(s, run_stream(s, B4()), 0.3, "B4")
    assert m2["attack_incidents_no_suggestion"] == 0 and m2["suggestions_cap_withheld"] == 0


# ------------------------------------------------------------------------------------------------ I9 and arms
def test_i9_non_interference_on_sp_streams_and_gate_ablation_breaks_it():
    pool = class_pool()
    broke = 0
    for ss in range(4):
        for cell in ("SP_V5_R10", "SP_V20_R10", "SP_V1_R10"):
            s = make_stream(cell, pool, 0, ss, 0.3)
            r = i9_check(s, lambda: B4())
            assert r["i9_pass"] and r["spoof_attributable_victim_blocks"] == 0, (cell, ss, r)
            if not i9_check(s, lambda: B4(arm="A3"))["i9_pass"]:
                broke += 1
    assert broke >= 1                                                  # with the gate off a forged flood does get victims blocked
    # the check detects interference: a plain threshold policy on all flows blocks the victims
    s = make_stream("SP_V5_R10", pool, 0, 0, 0.3)
    r = i9_check(s, lambda: B2(0.5))
    assert not r["i9_pass"] and r["n_only_with"] + r["n_only_without"] >= 1       # blocks start at other times with the forged flood


def test_without_forged_removes_only_spoof_flows():
    s = make_stream("SP_V5_R10", POOL, 0, 0, 0.3)
    c = without_forged(s)
    assert len(c) < len(s) and all(not (e >= 0 and s.episodes[e]["kind"] == "spoof") for e in c.ep)
    assert sum(1 for e in s.ep if e >= 0) == len(s) - len(c)
    assert s.digest() == make_stream("SP_V5_R10", POOL, 0, 0, 0.3).digest()          # the original is untouched
    assert all(c.t[i] <= c.t[i + 1] for i in range(len(c) - 1))


def test_arms_overrides_and_validity():
    cfg = EA.default_config()
    assert EA.engine_generation(cfg) == "v1.1"
    assert EA.arm_overrides("A3") == {"l3_gate": "off"} and EA.arm_overrides("A3-v1") == {"l3_gate": "v1", "l3b": {"strong_min": 8}}
    assert EA.arm_overrides("A6+A7") == {**EA.arm_overrides("A6"), **EA.arm_overrides("A7")}
    assert EA.arm_overrides("A9") == {"max_auto_level": 2}
    assert EA.arm_overrides("A2w")["band"]["t_lo"] == cfg["band"]["t_hi"] and EA.arm_overrides("A2s")["band"]["t_hi"] == cfg["band"]["t_lo"]
    with pytest.raises(ValueError):
        EA.arm_overrides("A99")
    s = make_stream("MIX", POOL, 0, 0, 0.3)
    for arm in ("B4", "A1", "A2w", "A2s", "A3", "A3-v1", "A6", "A7", "A6+A7", "A9"):
        pol = B4(arm=arm)
        compute_metrics(s, run_stream(s, pol), 0.3, pol.name)
        assert pol.cfg is not None
    assert B4(arm="A3-v1").name == "A3-v1" and B4().name == "B4"
    m = compute_metrics(s, run_stream(s, B4(arm="A9")), 0.3, "A9")
    assert m["max_concurrent_blocks"] == 0                              # no automatic blocks at max_auto_level 2


# ------------------------------------------------------------------------------------------------ statistics
def test_e3_contrasts_and_paired_combo():
    rows = []
    eff = {"B4": 40.0, "A6": 46.0, "A7": 55.0, "A6A7": 70.0}
    for m in range(6):
        for k in range(3):
            for p, v in eff.items():
                rows.append(dict(policy=p, cell="E3", model_seed=m, scenario_seed=k, rl_pp=v + m * 0.3 + k * 0.1))
    df = pd.DataFrame(rows)
    c = S.e3_contrasts(df, n_boot=100)
    assert c["H5_memory_given_long_window"]["diff"] == pytest.approx(-6.0)             # RL(B4) - RL(A6)
    assert c["memory_isolated"]["diff"] == pytest.approx(55.0 - 70.0)                  # RL(A7) - RL(A6+A7)
    assert c["interaction"]["diff"] == pytest.approx((46 - 40) - (70 - 55))            # [A6 - B4] - [A6A7 - A7] = -9
    assert c["interaction"]["n_model_seeds"] == 6 and c["interaction"]["n_streams"] == 18
    a = S.paired_diff(df, "rl_pp", "B4", "A6", "E3", n_boot=50)
    assert a["diff"] == pytest.approx(c["H5_memory_given_long_window"]["diff"])


def test_episode_km_and_i9_summary():
    ep = pd.DataFrame({"ttc_ms": [1000, 2000, 5000], "contained": [True, True, False]})
    # S(t): 1 until 1000, 2/3 until 2000, 1/3 after; restricted to 5000: 1000 + 2/3*1000 + 1/3*3000
    assert S.episode_km(ep, 5000) == pytest.approx(1000 + 2000 / 3 + 1000)
    r = S.i9_summary([True] * 20)
    assert r["all_pass"] and r["lo"] == pytest.approx(S.clopper_lower(20, 20, 0.025), rel=1e-6) and r["hi"] == 1.0
    r = S.i9_summary([True] * 19 + [False])
    assert not r["all_pass"] and r["passed"] == 19 and 0 < r["lo"] < 0.95 < r["hi"] <= 1.0
