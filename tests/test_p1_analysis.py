import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ids import stats as st, explain


def test_holm_known_values_and_monotone():
    adj = st.holm([0.01, 0.04, 0.03, 0.005])
    assert np.allclose(adj, [0.03, 0.06, 0.06, 0.02])
    assert np.all(st.holm([0.5, 0.9]) <= 1.0)


def test_wilcoxon_matches_scipy_and_handles_zeros():
    d = np.array([0.1, 0.2, 0.3, 0.15, 0.25, 0.12])
    assert abs(st.wilcoxon_p(d) - 0.03125) < 1e-9
    assert np.isnan(st.wilcoxon_p(np.zeros(5)))


def test_cluster_bootstrap_covers_true_difference_and_respects_clusters():
    rng = np.random.default_rng(0)
    n_g, per = 200, 5
    groups = np.repeat(np.arange(n_g), per)
    neg = np.ones(n_g * per)
    fa = (rng.random(n_g * per) < 0.30).astype(float)
    fb = (rng.random(n_g * per) < 0.10).astype(float)
    est, lo, hi = st.cluster_bootstrap_ratio_diff(groups, fa, neg, fb, neg, n_boot=500, seed=1)
    assert lo < est < hi and lo > 0.1 and hi < 0.3  # true diff 0.2
    # duplicated rows inside groups widen nothing wrongly: identical arms -> interval around 0
    e2, l2, h2 = st.cluster_bootstrap_ratio_diff(groups, fa, neg, fa, neg, n_boot=200, seed=1)
    assert e2 == 0 and l2 == 0 and h2 == 0


def test_cluster_bootstrap_multi_run_shape():
    groups = np.repeat(np.arange(50), 4)
    x = np.random.default_rng(1).random((3, 200)) < 0.5
    e, lo, hi = st.cluster_bootstrap_ratio_diff(groups, x, np.ones_like(x, float), x * 0, np.ones_like(x, float), n_boot=100)
    assert lo <= e <= hi


def test_classify_rules():
    assert st.classify("lower", -0.05, -0.03, 0.001, delta=0.01) == "supported"
    assert st.classify("lower", -0.05, -0.005, 0.001, delta=0.01) == "small"
    assert st.classify("lower", 0.01, 0.03, 0.9, delta=0.01) == "worse"
    assert st.classify("lower", -0.01, 0.02, 0.4, delta=0.01) == "not distinguishable"
    assert st.classify("noninf", -0.005, 0.01, 0.01, margin=-0.01) == "supported"
    assert st.classify("noninf", -0.05, -0.03, 0.9, margin=-0.01) == "inferior"


def test_deletion_faithful_ranking_drops_faster_than_random():
    rng = np.random.default_rng(0)
    n, f = 400, 12
    X = rng.random((n, f)).astype(np.float32)
    w = np.zeros(f); w[:3] = [3, 2, 1]
    prob = lambda M: np.stack([1 - 1 / (1 + np.exp(-(M @ w - 3))), 1 / (1 + np.exp(-(M @ w - 3)))], 1)
    order_true = np.tile(np.argsort(-w), (n, 1))
    order_rand = explain.random_order(n, f, 0)
    bg = np.zeros(f, dtype=np.float32); cls = np.ones(n, dtype=int)
    ms = [0, 1, 2, 3, 6]
    d_true = explain.curve_auc(ms, explain.deletion_curve(prob, X, order_true, bg, ms, cls))
    d_rand = explain.curve_auc(ms, explain.deletion_curve(prob, X, order_rand, bg, ms, cls))
    assert d_true < d_rand
    assert explain.comprehensiveness(prob, X, order_true, bg, 3, cls) > explain.comprehensiveness(prob, X, order_rand, bg, 3, cls)
    assert explain.sufficiency(prob, X, order_true, bg, 3, cls) < explain.sufficiency(prob, X, order_rand, bg, 3, cls)
