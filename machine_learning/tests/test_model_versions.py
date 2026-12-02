"""Versionado de modelos (Fase 3.1) y regresión de la versión 1.0.0."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from machine_learning.common.artifacts import ArtifactError, save_artifact, sha256_file
from machine_learning.common.model_versions import (
    active_version,
    list_versions,
    model_paths,
    promote,
    report_dir,
    verify_version,
)
from machine_learning.common.paths import ML_ROOT, TRAINED_MODELS_DIR

FIXTURE = Path(__file__).parent / "fixtures" / "v1_reference_predictions.json"


def _make_version(models: Path, reports: Path, engine: str, version: str, payload: object) -> None:
    mp, md = model_paths(engine, version, models)
    save_artifact(payload, mp, {"version": version, "model": engine}, md)
    rd = report_dir(engine, version, reports)
    rd.mkdir(parents=True, exist_ok=True)
    (rd / f"{engine}_training_report.json").write_text(json.dumps({"summary": {"v": version}}), encoding="utf-8")


def test_promote_and_rollback(tmp_path: Path) -> None:
    models, reports = tmp_path / "m", tmp_path / "r"
    _make_version(models, reports, "adaptive", "1.0.0", {"a": 1})
    _make_version(models, reports, "adaptive", "2.0.0", {"a": 2})
    assert list_versions("adaptive", models) == ["1.0.0", "2.0.0"]
    assert active_version("adaptive", models) is None

    promote("adaptive", "2.0.0", models, reports)
    assert active_version("adaptive", models) == "2.0.0"
    assert json.loads((reports / "adaptive_training_report.json").read_text())["summary"]["v"] == "2.0.0"

    promote("adaptive", "1.0.0", models, reports)  # recuperar la versión anterior
    assert active_version("adaptive", models) == "1.0.0"
    assert json.loads((reports / "adaptive_training_report.json").read_text())["summary"]["v"] == "1.0.0"


def test_promote_rejects_tampered_artifact(tmp_path: Path) -> None:
    models, reports = tmp_path / "m", tmp_path / "r"
    _make_version(models, reports, "educational", "1.0.0", [1, 2, 3])
    mp, _ = model_paths("educational", "1.0.0", models)
    mp.write_bytes(mp.read_bytes() + b"x")
    with pytest.raises(ArtifactError, match="model_hash_mismatch"):
        promote("educational", "1.0.0", models, reports)
    assert active_version("educational", models) is None


def test_invalid_engine_or_version() -> None:
    with pytest.raises(ValueError):
        model_paths("otro", "1.0.0")
    with pytest.raises(ValueError):
        model_paths("adaptive", "../1.0.0")


V1_DIR = TRAINED_MODELS_DIR / "versions"
needs_v1 = pytest.mark.skipif(
    not (V1_DIR / "educational" / "1.0.0").is_dir() or not (V1_DIR / "adaptive" / "1.0.0").is_dir(),
    reason="artefactos v1 no disponibles (están ignorados por Git)",
)


@needs_v1
def test_v1_archived_artifacts_verify() -> None:
    for engine in ("educational", "adaptive"):
        meta = verify_version(engine, "1.0.0")
        assert meta["version"] == "1.0.0"
        mp, _ = model_paths(engine, "1.0.0")
        assert sha256_file(mp) == meta["artifact"]["sha256"]


@needs_v1
def test_v1_predictions_unchanged() -> None:
    """La versión 1.0.0 archivada sigue cargando y prediciendo exactamente igual."""
    from machine_learning.adaptive_model.inference import AdaptivePredictor
    from machine_learning.educational_model.inference import EducationalPredictor

    ref = json.loads(FIXTURE.read_text(encoding="utf-8"))
    mp, md = model_paths("educational", "1.0.0")
    edu = EducationalPredictor.from_files(model_path=mp, metadata_path=md)
    for row in ref["educational"]:
        r = edu.predict(row["text"])
        assert r["intent"] == row["intent"]
        assert r["accepted"] == row["accepted"]
        if row["confidence"] is not None:
            assert r["confidence"] == pytest.approx(row["confidence"], abs=1e-6)

    mp, md = model_paths("adaptive", "1.0.0")
    ada = AdaptivePredictor.from_files(model_path=mp, metadata_path=md)
    test = pd.read_csv(ML_ROOT / "adaptive_model" / "data" / "v1" / "processed" / "test.csv")
    preds = [ada.predict(r)["raw_prediction"] for r in test[ada.feature_names].to_dict("records")]
    assert preds == pytest.approx(ref["adaptive_raw_predictions"], abs=1e-6)
