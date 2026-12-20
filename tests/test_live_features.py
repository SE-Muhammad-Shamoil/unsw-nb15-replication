"""Live feature spec: partitions, exclusions, dataset identities, audit determinism."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from ids.features_live import (ALL_FEATURES, EXCLUDED, FEATURE_SETS, L_ONLY, LIVE_CORE_FEATURES,  # noqa: E402
                               LIVE_FEATURES, TIER)


def test_counts():
    assert len(ALL_FEATURES) == 42 and len(set(ALL_FEATURES)) == 42
    assert len(LIVE_FEATURES) == 27
    assert len(LIVE_CORE_FEATURES) == 21
    assert len(EXCLUDED) == 15


def test_lists_partition_the_42():
    assert set(LIVE_FEATURES) | set(EXCLUDED) == set(ALL_FEATURES)
    assert not set(LIVE_FEATURES) & set(EXCLUDED)
    assert set(LIVE_CORE_FEATURES) < set(LIVE_FEATURES)
    assert set(LIVE_FEATURES) - set(LIVE_CORE_FEATURES) == set(L_ONLY)


@pytest.mark.parametrize("bad", ["sttl", "dttl", "ct_state_ttl", "service", "swin", "dwin", "stcpb", "dtcpb",
                                 "trans_depth", "response_body_len", "is_ftp_login", "ct_ftp_cmd",
                                 "ct_flw_http_mthd", "ct_srv_src", "ct_srv_dst"])
def test_no_excluded_name_in_live(bad):
    assert bad not in LIVE_FEATURES and bad not in LIVE_CORE_FEATURES and bad in EXCLUDED


def test_feature_sets_and_tiers():
    assert FEATURE_SETS["live"] == LIVE_FEATURES and FEATURE_SETS["live_core"] == LIVE_CORE_FEATURES
    assert len(FEATURE_SETS["all"]) == 42
    assert set(TIER) == set(LIVE_FEATURES) and set(TIER.values()) <= {"F", "A"}
    assert all(len(v) == 2 and v[1] for v in EXCLUDED.values())


@pytest.fixture(scope="module")
def audit_rows():
    from ids import data
    import live_feature_audit as audit
    try:
        train, _ = data.load_official()
    except Exception as e:  # dataset not present (e.g. CI without data)
        pytest.skip(f"dataset unavailable: {e}")
    return {(s, f, k): v for s, f, k, v in audit.build_rows(train)}


def test_identities_hold(audit_rows):
    assert float(audit_rows[("identity", "rate", "median_rel_err")]) < 1e-6
    assert float(audit_rows[("identity", "rate", "share_within_1e-3")]) > 0.999
    assert float(audit_rows[("identity", "sinpkt", "median_rel_err")]) < 1e-6
    assert float(audit_rows[("identity", "smean", "median_rel_err")]) < 0.01
    assert float(audit_rows[("identity", "tcprtt", "max_abs_err_vs_synack_plus_ackdat")]) < 1e-9
    assert float(audit_rows[("identity", "sbytes", "min")]) == 28
    assert float(audit_rows[("identity", "dur", "max")]) <= 60
