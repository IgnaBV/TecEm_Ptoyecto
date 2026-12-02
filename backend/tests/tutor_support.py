"""Predictor SIMULADO compartido por las pruebas del tutor (interfaz de EducationalPredictor.predict)."""

from __future__ import annotations

from typing import Any

class ScriptedPredictor:
    """Predictor falso con la interfaz de EducationalPredictor.predict (sin probabilidades visibles)."""

    version = "2.0.0-test"
    metadata = {"algorithm": "Scripted", "trained_at": "2026-12-01T00:00:00Z"}

    def __init__(self, table: dict[str, dict[str, Any]] | None = None) -> None:
        self.table = table or {}
        self.calls: list[str] = []

    def predict(self, text: str) -> dict[str, Any]:
        self.calls.append(text)
        entry = self.table.get(text)
        if entry is None:
            return _abstain(text, "low_confidence", "No estoy seguro de lo que quieres hacer.")
        if entry.get("reason"):
            return _abstain(text, entry["reason"], entry.get("message", "Necesito más detalles."))
        return _accept(text, entry["intent"])


_COMMANDS = {
    "crear_directorio": "mkdir", "crear_archivo": "touch", "listar_archivos": "ls",
    "cambiar_directorio": "cd", "consultar_ubicacion": "pwd", "eliminar_archivo": "rm",
    "copiar_archivo": "cp", "mover_archivo": "mv", "leer_archivo": "cat", "limpiar_terminal": "clear",
}


def _accept(text: str, intent: str) -> dict[str, Any]:
    command = _COMMANDS[intent]
    return {
        "text": text, "accepted": True, "abstention_reason": None, "intent": intent,
        "command": command, "confidence": 0.97, "explanation": "Explicación del catálogo.",
        "syntax": f"{command} ...", "example": f"{command} ejemplo", "candidates": [
            {"intent": intent, "command": command, "probability": 0.97}],
        "message": f"Para {intent} puedes usar `{command}`.",
    }


def _abstain(text: str, reason: str, message: str) -> dict[str, Any]:
    return {
        "text": text, "accepted": False, "abstention_reason": reason, "intent": None,
        "command": None, "confidence": 0.31, "explanation": None, "syntax": None,
        "example": None, "message": message,
        "candidates": [{"intent": "crear_directorio", "command": "mkdir", "probability": 0.31}],
    }
