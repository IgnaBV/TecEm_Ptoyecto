"""Carga de modelos en el lifespan, metricas, ausencia de entrenamiento e integracion real."""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.main import create_app
from app.services.ai import registry as registry_module
from app.services.ai.registry import load_registry
from tests.ai_fakes import (
    VALID_ADAPTIVE,
    FakeAdaptivePredictor,
    FakeEducationalPredictor,
    client_with_registry,
    make_registry,
)

REAL_MODELS_DIR = (BACKEND_DIR / ".." / "machine_learning" / "trained_models").resolve()


def _inference_modules_present() -> bool:
    try:
        return all(
            importlib.util.find_spec(m) is not None
            for m in ("machine_learning.educational_model.inference",
                      "machine_learning.adaptive_model.inference")
        )
    except ModuleNotFoundError:
        return False


def _real_model_available(model_file: str, metadata_file: str) -> bool:
    return (
        _inference_modules_present()
        and (REAL_MODELS_DIR / model_file).is_file()
        and (REAL_MODELS_DIR / metadata_file).is_file()
    )


REAL_EDUCATIONAL = _real_model_available("educational_pipeline.joblib", "educational_metadata.json")
REAL_ADAPTIVE = _real_model_available("adaptive_model.joblib", "adaptive_metadata.json")


@pytest.fixture
def ai_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., None]]:
    def apply(**env: object) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, str(value))
        get_settings.cache_clear()

    yield apply
    get_settings.cache_clear()


def _settings(**kwargs: object) -> Settings:
    return Settings(**kwargs)  # type: ignore[arg-type]


def _assert_short_code(code: str | None, tmp_path: Path) -> None:
    assert code is not None and len(code) <= 64
    assert str(tmp_path) not in code and "C:\\" not in code
    assert "/" not in code and "\\" not in code and " " not in code


# ---------------------------------------------------------------------------
# Arranque y registro
# ---------------------------------------------------------------------------
def test_startup_without_models(ai_env, tmp_path: Path) -> None:
    empty = tmp_path / "models"
    empty.mkdir()
    ai_env(ML_MODELS_DIR=empty)
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/health").status_code == 200
        r = client.get("/api/v1/ai/status")
        assert r.status_code == 200
        models = r.json()["models"]
        assert client.post("/api/v1/ai/educational/predict", json={"text": "hola"}).status_code == 503
        assert client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE).status_code == 503
    for m in models.values():
        assert m["available"] is False
        if _inference_modules_present():
            assert m["status"] == "not_found"
            assert m["error"] in {"metadata_not_found", "model_not_found"}
        else:  # los otros agentes aun no han creado inference.py
            assert m["status"] == "error" and m["error"] == "inference_module_unavailable"
        _assert_short_code(m["error"], tmp_path)
    assert str(tmp_path) not in r.text


def test_registry_not_found_with_injected_classes(tmp_path: Path) -> None:
    from machine_learning.common.artifacts import load_artifact

    class FromFiles:
        @classmethod
        def from_files(cls, model_path, metadata_path):
            load_artifact(model_path, metadata_path)
            return FakeEducationalPredictor()

    reg = load_registry(_settings(ML_MODELS_DIR=str(tmp_path)),
                        educational_cls=FromFiles, adaptive_cls=FromFiles)
    assert reg.educational.status == "not_found"
    assert reg.educational.error == "metadata_not_found"


def test_corrupt_metadata_gives_error_state(tmp_path: Path, caplog) -> None:
    from machine_learning.common.artifacts import load_artifact

    class RealLike:
        @classmethod
        def from_files(cls, model_path, metadata_path):
            load_artifact(model_path, metadata_path)
            return FakeEducationalPredictor()

    (tmp_path / "educational_metadata.json").write_text("{ esto no es json", encoding="utf-8")
    (tmp_path / "adaptive_metadata.json").write_text(json.dumps({"artifact": {"sha256": "x"}}),
                                                      encoding="utf-8")
    (tmp_path / "adaptive_model.joblib").write_bytes(b"no es un joblib")
    reg = load_registry(_settings(ML_MODELS_DIR=str(tmp_path)),
                        educational_cls=RealLike, adaptive_cls=RealLike)
    assert reg.educational.status == "error" and reg.educational.error == "metadata_invalid"
    assert reg.adaptive.status == "error" and reg.adaptive.error == "model_hash_mismatch"
    for state in (reg.educational, reg.adaptive):
        _assert_short_code(state.error, tmp_path)
        assert state.predictor is None and not state.available


