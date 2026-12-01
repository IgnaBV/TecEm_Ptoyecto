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
from typing import Any

from fastapi import Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _finite_only(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _finite_only(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_finite_only(v) for v in value]
    return value


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    sanitized = RequestValidationError(_finite_only(list(exc.errors())))
    return await request_validation_exception_handler(request, sanitized)
