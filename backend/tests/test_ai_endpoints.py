"""Endpoints /api/v1/ai con predictores falsos (no dependen de artefactos reales)."""

from __future__ import annotations

import json

import pytest

from tests.ai_fakes import (
    VALID_ADAPTIVE,
    FakeAdaptivePredictor,
    FakeEducationalPredictor,
    client_with_registry,
    make_registry,
)

EDU_KEYS = {
    "text", "accepted", "abstention_reason", "intent", "command", "confidence",
    "explanation", "syntax", "example", "message", "candidates",
}
ADA_KEYS = {
    "predicted_attempts", "raw_prediction", "clipped", "model", "model_version",
    "features_used", "ignored_features", "trained_on_synthetic_data",
}
STATUS_KEYS = {"available", "status", "version", "algorithm", "trained_at", "error"}


# ---------------------------------------------------------------------------
# /status
# ---------------------------------------------------------------------------
def test_status_both_loaded() -> None:
    reg = make_registry(FakeEducationalPredictor(), FakeAdaptivePredictor())
    with client_with_registry(reg) as client:
        r = client.get("/api/v1/ai/status")
    assert r.status_code == 200
    models = r.json()["models"]
    assert set(models) == {"educational", "adaptive"}
    for m in models.values():
        assert set(m) == STATUS_KEYS
        assert m["available"] is True and m["status"] == "loaded" and m["error"] is None
    assert models["educational"]["version"] == "9.9.9-fake"
    assert models["educational"]["algorithm"] == "Fake TF-IDF + LR"
    assert models["adaptive"]["trained_at"] == "2026-12-01T00:00:00Z"


def test_status_one_missing_one_error(tmp_path) -> None:
    reg = make_registry(None, None, educational_error="metadata_not_found",
                        adaptive_error="model_hash_mismatch")
    with client_with_registry(reg) as client:
        r = client.get("/api/v1/ai/status")
    assert r.status_code == 200
    models = r.json()["models"]
    assert models["educational"] == {
        "available": False, "status": "not_found", "version": None, "algorithm": None,
        "trained_at": None, "error": "metadata_not_found",
    }
    assert models["adaptive"]["status"] == "error"
    assert models["adaptive"]["error"] == "model_hash_mismatch"
    text = r.text
    for forbidden in (str(tmp_path), "C:\\", "/", "\\\\", "Traceback"):
        for m in models.values():
            assert forbidden not in (m["error"] or "")
    assert str(tmp_path) not in text and "Traceback" not in text


# ---------------------------------------------------------------------------
# /educational/predict
# ---------------------------------------------------------------------------
@pytest.fixture
def edu_client():
    reg = make_registry(FakeEducationalPredictor(), FakeAdaptivePredictor())
    with client_with_registry(reg) as client:
        yield client


