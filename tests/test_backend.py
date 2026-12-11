import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

pytest.importorskip("flask")
pytest.importorskip("flask_cors")

import app as backend_app  # noqa: E402
from scoring import LightModel  # noqa: E402

GOLDEN = json.loads((BACKEND / "model" / "golden.json").read_text())["rows"]
MODEL = LightModel.load(BACKEND / "model" / "light_model.json")


@pytest.fixture()
def client():
    return backend_app.app.test_client()


def test_python_scorer_matches_golden_outputs():
    worst = max(abs(MODEL.predict(r["flow"]) - r["proba"]) for r in GOLDEN)
    assert len(GOLDEN) >= 150
    assert worst < 1e-5, worst


def test_contributions_sum_to_margin():
    for r in GOLDEN[:25]:
        bias, contrib = MODEL.contributions(r["flow"])
        margin = MODEL.margin(MODEL.vector(r["flow"]))
        assert abs(bias + sum(contrib.values()) - margin) < 1e-4


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"] == "ok" and body["heavy_available"] is False


def test_predict_single_matches_golden(client):
    row = GOLDEN[0]
    r = client.post("/predict", json=row["flow"])
    assert r.status_code == 200
    body = r.get_json()
    assert abs(body["probability"] - row["proba"]) < 1e-5
    assert body["label"] in ("Attack", "Normal") and len(body["top_contributions"]) == 5


def test_predict_batch(client):
    r = client.post("/predict", json={"flows": [g["flow"] for g in GOLDEN[:10]]})
    assert r.status_code == 200 and len(r.get_json()["results"]) == 10


def test_predict_rejects_missing_and_bad_fields(client):
    flow = dict(GOLDEN[0]["flow"])
    del flow["sttl"]
    flow["dur"] = -1
    flow["sbytes"] = "abc"
    flow["proto"] = ""
    r = client.post("/predict", json=flow)
    assert r.status_code == 400
    fields = r.get_json()["fields"]
    assert fields["sttl"] == "required" and fields["dur"] == "must be >= 0"
    assert "sbytes" in fields and "proto" in fields


def test_predict_rejects_nan_bool_and_non_json(client):
    flow = dict(GOLDEN[0]["flow"])
    flow["rate"] = True
    assert client.post("/predict", json=flow).status_code == 400
    assert client.post("/predict", data="not json", content_type="application/json").status_code == 400
    assert client.post("/predict", json={"flows": []}).status_code == 400
    assert client.post("/predict", json={"flows": [GOLDEN[0]["flow"]] * 501}).status_code == 400


def test_unknown_category_is_accepted_with_warning(client):
    flow = dict(GOLDEN[0]["flow"])
    flow["proto"] = "made-up-protocol"
    r = client.post("/predict", json=flow)
    assert r.status_code == 200 and r.get_json()["warnings"]


def test_probe_returns_one_result_per_value(client):
    r = client.post("/probe", json={"flow": GOLDEN[0]["flow"], "feature": "sttl", "values": [0, 62, 254]})
    assert r.status_code == 200
    res = r.get_json()["results"]
    assert [x["value"] for x in res] == [0, 62, 254]
    assert all(0 <= x["probability"] <= 1 for x in res)
    assert client.post("/probe", json={"flow": GOLDEN[0]["flow"], "feature": "nope", "values": [1]}).status_code == 400


def test_heavy_engine_is_503_without_weights(client):
    r = client.post("/predict?engine=heavy", json=GOLDEN[0]["flow"])
    assert r.status_code == 503
    assert client.post("/predict?engine=weird", json=GOLDEN[0]["flow"]).status_code == 400


def test_cors_allows_the_site_origin_only(client):
    ok = client.get("/health", headers={"Origin": "https://se-muhammad-shamoil.github.io"})
    assert ok.headers.get("Access-Control-Allow-Origin") == "https://se-muhammad-shamoil.github.io"
    bad = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in bad.headers


def test_unknown_route_and_oversized_payload(client):
    assert client.get("/nope").status_code == 404
    big = client.post("/predict", data="x" * (2 * 1024 * 1024), content_type="application/json")
    assert big.status_code == 413


def test_every_model_column_maps_to_a_raw_feature():
    allowed = set(MODEL.numeric) | set(MODEL.categorical)
    assert set(MODEL.origin) <= allowed and len(MODEL.origin) == len(MODEL.feature_names)
