"""Paper 1 pipeline and run-engine tests on a 5% group sample of the real data (skipped without the dataset)."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ids import data, inner, pipeline  # noqa: E402

HAVE_DATA = all((data.DATA_DIR / f).exists() for f in (data.TRAIN_FILE, data.TEST_FILE))
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="dataset files not present")
SCRIPT = ROOT / "scripts" / "p1_fit.py"


@pytest.fixture(scope="module")
def prep_a():
    return pipeline.prepare("A", 100, sample=0.05)


@needs_data
@pytest.mark.parametrize("protocol", ["A", "B"])
def test_prepare_no_group_crosses_fit_cal_val_and_scaler_is_fit_only(protocol, prep_a):
    p = prep_a if protocol == "A" else pipeline.prepare("B", 100, sample=0.05)
    g = {k: set(p.group[k].tolist()) for k in ("fit", "cal", "val")}
    assert not (g["fit"] & g["cal"]) and not (g["fit"] & g["val"]) and not (g["cal"] & g["val"])
    assert set(p.X) == {"fit", "cal", "val", "test"}
    assert p.X["fit"].min() >= 0 and p.X["fit"].max() <= 1 + 1e-6  # MinMax fitted on FIT itself
    assert set(np.unique(p.y["fit"])) == set(range(10))  # every class present in FIT
    assert not any("group" in n for n in p.feature_names)


@needs_data
def test_inner_split_on_real_duplicates_would_leak_without_groups(prep_a):
    # the 5% sample of the official train still has exact duplicate rows; group-aware parts keep them together
    p = prep_a
    all_g = np.concatenate([p.group[k] for k in ("fit", "cal", "val")])
    assert len(all_g) > len(np.unique(all_g))  # duplicates exist
    inner.assert_no_group_overlap(all_g, {k: np.where(np.isin(all_g, p.group[k]))[0] for k in ("fit", "cal", "val")})


@needs_data
def test_smote_nc_applied_to_fit_only(prep_a, monkeypatch):
    p = prep_a
    before = {k: p.X[k].copy() for k in p.X}
    seen = {}
    real = pipeline.smote_nc

    def spy(X_fit, y_fit, *a, **kw):
        seen["n_in"] = len(X_fit)
        seen["same_array"] = X_fit is p.X["fit"]
        out = real(X_fit, y_fit, *a, **kw)
        seen["n_out"] = len(out[0])
        return out

    monkeypatch.setattr(pipeline, "smote_nc", spy)
    P, info, _ = pipeline.fit_predict(p, "decision_tree", "multi-smote", seed=100)
    assert seen["same_array"] and seen["n_in"] == len(p.X["fit"]) and seen["n_out"] > seen["n_in"]
    assert info["n_fit_rows"] == seen["n_out"]
    for k in p.X:  # CAL / VAL / TEST matrices untouched, and outputs are for the original rows only
        assert np.array_equal(p.X[k], before[k])
    assert P["cal"].shape[0] == len(p.X["cal"]) and P["test"].shape[0] == len(p.X["test"])


@needs_data
def test_smote_nc_rows_are_valid_one_hot_and_originals_first(prep_a):
    p = prep_a
    Xr, yr = pipeline.smote_nc(p.X["fit"], p.y["fit"], p.cat_blocks, seed=1)
    n = len(p.X["fit"])
    assert np.array_equal(Xr[:n], p.X["fit"]) and np.array_equal(yr[:n], p.y["fit"])
    assert len(Xr) > n
    for s in p.cat_blocks:
        assert np.all(Xr[:, s].sum(axis=1) == 1)  # exactly one category per synthetic row
    assert Xr.min() >= 0 and Xr.max() <= 1 + 1e-6
    counts = np.bincount(yr, minlength=10)
    assert counts.min() > np.bincount(p.y["fit"], minlength=10).min()  # rare classes grew


def test_class_weights_mean_one_and_rare_class_heavier():
    y = np.array([0] * 90 + [1] * 9 + [2])
    for kind in ("sqrt", "balanced"):
        w = pipeline.class_weights(y, kind, n_classes=3)
        assert w.mean() == pytest.approx(1.0)
        assert w[y == 2][0] > w[y == 1][0] > w[y == 0][0]


def test_parse_variant_and_tune_params_deterministic():
    assert pipeline.parse_variant("multi-sqrt-tune3")["tune"] == 3
    assert pipeline.parse_variant("bin")["task"] == "bin"
    assert pipeline.parse_variant("multi-rk20d4")["rk"] == (20, 4)
    with pytest.raises(ValueError):
        pipeline.parse_variant("bogus")
    assert pipeline.tune_params("xgboost", 2) == pipeline.tune_params("xgboost", 2)
    assert pipeline.tune_params("xgboost", 2) != pipeline.tune_params("xgboost", 3)


# ------------------------------------------------------------------ run engine
def _run(root, *extra, env=None):
    cmd = [sys.executable, str(SCRIPT), "--stage", "dev", "--protocol", "A", "--seed", "100", "--sample", "0.05",
           "--results-root", str(root), "--n-jobs", "2", *extra]
    return subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **(env or {})})


@needs_data
def test_engine_resume_after_kill_matches_uninterrupted_run(tmp_path):
    args = ["--model", "decision_tree", "xgboost", "--variant", "multi", "bin"]
    ref_root, kill_root = tmp_path / "ref", tmp_path / "kill"
    ref = _run(ref_root, *args)
    assert ref.returncode == 0, ref.stderr
    preds = lambda r: r / "smoke" / "dev" / "preds"
    assert len(list(preds(ref_root).glob("*.npz"))) == 4 and len(list(preds(ref_root).glob("*.json"))) == 4

    # killed while writing the 1st npz: a temp file is left, no finished key exists
    dead = _run(kill_root, *args, env={"P1_TEST_KILL_BEFORE_RENAME": ".npz"})
    assert dead.returncode == 137
    assert list(preds(kill_root).glob(".tmp-*")) and not list(preds(kill_root).glob("*.json"))
    # relaunch: temp cleaned up, everything computed once
    ok = _run(kill_root, *args)
    assert ok.returncode == 0, ok.stderr
    assert not list(preds(kill_root).glob(".tmp-*"))
    assert len(list(preds(kill_root).glob("*.npz"))) == 4

    # killed after 1 finished key (during the 2nd): relaunch skips the finished key untouched
    third = tmp_path / "third"
    first = _run(third, "--model", "decision_tree", "--variant", "multi")
    assert first.returncode == 0
    done = preds(third) / "A_s100_decision_tree_multi.json"
    mtime = done.stat().st_mtime_ns
    dead = _run(third, *args, env={"P1_TEST_KILL_BEFORE_RENAME": ".npz"})
    assert dead.returncode == 137 and done.stat().st_mtime_ns == mtime
    resumed = _run(third, *args)
    assert "A_s100_decision_tree_multi" not in resumed.stdout and "3 fitted, 1 skipped" in resumed.stdout
    assert done.stat().st_mtime_ns == mtime

    for key in ("A_s100_decision_tree_multi", "A_s100_xgboost_multi", "A_s100_xgboost_bin", "A_s100_decision_tree_bin"):
        a = np.load(preds(ref_root) / f"{key}.npz")
        for root in (kill_root, third):
            b = np.load(preds(root) / f"{key}.npz")
            assert set(a.files) == set(b.files)
            for f in ("P_cal", "P_val", "P_test", "y_val", "idx_val", "group_test"):
                assert np.allclose(a[f], b[f], atol=1e-6), (key, f)
    meta = json.loads((preds(ref_root) / "A_s100_xgboost_multi.json").read_text())
    assert meta["versions"]["xgboost"] and meta["config_hash"] and "peak_rss_mb" in meta
    a = np.load(preds(ref_root) / "A_s100_xgboost_multi.npz")
    assert a["P_val"].shape[1] == 10 and np.allclose(a["P_val"].sum(1), 1, atol=1e-4)
    assert np.load(preds(ref_root) / "A_s100_xgboost_bin.npz")["P_val"].shape[1] == 2


def _load_engine():
    spec = importlib.util.spec_from_file_location("p1_fit", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    sys.modules["p1_fit"] = m
    spec.loader.exec_module(m)
    return m


def test_engine_seed_rules_and_frozen_guard(tmp_path, monkeypatch):
    eng = _load_engine()
    monkeypatch.setattr(eng, "RESULTS", tmp_path)  # the real FROZEN.json exists now; test the refusal path in isolation
    with pytest.raises(SystemExit):  # confirmatory seeds are 0-9 only
        eng.main(["--stage", "confirm", "--protocol", "A", "--seed", "100", "--results-root", str(tmp_path)])
    with pytest.raises(SystemExit):  # dev seeds must not be confirmatory seeds
        eng.main(["--stage", "dev", "--protocol", "A", "--seed", "0", "--results-root", str(tmp_path)])
    with pytest.raises(SystemExit) as e:  # no FROZEN.json: refuses to start
        eng.main(["--stage", "confirm", "--protocol", "A", "--seed", "0", "--results-root", str(tmp_path)])
    assert e.value.code != 0 and not (tmp_path / "confirm").exists()


def test_manifest_and_archive(tmp_path):
    eng = _load_engine()
    (tmp_path / "dev" / "preds").mkdir(parents=True)
    (tmp_path / "dev" / "preds" / "k.npz").write_bytes(b"abc")
    (tmp_path / "dev" / "preds" / "k.json").write_text(json.dumps({"script": "scripts/p1_fit.py", "commit": "x", "dirty": False}))
    (tmp_path / "smoke" / "dev").mkdir(parents=True)
    (tmp_path / "smoke" / "dev" / "ignored.npz").write_bytes(b"zzz")
    m = json.loads(eng.build_manifest(tmp_path).read_text())
    paths = {f["path"]: f for f in m["files"]}
    assert set(paths) == {"dev/preds/k.npz", "dev/preds/k.json"}
    assert paths["dev/preds/k.npz"]["sha256"] == eng.sha256_file(tmp_path / "dev/preds/k.npz")
    assert paths["dev/preds/k.npz"]["producer"]["commit"] == "x"
    tgz = eng.archive_stage("dev", tmp_path, tmp_path / "arch")
    assert tgz.exists() and tgz.with_name(tgz.name + ".sha256").read_text().split()[0] == eng.sha256_file(tgz)


@needs_data
def test_random_k_and_feature_set_variants_select_original_features(prep_a, tmp_path):
    p = prep_a
    var = pipeline.parse_variant("multi-rk10d3")
    cols = pipeline.select_columns(p, var, seed=100)
    again = pipeline.select_columns(p, var, seed=100)
    other = pipeline.select_columns(p, pipeline.parse_variant("multi-rk10d4"), seed=100)
    assert np.array_equal(cols, again) and not np.array_equal(cols, other)
    orig = {n.split("__", 1)[1] if n.startswith("num__") else n.split("_", 3)[2].split("_")[0] for n in np.array(p.feature_names)[cols]}
    assert len(orig) == 10
    P, info, _ = pipeline.fit_predict(p, "decision_tree", "multi-rk10d3", seed=100)
    assert info["n_features_used"] == len(cols) < len(p.feature_names)
    fs = tmp_path / "results" / "paper1" / "featuresets"
    fs.mkdir(parents=True)
    (fs / "ttl_only.json").write_text(json.dumps(["sttl", "dttl", "ct_state_ttl"]))
    sel = pipeline.select_columns(p, pipeline.parse_variant("bin-fs=ttl_only"), seed=100, root=tmp_path)
    assert sorted(np.array(p.feature_names)[sel]) == ["num__ct_state_ttl", "num__dttl", "num__sttl"]