def test_educational_accepted_exact_shape(edu_client) -> None:
    r = edu_client.post("/api/v1/ai/educational/predict", json={"text": "Quiero crear una carpeta"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == EDU_KEYS
    assert body["accepted"] is True and body["command"] == "mkdir"
    assert body["text"] == "Quiero crear una carpeta"
    assert [set(c) for c in body["candidates"]] == [{"intent", "command", "probability"}] * 3


def test_educational_abstention_has_null_command(edu_client) -> None:
    r = edu_client.post("/api/v1/ai/educational/predict", json={"text": "algo raro"})
    assert r.status_code == 200
    body = r.json()
    assert body["accepted"] is False and body["command"] is None and body["intent"] is None
    assert body["abstention_reason"] == "low_confidence"


def test_educational_empty_text_is_200_empty_input(edu_client) -> None:
    r = edu_client.post("/api/v1/ai/educational/predict", json={"text": ""})
    assert r.status_code == 200
    assert r.json()["abstention_reason"] == "empty_input"
    assert r.json()["confidence"] is None


@pytest.mark.parametrize(
    "payload",
    [{"text": "a" * 501}, {"text": None}, {}, {"text": 123}, {"text": "hola", "extra": 1}],
)
def test_educational_invalid_payload_422(edu_client, payload) -> None:
    r = edu_client.post("/api/v1/ai/educational/predict", json=payload)
    assert r.status_code == 422


def test_educational_max_length_500_ok(edu_client) -> None:
    r = edu_client.post("/api/v1/ai/educational/predict", json={"text": "a" * 500})
    assert r.status_code == 200


def test_educational_model_missing_503() -> None:
    with client_with_registry(make_registry(None, FakeAdaptivePredictor())) as client:
        r = client.post("/api/v1/ai/educational/predict", json={"text": "hola"})
    assert r.status_code == 503
    detail = r.json()["detail"]
    assert "disponible" in detail and "/" not in detail and "\\" not in detail


def test_educational_internal_error_500_without_trace(caplog) -> None:
    secret = "C:\\secreto\\ruta\\modelo.joblib boom"
    reg = make_registry(FakeEducationalPredictor(fail=RuntimeError(secret)), None)
    with client_with_registry(reg) as client:
        r = client.post("/api/v1/ai/educational/predict", json={"text": "hola"})
    assert r.status_code == 500
    assert r.json() == {"detail": "Error interno al generar la prediccion."}
    assert "secreto" not in r.text and "Traceback" not in r.text
    assert secret in caplog.text  # el detalle si queda en el log del servidor


def test_educational_value_error_422() -> None:
    reg = make_registry(FakeEducationalPredictor(fail=ValueError("texto no valido")), None)
    with client_with_registry(reg) as client:
        r = client.post("/api/v1/ai/educational/predict", json={"text": "hola"})
    assert r.status_code == 422
    assert "texto no valido" in r.json()["detail"]


def test_educational_bad_predictor_output_500() -> None:
    class Broken(FakeEducationalPredictor):
        def predict(self, text):  # type: ignore[override]
            return {"text": text}

    with client_with_registry(make_registry(Broken(), None)) as client:
        r = client.post("/api/v1/ai/educational/predict", json={"text": "hola"})
    assert r.status_code == 500


# ---------------------------------------------------------------------------
# /adaptive/predict
# ---------------------------------------------------------------------------
def _ada_client(uses_ranking: bool = False, predictor=None):
    predictor = predictor or FakeAdaptivePredictor(uses_ranking=uses_ranking)
    return client_with_registry(make_registry(None, predictor)), predictor


def test_adaptive_valid_200() -> None:
    ctx, predictor = _ada_client()
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == ADA_KEYS
    assert 1 <= body["predicted_attempts"] <= 10
    assert body["ignored_features"] == ["ranking_percentile"]
    assert body["trained_on_synthetic_data"] is True
    assert predictor.calls[0] == VALID_ADAPTIVE


def test_adaptive_accepts_int_for_float_fields() -> None:
    ctx, _ = _ada_client()
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict",
                        json={**VALID_ADAPTIVE, "accuracy": 1, "average_time_seconds": 420})
    assert r.status_code == 200


@pytest.mark.parametrize(
    "override",
    [
        {"accuracy": 1.5},
        {"accuracy": -0.1},
        {"difficulty": 0},
        {"difficulty": 6},
        {"difficulty": 2.5},
        {"average_attempts": 0.5},
        {"average_attempts": 10.5},
        {"average_time_seconds": 10.0},
        {"average_time_seconds": 1801.0},
        {"missions_completed": -1},
        {"missions_completed": 41},
        {"progress_rate": 1.2},
        {"ranking_percentile": 1.1},
        {"current_streak": 13},  # > missions_completed (12)
        {"extra_field": 1},
        {"accuracy": "0.5"},
        {"accuracy": None},
    ],
)
def test_adaptive_invalid_422(override) -> None:
    ctx, predictor = _ada_client()
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json={**VALID_ADAPTIVE, **override})
    assert r.status_code == 422, r.text
    assert predictor.calls == []


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_adaptive_non_finite_422(token) -> None:
    raw = json.dumps(VALID_ADAPTIVE).replace('"accuracy": 0.78', f'"accuracy": {token}')
    assert token in raw
    ctx, predictor = _ada_client()
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", content=raw,
                        headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    errors = r.json()["detail"]
    assert errors[0]["loc"] == ["body", "accuracy"]
    assert predictor.calls == []


def test_adaptive_missing_required_field_422() -> None:
    payload = {k: v for k, v in VALID_ADAPTIVE.items() if k != "difficulty"}
    ctx, _ = _ada_client()
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=payload)
    assert r.status_code == 422


def test_adaptive_ranking_required_by_model_422() -> None:
    payload = {k: v for k, v in VALID_ADAPTIVE.items() if k != "ranking_percentile"}
    ctx, predictor = _ada_client(uses_ranking=True)
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=payload)
    assert r.status_code == 422
    assert "ranking_percentile" in r.json()["detail"]
    assert predictor.calls == []


def test_adaptive_ranking_optional_when_unused_200() -> None:
    payload = {k: v for k, v in VALID_ADAPTIVE.items() if k != "ranking_percentile"}
    ctx, predictor = _ada_client(uses_ranking=False)
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=payload)
    assert r.status_code == 200
    assert r.json()["ignored_features"] == []
    assert "ranking_percentile" not in predictor.calls[0]


def test_adaptive_ranking_used_and_present_200() -> None:
    ctx, _ = _ada_client(uses_ranking=True)
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE)
    assert r.status_code == 200
    assert "ranking_percentile" in r.json()["features_used"]


def test_adaptive_model_missing_503() -> None:
    with client_with_registry(make_registry(FakeEducationalPredictor(), None)) as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE)
    assert r.status_code == 503
    assert "adaptativo" in r.json()["detail"]


def test_adaptive_predictor_value_error_422_and_internal_500() -> None:
    ctx, _ = _ada_client(predictor=FakeAdaptivePredictor(fail=ValueError("feature no finita")))
    with ctx as client:
        assert client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE).status_code == 422
    ctx, _ = _ada_client(predictor=FakeAdaptivePredictor(fail=KeyError("x")))
    with ctx as client:
        r = client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE)
    assert r.status_code == 500
    assert r.json() == {"detail": "Error interno al generar la prediccion."}


# ---------------------------------------------------------------------------
# OpenAPI
# ---------------------------------------------------------------------------
def test_openapi_lists_ai_endpoints() -> None:
    with client_with_registry(make_registry()) as client:
        paths = client.get("/openapi.json").json()["paths"]
    for path in ("/api/v1/ai/status", "/api/v1/ai/educational/predict",
                 "/api/v1/ai/adaptive/predict", "/api/v1/ai/metrics", "/api/v1/health"):
        assert path in paths
