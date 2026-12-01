"""Errores de los servicios de IA (el endpoint los traduce a codigos HTTP)."""


class AIServiceError(Exception):
    """Base. ``detail`` es corto, en espanol y sin rutas ni trazas."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class ModelUnavailableError(AIServiceError):
    """El modelo requerido no esta cargado (-> 503)."""


class PredictionInputError(AIServiceError):
    """Entrada rechazada por el predictor o por reglas del modelo (-> 422)."""


class InferenceError(AIServiceError):
    """Fallo interno de inferencia (-> 500); el detalle solo va al log."""
