"""Tests de persistencia e integridad de artefactos."""

from __future__ import annotations

from pathlib import Path

import pytest
from sklearn.dummy import DummyClassifier

from machine_learning.common.artifacts import (
    ArtifactError,
    dependency_versions,
    load_artifact,
    save_artifact,
)


def _fitted() -> DummyClassifier:
    return DummyClassifier(strategy="most_frequent").fit([[0], [1]], ["a", "a"])


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    model_path, meta_path = tmp_path / "m.joblib", tmp_path / "m.json"
    meta = save_artifact(_fitted(), model_path, {"name": "demo", "version": "1"}, meta_path)
    assert len(meta["artifact"]["sha256"]) == 64
    assert "scikit-learn" in meta["dependencies"]
    model, loaded_meta = load_artifact(model_path, meta_path)
    assert model.predict([[5]])[0] == "a"
    assert loaded_meta["name"] == "demo"


def test_tampered_artifact_is_rejected(tmp_path: Path) -> None:
    model_path, meta_path = tmp_path / "m.joblib", tmp_path / "m.json"
    save_artifact(_fitted(), model_path, {"name": "demo"}, meta_path)
    model_path.write_bytes(model_path.read_bytes() + b"x")
    with pytest.raises(ArtifactError, match="model_hash_mismatch"):
        load_artifact(model_path, meta_path)


@pytest.mark.parametrize("missing", ["model", "metadata"])
def test_missing_files_raise_short_codes(tmp_path: Path, missing: str) -> None:
    model_path, meta_path = tmp_path / "m.joblib", tmp_path / "m.json"
    save_artifact(_fitted(), model_path, {"name": "demo"}, meta_path)
    (model_path if missing == "model" else meta_path).unlink()
    with pytest.raises(ArtifactError) as exc:
        load_artifact(model_path, meta_path)
    assert str(tmp_path) not in str(exc.value)


def test_dependency_versions_lists_python() -> None:
    assert "python" in dependency_versions()
