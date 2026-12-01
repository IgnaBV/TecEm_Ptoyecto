"""Reportes de entrenamiento (GET /api/v1/ai/metrics).

Decision: se leen en CADA peticion, sin cache. Son JSON pequenos generados por
los scripts de entrenamiento, el endpoint es de consulta ocasional y asi un
reentrenamiento se refleja sin reiniciar el backend ni gestionar invalidacion.

Si un reporte falta o no es JSON valido -> ``available: false, report: null``
(el motivo va al log, nunca a la respuesta). Los valores no finitos (NaN,
Infinity) se convierten en ``null`` para que la respuesta sea JSON valido.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.schemas.ai import AIMetricsResponse, AIReport

logger = logging.getLogger("rootquest.ai")

EDUCATIONAL_REPORT_FILENAME = "educational_training_report.json"
ADAPTIVE_REPORT_FILENAME = "adaptive_training_report.json"


def _read_report(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda _: None)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        logger.warning("Reporte de entrenamiento ilegible: %s", path, exc_info=True)
        return None
    if not isinstance(data, dict):
        logger.warning("Reporte de entrenamiento sin objeto JSON raiz: %s", path)
        return None
    return data


def _report(path: Path) -> AIReport:
    data = _read_report(path)
    return AIReport(available=data is not None, report=data)


def get_ai_metrics(reports_dir: Path) -> AIMetricsResponse:
    return AIMetricsResponse(
        educational=_report(reports_dir / EDUCATIONAL_REPORT_FILENAME),
        adaptive=_report(reports_dir / ADAPTIVE_REPORT_FILENAME),
    )