@pytest.mark.skipif(not _inference_modules_present(), reason="inference.py aun no existe")
def test_corrupt_metadata_with_real_predictor_classes(tmp_path: Path) -> None:
    (tmp_path / "educational_metadata.json").write_text("{ corrupto", encoding="utf-8")
    (tmp_path / "adaptive_metadata.json").write_text("[]", encoding="utf-8")
    reg = load_registry(_settings(ML_MODELS_DIR=str(tmp_path)))
    for state in (reg.educational, reg.adaptive):
        assert state.status == "error"
        _assert_short_code(state.error, tmp_path)


def test_unexpected_exception_is_generic_code(tmp_path: Path) -> None:
    class Boom:
        @classmethod
        def from_files(cls, model_path, metadata_path):
            raise RuntimeError(f"fallo leyendo {model_path}")

    reg = load_registry(_settings(ML_MODELS_DIR=str(tmp_path)),
                        educational_cls=Boom, adaptive_cls=Boom)
    assert reg.educational.status == "error" and reg.educational.error == "load_failed"
    _assert_short_code(reg.adaptive.error, tmp_path)


def test_ml_package_unavailable(monkeypatch: pytest.MonkeyPatch, ai_env, tmp_path: Path) -> None:
    def fail(module: str, attr: str):
        raise ModuleNotFoundError("No module named 'machine_learning'")

    monkeypatch.setattr(registry_module, "_import_attr", fail)
    ai_env(ML_MODELS_DIR=tmp_path)
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/health").status_code == 200
        models = client.get("/api/v1/ai/status").json()["models"]
    for m in models.values():
        assert m["status"] == "error" and m["error"] == "ml_package_unavailable"


def test_models_disabled(ai_env) -> None:
    ai_env(AI_MODELS_ENABLED="false")
    with TestClient(create_app()) as client:
        models = client.get("/api/v1/ai/status").json()["models"]
    assert models["educational"]["error"] == "models_disabled"


def test_injected_classes_loaded(tmp_path: Path) -> None:
    class Adaptive:
        @classmethod
        def from_files(cls, model_path, metadata_path):
            assert model_path == tmp_path.resolve() / "adaptive_model.joblib"
            assert metadata_path == tmp_path.resolve() / "adaptive_metadata.json"
            return FakeAdaptivePredictor()

    reg = load_registry(_settings(ML_MODELS_DIR=str(tmp_path)),
                        educational_cls=FakeEducationalPredictor, adaptive_cls=Adaptive)
    assert reg.educational.available and reg.adaptive.available
    assert reg.adaptive.version == "1.0.0-fake" and reg.adaptive.algorithm == "Fake GBR"


def test_default_paths_resolve_from_backend() -> None:
    s = _settings(ML_MODELS_DIR="../machine_learning/trained_models",
                  ML_REPORTS_DIR="../machine_learning/reports", ML_PACKAGE_ROOT="..")
    assert s.ml_models_path == REAL_MODELS_DIR
    assert s.ml_reports_path == (BACKEND_DIR.parent / "machine_learning" / "reports").resolve()
    assert s.ml_package_root_path == BACKEND_DIR.parent.resolve()


def test_ml_path_helper_is_idempotent(tmp_path: Path) -> None:
    import sys

    from app.services.ai.ml_path import ensure_ml_package_importable

    before = len(sys.path)
    try:
        ensure_ml_package_importable(tmp_path)
        ensure_ml_package_importable(tmp_path)
        assert sum(1 for p in sys.path if Path(p).resolve() == tmp_path.resolve()) == 1
        assert len(sys.path) == before + 1
    finally:
        sys.path[:] = [p for p in sys.path if p != str(tmp_path.resolve())]


# ---------------------------------------------------------------------------
# /metrics
# ---------------------------------------------------------------------------
def test_metrics_with_reports(ai_env, tmp_path: Path) -> None:
    edu = {"summary": {"model": "lr", "macro_f1_cv": 0.9}, "folds": [1, 2]}
    ada = {"summary": {"model": "gbr", "mae_test": 1.1}, "bad": float("nan")}
    (tmp_path / "educational_training_report.json").write_text(json.dumps(edu), encoding="utf-8")
    (tmp_path / "adaptive_training_report.json").write_text(json.dumps(ada), encoding="utf-8")
    ai_env(ML_REPORTS_DIR=tmp_path)
    with TestClient(create_app()) as client:
        r = client.get("/api/v1/ai/metrics")
    assert r.status_code == 200
    body = r.json()
    assert body["educational"] == {"available": True, "report": edu}
    assert body["adaptive"]["available"] is True
    assert body["adaptive"]["report"]["summary"] == ada["summary"]
    assert body["adaptive"]["report"]["bad"] is None


