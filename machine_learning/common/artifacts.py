"""Persistencia de modelos con joblib + metadatos e integridad (Fase 3).

Cada artefacto se guarda como ``<nombre>.joblib`` junto a ``<metadata>.json``. Los
metadatos registran el SHA-256 del archivo joblib; ``load_artifact`` lo verifica
antes de deserializar. joblib usa pickle: **solo deben cargarse artefactos locales
generados por los scripts de entrenamiento de este repositorio**.
"""

from __future__ import annotations

import hashlib
import json
import platform
from datetime import UTC, datetime
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

import joblib

from machine_learning.common.reporting import _to_builtin

TRACKED_PACKAGES = ("scikit-learn", "pandas", "numpy", "joblib", "scipy")


class ArtifactError(RuntimeError):
    """El artefacto no existe, no coincide con sus metadatos o no se puede cargar."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dependency_versions() -> dict[str, str]:
    versions = {"python": platform.python_version()}
    for pkg in TRACKED_PACKAGES:
        try:
            versions[pkg] = importlib_metadata.version(pkg)
        except importlib_metadata.PackageNotFoundError:  # pragma: no cover
            versions[pkg] = "not-installed"
    return versions


def dataset_fingerprint(*paths: Path) -> dict[str, str]:
    """Hash SHA-256 de cada dataset usado (nombre de archivo -> hash)."""
    return {p.name if p.parent.name != "processed" else f"processed/{p.name}": sha256_file(p) for p in paths}


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def save_artifact(model: Any, model_path: Path, metadata: dict[str, Any], metadata_path: Path) -> dict[str, Any]:
    """Guarda el modelo y sus metadatos; añade ``artifact`` (archivo + sha256)."""
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path, compress=3)
    full = dict(metadata)
    full["artifact"] = {"file": model_path.name, "sha256": sha256_file(model_path)}
    full.setdefault("dependencies", dependency_versions())
    metadata_path.write_text(
        json.dumps(_to_builtin(full), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return full


def load_metadata(metadata_path: Path) -> dict[str, Any]:
    if not metadata_path.is_file():
        raise ArtifactError("metadata_not_found")
    try:
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtifactError("metadata_invalid") from exc
    if not isinstance(data, dict) or "artifact" not in data:
        raise ArtifactError("metadata_invalid")
    return data


def load_artifact(model_path: Path, metadata_path: Path) -> tuple[Any, dict[str, Any]]:
    """Carga un artefacto verificando que su SHA-256 coincide con los metadatos.

    Lanza ``ArtifactError`` con un código corto (sin rutas) si algo falla.
    """
    meta = load_metadata(metadata_path)
    if not model_path.is_file():
        raise ArtifactError("model_not_found")
    expected = meta.get("artifact", {}).get("sha256")
    if not expected or sha256_file(model_path) != expected:
        raise ArtifactError("model_hash_mismatch")
    try:
        model = joblib.load(model_path)
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de deserialización
        raise ArtifactError("model_load_failed") from exc
    return model, meta
