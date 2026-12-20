"""Paper 1 library tests that need no dataset: inner splits, calibration, conformal, selective, explain."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ids import calib, explain, inner, metrics, selective  # noqa: E402


# ------------------------------------------------------------------ inner splits
def _groups(n_groups=400, seed=0):
    rng = np.random.default_rng(seed)
    sizes = rng.choice([1, 1, 1, 2, 5, 40], size=n_groups)  # heavy duplicates, like the official train set
    g = np.repeat(np.arange(n_groups, dtype=np.uint64) * 7919, sizes)
    strata = np.repeat(rng.choice(["a", "b", "c", "rare"], size=n_groups, p=[0.5, 0.3, 0.17, 0.03]), sizes)
    return g, strata


def test_no_group_crosses_fit_cal_val_and_all_rows_covered():
    g, s = _groups()
    parts = inner.group_stratified_split(g, s, seed=3)
    sets = {k: set(g[v].tolist()) for k, v in parts.items()}
    assert not (sets["fit"] & sets["cal"]) and not (sets["fit"] & sets["val"]) and not (sets["cal"] & sets["val"])
    assert sum(len(v) for v in parts.values()) == len(g)
    assert len(np.unique(np.concatenate(list(parts.values())))) == len(g)


def test_inner_fractions_close_to_60_20_20_and_stratified_and_seeded():
    g, s = _groups(3000)
    parts = inner.group_stratified_split(g, s, seed=1)
    n = len(g)
    assert [round(len(parts[k]) / n, 1) for k in ("fit", "cal", "val")] == [0.6, 0.2, 0.2]
    for cls in ("a", "b", "c"):
        share = len(np.intersect1d(parts["fit"], np.where(s == cls)[0])) / (s == cls).sum()
        assert abs(share - 0.6) < 0.05
    again = inner.group_stratified_split(g, s, seed=1)
    other = inner.group_stratified_split(g, s, seed=2)
    assert np.array_equal(parts["val"], again["val"]) and not np.array_equal(parts["val"], other["val"])


def test_assert_no_group_overlap_detects_a_leak():
    g = np.array([1, 1, 2, 3])
    with pytest.raises(AssertionError):
        inner.assert_no_group_overlap(g, {"fit": np.array([0]), "val": np.array([1])})


def test_cluster_heldout_val_is_whole_clusters_and_group_clean():
    rng = np.random.default_rng(0)
    centres = rng.normal(size=(6, 4)) * 10
    X = np.concatenate([c + rng.normal(size=(300, 4)) for c in centres]).astype(np.float32)
    g = np.arange(len(X), dtype=np.uint64)
    parts = inner.cluster_heldout_split(X, g, seed=0, n_clusters=6, val_frac=0.34)
    from sklearn.cluster import KMeans

    lab = KMeans(n_clusters=6, n_init=3, random_state=0).fit_predict(X)
    val_clusters = set(lab[parts["val"]].tolist())
    for c in val_clusters:  # every row of a held-out cluster is in VAL, none in FIT/CAL
        assert set(np.where(lab == c)[0]) <= set(parts["val"].tolist())
    assert not set(lab[parts["fit"]].tolist()) & val_clusters
    assert len(parts["val"]) / len(X) == pytest.approx(0.33, abs=0.08)
    assert sum(len(v) for v in parts.values()) == len(X)


# ------------------------------------------------------------------ calibration
def test_ece_known_cases():
    n = 60000
    rng = np.random.default_rng(0)
    p = rng.uniform(size=n)
    y = (rng.uniform(size=n) < p).astype(float)  # perfectly calibrated by construction
    assert calib.ece_binned(p, y) < 0.01
    assert calib.ece_binned(np.full(100, 0.9), np.tile([1.0, 0.0], 50)) == pytest.approx(0.4, abs=0.03)
    assert calib.ece_binned(np.full(100, 1.0), np.ones(100)) == pytest.approx(0.0)
    # two equal-mass bins, hand computed: bin1 conf 0.2 acc 0 -> 0.2; bin2 conf 0.8 acc 1 -> 0.2
    assert calib.ece_binned(np.array([0.1, 0.3, 0.7, 0.9]), np.array([0, 0, 1, 1]), n_bins=2) == pytest.approx(0.2)


def test_brier_nll_known_values():
    P = np.array([[1.0, 0.0], [0.5, 0.5]])
    y = np.array([0, 1])
    assert calib.brier(P, y) == pytest.approx((0 + 0.5) / 2)
    assert calib.nll(P, y) == pytest.approx(-np.log(0.5) / 2, rel=1e-6)
    assert calib.nll(np.array([[0.0, 1.0]]), np.array([0])) < 40  # clipped, finite


def _overconfident(n=6000, k=4, seed=0):
    rng = np.random.default_rng(seed)
    logits = rng.normal(size=(n, k)) * 1.0
    p_true = np.exp(logits) / np.exp(logits).sum(1, keepdims=True)
    y = np.array([rng.choice(k, p=r) for r in p_true])
    z = logits * 3.0  # overconfident model: sharpened logits
    P = np.exp(z) / np.exp(z).sum(1, keepdims=True)
    return P, y


def test_temperature_scaling_monotone_and_fixes_overconfidence():
    P, y = _overconfident()
    h = len(y) // 2
    ts = calib.TemperatureScaler().fit(P[:h], y[:h])
    Q = ts.predict(P[h:])
    assert ts.T > 1.5
    assert np.array_equal(P[h:].argsort(axis=1), Q.argsort(axis=1))  # monotone: class order within each row kept
    assert np.allclose(Q.sum(1), 1)
    assert calib.nll(Q, y[h:]) < calib.nll(P[h:], y[h:])
    assert calib.ece_top_label(Q, y[h:]) < calib.ece_top_label(P[h:], y[h:])


@pytest.mark.parametrize("cls", [calib.IsotonicBinary, calib.PlattScaler])
def test_binary_calibrators_are_monotone(cls):
    rng = np.random.default_rng(1)
    p = rng.uniform(size=4000)
    y = (rng.uniform(size=4000) < p**2).astype(int)  # miscalibrated
    cal = cls().fit(p, y)
    grid = np.linspace(0, 1, 501)
    out = cal.predict(grid)
    assert np.all(np.diff(out) >= -1e-12)
    assert out.min() >= 0 and out.max() <= 1


def test_isotonic_ovr_per_class_map_monotone_and_rows_sum_to_one():
    P, y = _overconfident(3000)
    iso = calib.IsotonicOvR().fit(P, y)
    grid = np.linspace(0, 1, 201)
    for k, m in enumerate(iso.maps):
        if not isinstance(m, float):
            assert np.all(np.diff(m.predict(grid)) >= -1e-12)
    assert np.allclose(iso.predict(P).sum(1), 1)


def test_dirichlet_valid_probabilities_and_improves_nll():
    P, y = _overconfident()
    h = len(y) // 2
    dc = calib.DirichletCalibrator().fit(P[:h], y[:h])
    Q = dc.predict(P[h:])
    assert np.allclose(Q.sum(1), 1) and Q.min() >= 0
    assert calib.nll(Q, y[h:]) < calib.nll(P[h:], y[h:])


def test_calibrators_handle_class_absent_in_cal():
    P, y = _overconfident(1500)
    y = np.where(y == 3, 2, y)  # class 3 never occurs
    for c in (calib.IsotonicOvR(), calib.DirichletCalibrator(), calib.TemperatureScaler()):
        Q = c.fit(P, y).predict(P)
        assert Q.shape == P.shape and np.allclose(Q.sum(1), 1) and np.isfinite(Q).all()


# ------------------------------------------------------------------ selective
def test_conformal_marginal_and_class_conditional_coverage_on_exchangeable_data():
    rng = np.random.default_rng(0)
    K, n = 4, 24000
    logits = rng.normal(size=(n, K)) * 1.5
    P = np.exp(logits) / np.exp(logits).sum(1, keepdims=True)
    y = np.array([rng.choice(K, p=r) for r in P])  # P is the true conditional: exchangeable by construction
    cal, test = slice(0, 12000), slice(12000, n)
    for alpha in (0.01, 0.05, 0.10):
        q = selective.fit_mondrian_lac(P[cal], y[cal], alpha)
        rep = selective.conformal_report(selective.predict_sets(P[test], q), y[test], list(map(str, range(K))))
        assert rep["coverage"] >= 1 - alpha - 0.01
        for k, c in rep["per_class_coverage"].items():
            assert c >= 1 - alpha - 0.03, (alpha, k, c)
        assert rep["coverage"] <= 1 - alpha + 0.03


def test_conformal_rank_rule_small_class_is_always_included():
    P = np.array([[0.9, 0.1]] * 3 + [[0.2, 0.8]] * 3)
    y = np.array([0, 0, 0, 1, 1, 1])
    q = selective.fit_mondrian_lac(P, y, alpha=0.01)  # ceil(4*0.99)=4 > 3 -> inf
    assert np.isinf(q).all()
    assert selective.predict_sets(P, q).all()


def test_margin_band_meets_constraints_and_reports_infeasible():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 20000)
    p = np.clip(rng.normal(0.25 + 0.5 * y, 0.18), 0, 1)
    b = selective.fit_margin_band(p, y, max_fnr=0.03, max_fpr=0.07)
    assert b["feasible"] and b["t_lo"] <= b["t_hi"]
    m = selective.decision_metrics(y, selective.apply_band(p, b["t_lo"], b["t_hi"]))
    assert m["auto_fnr"] <= 0.03 + 1e-9 and m["auto_fpr"] <= 0.07 + 1e-9
    assert 0.3 < m["coverage"] < 1
    # noise score: no band satisfies the constraints
    bad = selective.fit_margin_band(rng.uniform(size=5000), rng.integers(0, 2, 5000))
    assert not bad["feasible"] and bad["shortfall"] > 0


def test_decision_metrics_hand_case_and_review_rates():
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    d = np.array([0, 1, -1, 0, 1, 0, -1, 1])
    m = selective.decision_metrics(y, d)
    assert m["coverage"] == pytest.approx(6 / 8)
    assert m["auto_fpr"] == pytest.approx(1 / 3)
    assert m["auto_fnr"] == pytest.approx(1 / 3)
    assert m["e2e_alert_fpr"] == pytest.approx(2 / 4) and m["e2e_pass_fnr"] == pytest.approx(2 / 4)
    rr = selective.review_rates(d, np.array([0, 0, 0, 0, 1, 1, 1, 1]), ["N", "A"])
    assert rr == {"N": 0.25, "A": 0.25}


def test_risk_coverage_aurc_ordering():
    rng = np.random.default_rng(0)
    conf = rng.uniform(size=5000)
    err = (rng.uniform(size=5000) > conf).astype(float)  # low confidence -> more errors
    cov, risk = selective.risk_coverage(conf, err)
    assert cov[-1] == 1 and risk[-1] == pytest.approx(err.mean())
    assert selective.aurc_oracle(err) < selective.aurc(conf, err) < selective.aurc_random(err)
    assert selective.risk_at_coverage(conf, err, 0.5) < err.mean()


# ------------------------------------------------------------------ explain
def _xgb_toy():
    import xgboost as xgb

    rng = np.random.default_rng(0)
    X = rng.normal(size=(1500, 6)).astype(np.float32)
    y = (X[:, 0] + 0.2 * X[:, 1] > 0).astype(int) + (X[:, 2] > 1)  # 3 classes; feature 0 dominates
    m = xgb.XGBClassifier(n_estimators=40, max_depth=3, n_jobs=2).fit(X, y)
    return m, X, y


def test_pred_contribs_sum_to_margin_and_importance_finds_feature_zero():
    import xgboost as xgb

    m, X, y = _xgb_toy()
    c = explain.contribs(m, X[:200])
    assert c.shape == (200, 3, 7)
    margin = m.get_booster().predict(xgb.DMatrix(X[:200]), output_margin=True)
    assert np.allclose(c.sum(axis=2), margin, atol=1e-3)
    imp = explain.aggregate_importance(c)
    assert imp.argmax() == 0 and imp.sum() == pytest.approx(1.0, abs=1e-6)


def test_deletion_faster_for_shap_order_than_random_and_insertion_rises():
    m, X, y = _xgb_toy()
    Xs = X[:300]
    c = explain.contribs(m, Xs)
    pred = m.predict_proba(Xs).argmax(1)
    order = explain.per_alert_order(c, pred)
    bg = explain.background(X)
    ms = [0, 1, 2, 3]
    pf = m.predict_proba
    shap_del = explain.deletion_curve(pf, Xs, order, bg, ms, pred)
    rnd_del = explain.deletion_curve(pf, Xs, explain.random_order(len(Xs), 6, 0), bg, ms, pred)
    assert shap_del[0] == pytest.approx(rnd_del[0]) and shap_del[2] < rnd_del[2]
    assert explain.curve_auc(ms, shap_del) < explain.curve_auc(ms, rnd_del)
    ins = explain.insertion_curve(pf, Xs, order, bg, [0, 3, 6], pred)
    assert ins[2] == pytest.approx(shap_del[0], abs=1e-5) and ins[2] >= ins[0]
    assert explain.comprehensiveness(pf, Xs, order, bg, 2, pred) > 0


def test_stability_identical_attributions_give_one_and_noise_less():
    rng = np.random.default_rng(0)
    A = np.abs(rng.normal(size=(50, 12)))
    assert np.allclose(explain.topk_spearman(A, A, k=5), 1.0)
    assert np.allclose(explain.topk_jaccard(A, A, k=5), 1.0)
    B = np.abs(rng.normal(size=(50, 12)))
    assert np.nanmean(explain.topk_spearman(A, B, k=5)) < 0.8
    assert explain.rank_agreement(np.arange(10.0), np.arange(10.0)) == pytest.approx(1.0)


# ------------------------------------------------------------------ metrics additions
def test_multiclass_and_per_class_metrics_known():
    y = np.array([0, 0, 1, 1, 2, 2])
    p = np.array([0, 1, 1, 1, 2, 0])
    mm = metrics.multiclass_metrics(y, p, labels=[0, 1, 2, 3])  # class 3 absent: counts 0 in macro
    assert mm["accuracy"] == pytest.approx(4 / 6)
    pc = metrics.per_class_table(y, p, ["a", "b", "c", "d"])
    assert pc[1]["precision"] == pytest.approx(2 / 3) and pc[1]["recall"] == pytest.approx(1.0)
    assert pc[3]["support"] == 0 and pc[3]["f1"] == 0
    assert mm["macro_f1"] == pytest.approx(np.mean([x["f1"] for x in pc]))
    cm = metrics.confusion_normalised(y, p, 4)
    assert cm[0].tolist() == [0.5, 0.5, 0, 0] and cm[3].sum() == 0


def test_r95_threshold_and_fpr_at_recall():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 5000)
    s = rng.normal(y * 2.0, 1.0)
    t = metrics.r95_threshold(y, s)
    rec = ((s >= t) & (y == 1)).sum() / (y == 1).sum()
    assert rec >= 0.95
    assert ((s >= t) & (y == 0)).sum() / (y == 0).sum() == pytest.approx(metrics.fpr_at_recall(y, s, 0.95))
