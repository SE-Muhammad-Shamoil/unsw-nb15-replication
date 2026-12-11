import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ids import data, metrics, stats  # noqa: E402

HAVE_DATA = all((data.DATA_DIR / f).exists() for f in (data.TRAIN_FILE, data.TEST_FILE))
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="dataset files not present")


def test_metrics_known_confusion_matrix():
    y = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0])
    p = np.array([1, 1, 1, 0, 1, 0, 0, 0, 0, 0])
    m = metrics.binary_metrics(y, p, p.astype(float))
    assert m["accuracy"] == pytest.approx(0.8)
    assert m["fpr"] == pytest.approx(1 / 6)
    assert m["fnr"] == pytest.approx(1 / 4)
    assert m["recall"] == pytest.approx(0.75)
    assert m["precision"] == pytest.approx(0.75)


def test_mean_ci_matches_hand_computation():
    mean, lo, hi = stats.mean_ci([1, 2, 3, 4, 5])
    half = 2.7764451 * np.std([1, 2, 3, 4, 5], ddof=1) / np.sqrt(5)
    assert mean == pytest.approx(3.0)
    assert hi - mean == pytest.approx(half, rel=1e-5)
    assert mean - lo == pytest.approx(half, rel=1e-5)


@needs_data
def test_protocol_a_sizes():
    s = data.make_split("A", 0)
    assert s.info["n_train"] == 175_341
    assert s.info["n_test"] == 82_332
    assert s.X_train.shape[0] == len(s.y_train)


@needs_data
def test_protocol_b_no_group_leak_and_reproducible():
    a = data.make_split("B", 0)
    b = data.make_split("B", 0)
    c = data.make_split("B", 1)
    assert a.info["n_train"] == b.info["n_train"]
    assert np.array_equal(a.y_test, b.y_test)
    assert (a.info["n_train"], a.info["n_test"]) != (c.info["n_train"], c.info["n_test"]) or not np.array_equal(a.y_test, c.y_test)
    assert abs(a.info["attack_rate_train"] - a.info["attack_rate_test"]) < 0.005


@needs_data
def test_full_feature_set_loaded():
    tr, te = data.load_official()
    assert tr.shape[1] == 45 and te.shape[1] == 45
    feats = data.feature_columns(tr)
    assert len(feats) == 42
    for c in ("sttl", "dttl", "ct_state_ttl"):
        assert c in feats


@needs_data
def test_group_id_is_never_a_model_feature():
    s = data.make_split("B", 0)
    assert not any("group" in n for n in s.feature_names)
    n_num = sum(n.startswith("num__") for n in s.feature_names)
    assert n_num == 39  # 42 features minus 3 categorical
