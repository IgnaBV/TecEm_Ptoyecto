"""Manejadores de errores comunes de la API.

Por que existe: el manejador de validacion por defecto de FastAPI devuelve el
valor recibido en ``detail[].input``. Si el cliente envia ``NaN``/``Infinity``
(JSON no estandar que el parser de Python acepta), serializar ese ``input`` falla
y la respuesta acaba siendo un 500 en lugar del 422 esperado. Aqui se sustituyen
los floats no finitos por su texto ("nan", "inf", "-inf") y se delega en el
manejador por defecto, de modo que el formato del 422 no cambia.
"""

from __future__ import annotations

import math
import re
from typing import Any

from fastapi import Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# Claves cuyo valor nunca debe devolverse en un 422 (Fase 5.1, contrato §5.6).
_SENSITIVE_KEY = re.compile(r"password|token|csrf", re.IGNORECASE)
REDACTED = "[redacted]"


def _finite_only(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _finite_only(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_finite_only(v) for v in value]
    return value


def _redact(value: Any) -> Any:
    """Sustituye por REDACTED los valores de claves sensibles, en cualquier nivel."""
    if isinstance(value, dict):
        return {
            k: REDACTED if isinstance(k, str) and _SENSITIVE_KEY.search(k) else _redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [_redact(v) for v in value]
    return value


def _redact_error(error: dict[str, Any]) -> dict[str, Any]:
    if "input" not in error:
        return error
    loc = error.get("loc") or ()
    last = loc[-1] if loc else None
    if isinstance(last, str) and _SENSITIVE_KEY.search(last):
        return {**error, "input": REDACTED}
    return {**error, "input": _redact(error["input"])}


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [_redact_error(error) for error in _finite_only(list(exc.errors()))]
    sanitized = RequestValidationError(errors)
    return await request_validation_exception_handler(request, sanitized)
