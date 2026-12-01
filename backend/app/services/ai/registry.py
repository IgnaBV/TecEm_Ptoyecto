"""Registro de modelos de IA cargados en el arranque (lifespan).

- Carga los dos predictores UNA vez con ``EducationalPredictor.from_files`` y
  ``AdaptivePredictor.from_files`` (docs/CONTRACT_PHASE3.md §3). Nunca carga el
  joblib por su cuenta ni llama a ``fit``: cero entrenamiento.
- Si algo falla, guarda un estado por modelo (``loaded``/``not_found``/``error``)
  con un codigo corto SIN rutas ni trazas. El detalle tecnico va solo al log.
- La app arranca siempre, aunque falten los artefactos o no se pueda importar
  ``machine_learning`` (codigo ``ml_package_unavailable``).
"""

from __future__ import annotations

import importlib
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from fastapi import Request

from app.core.config import Settings
from app.services.ai.ml_path import ensure_ml_package_importable

logger = logging.getLogger("rootquest.ai")

ModelStatus = Literal["loaded", "not_found", "error"]

# Nombres de archivo de docs/CONTRACT_PHASE3.md §2 (dentro de ML_MODELS_DIR).
EDUCATIONAL_MODEL_FILENAME = "educational_pipeline.joblib"
EDUCATIONAL_METADATA_FILENAME = "educational_metadata.json"
ADAPTIVE_MODEL_FILENAME = "adaptive_model.joblib"
ADAPTIVE_METADATA_FILENAME = "adaptive_metadata.json"

NOT_FOUND_CODES = frozenset({"metadata_not_found", "model_not_found"})
_SHORT_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

ERR_ML_PACKAGE = "ml_package_unavailable"
ERR_INFERENCE_MODULE = "inference_module_unavailable"
ERR_DISABLED = "models_disabled"
ERR_NOT_INITIALIZED = "not_initialized"
ERR_ARTIFACT = "artifact_error"
ERR_LOAD_FAILED = "load_failed"


@dataclass
class ModelState:
    """Estado de un modelo en el registro."""

    name: str
    status: ModelStatus
    predictor: Any | None = None
    version: str | None = None
    algorithm: str | None = None
    trained_at: str | None = None
    error: str | None = None

    @property
    def available(self) -> bool:
        return self.status == "loaded" and self.predictor is not None

    @classmethod
    def loaded(cls, name: str, predictor: Any) -> ModelState:
        metadata = getattr(predictor, "metadata", None)
        metadata = metadata if isinstance(metadata, dict) else {}
        version = getattr(predictor, "version", None) or metadata.get("version")
        return cls(
            name=name,
            status="loaded",
            predictor=predictor,
            version=_opt_str(version),
            algorithm=_opt_str(metadata.get("algorithm")),
            trained_at=_opt_str(metadata.get("trained_at")),
        )

    @classmethod
    def failed(cls, name: str, code: str) -> ModelState:
        status: ModelStatus = "not_found" if code in NOT_FOUND_CODES else "error"
        return cls(name=name, status=status, error=code)


@dataclass
class AIModelRegistry:
    """Predictores disponibles para la API (uno por modelo)."""

    educational: ModelState = field(
        default_factory=lambda: ModelState.failed("educational", ERR_NOT_INITIALIZED)
    )
    adaptive: ModelState = field(
        default_factory=lambda: ModelState.failed("adaptive", ERR_NOT_INITIALIZED)
    )


def _opt_str(value: Any) -> str | None:
    return None if value is None else str(value)


def _short_code(exc: BaseException, fallback: str) -> str:
    """Codigo corto de un ``ArtifactError`` (nunca rutas ni mensajes libres)."""
    code = str(exc.args[0]) if exc.args else ""
    return code if _SHORT_CODE.match(code) else fallback


def _import_attr(module: str, attr: str) -> Any:
    return getattr(importlib.import_module(module), attr)


def _load_one(
    name: str,
    loader: Callable[[], Any],
    artifact_error: type[BaseException] | None,
) -> ModelState:
    try:
        predictor = loader()
    except Exception as exc:  # noqa: BLE001 - la app debe arrancar igualmente
        if artifact_error is not None and isinstance(exc, artifact_error):
            code = _short_code(exc, ERR_ARTIFACT)
            logger.warning("Modelo %s no cargado (%s): %r", name, code, exc)
        else:
            code = ERR_LOAD_FAILED
            logger.exception("Error inesperado al cargar el modelo %s", name)
        return ModelState.failed(name, code)
    logger.info("Modelo %s cargado (version %s)", name, getattr(predictor, "version", "?"))
    return ModelState.loaded(name, predictor)


def load_registry(
    settings: Settings,
    *,
    educational_cls: Any | None = None,
    adaptive_cls: Any | None = None,
) -> AIModelRegistry:
    """Carga ambos predictores. Nunca lanza: los fallos quedan en el estado.

    ``educational_cls``/``adaptive_cls`` permiten inyectar clases con la misma
    interfaz (``from_files``) en los tests; por defecto se importan las reales.
    """
    if not settings.AI_MODELS_ENABLED:
        logger.info("AI_MODELS_ENABLED=false: no se cargan los modelos de IA")
        return AIModelRegistry(
            educational=ModelState.failed("educational", ERR_DISABLED),
            adaptive=ModelState.failed("adaptive", ERR_DISABLED),
        )

    artifact_error: type[BaseException] | None = None
    try:
        ensure_ml_package_importable(settings.ml_package_root_path)
        artifact_error = _import_attr("machine_learning.common.artifacts", "ArtifactError")
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo importar el paquete machine_learning")
        if educational_cls is None or adaptive_cls is None:
            return AIModelRegistry(
                educational=ModelState.failed("educational", ERR_ML_PACKAGE),
                adaptive=ModelState.failed("adaptive", ERR_ML_PACKAGE),
            )

    models_dir = settings.ml_models_path
    specs = (
        ("educational", educational_cls, "machine_learning.educational_model.inference",
         "EducationalPredictor", EDUCATIONAL_MODEL_FILENAME, EDUCATIONAL_METADATA_FILENAME),
        ("adaptive", adaptive_cls, "machine_learning.adaptive_model.inference",
         "AdaptivePredictor", ADAPTIVE_MODEL_FILENAME, ADAPTIVE_METADATA_FILENAME),
    )
    states: dict[str, ModelState] = {}
    for name, cls, module, attr, model_file, meta_file in specs:
        if cls is None:
            try:
                cls = _import_attr(module, attr)
            except Exception:  # noqa: BLE001
                logger.exception("No se pudo importar %s.%s", module, attr)
                states[name] = ModelState.failed(name, ERR_INFERENCE_MODULE)
                continue
        model_path: Path = models_dir / model_file
        metadata_path: Path = models_dir / meta_file
        states[name] = _load_one(
            name,
            lambda c=cls, m=model_path, md=metadata_path: c.from_files(
                model_path=m, metadata_path=md
            ),
            artifact_error,
        )
    return AIModelRegistry(educational=states["educational"], adaptive=states["adaptive"])


def get_ai_registry(request: Request) -> AIModelRegistry:
    """Dependencia FastAPI: registro cargado en el lifespan (``app.state``).

    Sobrescribible en tests con ``app.dependency_overrides[get_ai_registry]``.
    """
    registry = getattr(request.app.state, "ai_registry", None)
    if isinstance(registry, AIModelRegistry):
        return registry
    return AIModelRegistry()
