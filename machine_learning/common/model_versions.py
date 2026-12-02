"""Versionado de modelos (Fase 3.1).

Estructura:

    trained_models/
    ├── educational_pipeline.joblib, educational_metadata.json   <- ACTIVO (lo carga el backend)
    ├── adaptive_model.joblib, adaptive_metadata.json            <- ACTIVO
    └── versions/<engine>/<version>/<mismos nombres de archivo>  <- todas las versiones
    reports/
    ├── <engine>_training_report.{json,md}                        <- reporte de la versión ACTIVA
    └── versions/<engine>/<version>/<engine>_*_report.{json,md}   <- reportes de cada versión

El entrenamiento escribe SIEMPRE en ``versions/<engine>/<version>/``. Activar una
versión es un paso explícito (``promote``): verifica el SHA-256 y copia sus archivos a
la raíz de ``trained_models/`` y sus reportes a la raíz de ``reports/``. Así el backend
no cambia (sigue cargando los nombres fijos de docs/CONTRACT_PHASE3.md) y siempre se
puede volver a una versión anterior:

    python -m machine_learning.manage_models list
    python -m machine_learning.manage_models promote --engine educational --version 1.0.0
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from machine_learning.common.artifacts import ArtifactError, load_metadata, sha256_file
from machine_learning.common.paths import REPORTS_DIR, TRAINED_MODELS_DIR

VERSIONS_DIRNAME = "versions"
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


@dataclass(frozen=True)
class EngineFiles:
    model: str
    metadata: str
    report_prefix: str  # p. ej. "educational" -> educational_*_report.{json,md}


ENGINES: dict[str, EngineFiles] = {
    "educational": EngineFiles("educational_pipeline.joblib", "educational_metadata.json", "educational"),
    "adaptive": EngineFiles("adaptive_model.joblib", "adaptive_metadata.json", "adaptive"),
}


def _check(engine: str, version: str | None = None) -> EngineFiles:
    if engine not in ENGINES:
        raise ValueError(f"motor desconocido: {engine!r}")
    if version is not None and not _VERSION_RE.match(version):
        raise ValueError(f"versión inválida: {version!r} (formato X.Y.Z)")
    return ENGINES[engine]


def version_dir(engine: str, version: str, models_dir: Path = TRAINED_MODELS_DIR) -> Path:
    _check(engine, version)
    return models_dir / VERSIONS_DIRNAME / engine / version


def report_dir(engine: str, version: str, reports_dir: Path = REPORTS_DIR) -> Path:
    _check(engine, version)
    return reports_dir / VERSIONS_DIRNAME / engine / version


def model_paths(engine: str, version: str, models_dir: Path = TRAINED_MODELS_DIR) -> tuple[Path, Path]:
    """(ruta del .joblib, ruta del metadata.json) de una versión archivada."""
    files = _check(engine, version)
    d = version_dir(engine, version, models_dir)
    return d / files.model, d / files.metadata


def active_paths(engine: str, models_dir: Path = TRAINED_MODELS_DIR) -> tuple[Path, Path]:
    files = _check(engine)
    return models_dir / files.model, models_dir / files.metadata


def _version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def list_versions(engine: str, models_dir: Path = TRAINED_MODELS_DIR) -> list[str]:
    _check(engine)
    base = models_dir / VERSIONS_DIRNAME / engine
    if not base.is_dir():
        return []
    found = [p.name for p in base.iterdir() if p.is_dir() and _VERSION_RE.match(p.name)]
    return sorted(found, key=_version_key)


def active_version(engine: str, models_dir: Path = TRAINED_MODELS_DIR) -> str | None:
    _, meta = active_paths(engine, models_dir)
    try:
        return str(load_metadata(meta).get("version"))
    except ArtifactError:
        return None


def verify_version(engine: str, version: str, models_dir: Path = TRAINED_MODELS_DIR) -> dict:
    """Comprueba que la versión archivada existe y que su SHA-256 coincide."""
    model, meta = model_paths(engine, version, models_dir)
    metadata = load_metadata(meta)
    if not model.is_file():
        raise ArtifactError("model_not_found")
    if sha256_file(model) != metadata["artifact"].get("sha256"):
        raise ArtifactError("model_hash_mismatch")
    if str(metadata.get("version")) != version:
        raise ArtifactError("metadata_invalid")
    return metadata


def promote(
    engine: str,
    version: str,
    models_dir: Path = TRAINED_MODELS_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict:
    """Activa una versión archivada: copia artefacto, metadatos y reportes a la raíz."""
    files = _check(engine, version)
    verify_version(engine, version, models_dir)
    model, meta = model_paths(engine, version, models_dir)
    active_model, active_meta = active_paths(engine, models_dir)
    shutil.copy2(model, active_model)
    shutil.copy2(meta, active_meta)
    copied_reports: list[str] = []
    rdir = report_dir(engine, version, reports_dir)
    if rdir.is_dir():
        for rp in sorted(rdir.glob(f"{files.report_prefix}_*_report.*")):
            shutil.copy2(rp, reports_dir / rp.name)
            copied_reports.append(rp.name)
    if sha256_file(active_model) != sha256_file(model):  # pragma: no cover - defensivo
        raise ArtifactError("model_hash_mismatch")
    return {"engine": engine, "version": version, "reports": copied_reports}