def test_metrics_without_reports(ai_env, tmp_path: Path) -> None:
    (tmp_path / "adaptive_training_report.json").write_text("{ roto", encoding="utf-8")
    ai_env(ML_REPORTS_DIR=tmp_path)
    with TestClient(create_app()) as client:
        r = client.get("/api/v1/ai/metrics")
    assert r.status_code == 200
    assert r.json() == {
        "educational": {"available": False, "report": None},
        "adaptive": {"available": False, "report": None},
    }


# ---------------------------------------------------------------------------
# Sin entrenamiento
# ---------------------------------------------------------------------------
@pytest.fixture
def forbid_fit(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    calls: list[str] = []

    def make(name: str):
        def _forbidden(*args, **kwargs):
            calls.append(name)
            raise AssertionError(f"{name} no debe llamarse en la API")
        return _forbidden

    for cls in (Pipeline, LogisticRegression, GradientBoostingRegressor, TfidfVectorizer):
        for method in ("fit", "fit_transform", "partial_fit"):
            if hasattr(cls, method):
                monkeypatch.setattr(cls, method, make(f"{cls.__name__}.{method}"))
    return calls


def _hit_all_endpoints(client: TestClient) -> list[int]:
    return [
        client.get("/api/v1/ai/status").status_code,
        client.post("/api/v1/ai/educational/predict", json={"text": "Quiero crear una carpeta"}).status_code,
        client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE).status_code,
        client.get("/api/v1/ai/metrics").status_code,
    ]


def test_no_training_with_fakes(forbid_fit) -> None:
    reg = make_registry(FakeEducationalPredictor(), FakeAdaptivePredictor())
    with client_with_registry(reg) as client:
        assert _hit_all_endpoints(client) == [200, 200, 200, 200]
    assert forbid_fit == []


def test_no_training_with_real_lifespan(forbid_fit, ai_env) -> None:
    """Lifespan con los directorios reales: carga (si existen) y predice sin fit."""
    ai_env(ML_MODELS_DIR=REAL_MODELS_DIR,
           ML_REPORTS_DIR=(BACKEND_DIR / ".." / "machine_learning" / "reports").resolve())
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        codes = _hit_all_endpoints(client)
    assert forbid_fit == []
    assert codes == [200, 200 if REAL_EDUCATIONAL else 503, 200 if REAL_ADAPTIVE else 503, 200]


# ---------------------------------------------------------------------------
# Integracion real (solo si existen los artefactos)
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not REAL_EDUCATIONAL, reason="artefacto educativo real aun no disponible")
def test_real_educational_integration(ai_env) -> None:
    ai_env(ML_MODELS_DIR=REAL_MODELS_DIR)
    with TestClient(create_app()) as client:
        status = client.get("/api/v1/ai/status").json()["models"]["educational"]
        assert status["status"] == "loaded" and status["available"] is True, status
        assert status["version"] and status["error"] is None

        r = client.post("/api/v1/ai/educational/predict", json={"text": "Quiero crear una carpeta"})
        assert r.status_code == 200
        edu = r.json()
        assert edu["text"] == "Quiero crear una carpeta"
        assert isinstance(edu["accepted"], bool)
        assert 1 <= len(edu["candidates"]) <= 3
        probs = [c["probability"] for c in edu["candidates"]]
        assert probs == sorted(probs, reverse=True)
        assert all(0.0 <= p <= 1.0 for p in probs)
        if edu["accepted"]:
            assert edu["command"] and 0.0 <= edu["confidence"] <= 1.0
            assert edu["abstention_reason"] is None
        else:
            assert edu["command"] is None and edu["abstention_reason"]

        r = client.post("/api/v1/ai/educational/predict", json={"text": ""})
        assert r.status_code == 200 and r.json()["abstention_reason"] == "empty_input"


@pytest.mark.skipif(not REAL_ADAPTIVE, reason="artefacto adaptativo real aun no disponible")
def test_real_adaptive_integration(ai_env) -> None:
    ai_env(ML_MODELS_DIR=REAL_MODELS_DIR)
    with TestClient(create_app()) as client:
        status = client.get("/api/v1/ai/status").json()["models"]["adaptive"]
        assert status["status"] == "loaded" and status["available"] is True, status

        r = client.post("/api/v1/ai/adaptive/predict", json=VALID_ADAPTIVE)
        assert r.status_code == 200
        ada = r.json()
        assert 1.0 <= ada["predicted_attempts"] <= 10.0
        assert ada["clipped"] == (ada["predicted_attempts"] != ada["raw_prediction"])
        assert ada["trained_on_synthetic_data"] is True
        assert set(ada["features_used"]) | set(ada["ignored_features"]) == set(VALID_ADAPTIVE)
