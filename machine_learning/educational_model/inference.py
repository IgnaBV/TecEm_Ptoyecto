"""Inferencia del motor educativo (contrato Fase 3, §3).

El backend solo usa ``EducationalPredictor``. Carga el pipeline guardado con
``load_artifact`` (verificación SHA-256), nunca reentrena y nunca ejecuta
ningún comando: solo lo recomienda.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from sklearn.pipeline import Pipeline

from machine_learning.common.artifacts import ArtifactError, load_artifact
from machine_learning.common.paths import EDUCATIONAL_METADATA_FILE, EDUCATIONAL_MODEL_FILE
from machine_learning.educational_model.abstention import (
    MESSAGES_V1,
    RULES_V1,
    RULES_VERSIONS,
    AbstentionThresholds,
    VocabularyView,
    abstention_message,
    decide,
    text_signals,
)
from machine_learning.educational_model.catalog import CATALOG

N_CANDIDATES = 3


class EducationalPredictor:
    """Recomienda un comando Linux para una instrucción en español, o se abstiene."""

    def __init__(self, pipeline: Pipeline, metadata: dict[str, Any]) -> None:
        classes = [str(c) for c in metadata.get("classes", [])]
        model_classes = [str(c) for c in getattr(pipeline, "classes_", [])]
        if set(classes) != set(CATALOG) or model_classes != classes:
            raise ArtifactError("model_incompatible")
        try:
            thr = metadata["abstention"]["thresholds"]
            self.thresholds = AbstentionThresholds(
                min_coverage=float(thr["min_coverage"]),
                min_margin=float(thr["min_margin"]),
                min_confidence=float(thr["min_confidence"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ArtifactError("metadata_invalid") from exc
        # Fase 3.1: parámetros nuevos opcionales. Si faltan (artefacto v1) se usa el
        # comportamiento de la v1: reglas léxicas v1, sin umbrales por clase y mensajes v1.
        abst = metadata["abstention"]
        self.rules_version: str = str(abst.get("rules_version", RULES_V1))
        self.messages_version: str = str(abst.get("messages_version", MESSAGES_V1))
        per_class = abst.get("min_confidence_by_class") or None
        if self.rules_version not in RULES_VERSIONS:
            raise ArtifactError("metadata_invalid")
        try:
            self.min_confidence_by_class: dict[str, float] | None = (
                {str(k): float(v) for k, v in per_class.items()} if per_class else None
            )
        except (AttributeError, TypeError, ValueError) as exc:
            raise ArtifactError("metadata_invalid") from exc
        if self.min_confidence_by_class and not set(self.min_confidence_by_class) <= set(classes):
            raise ArtifactError("metadata_invalid")
        self.pipeline = pipeline
        self.metadata = metadata
        self.version: str = str(metadata.get("version", ""))
        self.classes: list[str] = classes
        self._vocab = VocabularyView.from_pipeline(pipeline)

    @classmethod
    def from_files(
        cls,
        model_path: Path = EDUCATIONAL_MODEL_FILE,
        metadata_path: Path = EDUCATIONAL_METADATA_FILE,
    ) -> "EducationalPredictor":
        pipeline, metadata = load_artifact(Path(model_path), Path(metadata_path))
        return cls(pipeline, metadata)

    def predict_proba(self, text: str) -> np.ndarray:
        return self.pipeline.predict_proba([str(text)])[0]

    def predict(self, text: str) -> dict[str, Any]:
        original = "" if text is None else str(text)
        signals = text_signals(original, self._vocab, self.rules_version)
        proba: np.ndarray | None = None
        candidates: list[dict[str, Any]] = []
        if signals.pre_reason is None:
            proba = self.predict_proba(original)
            order = np.argsort(-proba, kind="stable")[:N_CANDIDATES]
            candidates = [
                {
                    "intent": self.classes[i],
                    "command": CATALOG[self.classes[i]]["command"],
                    "probability": round(float(proba[i]), 4),
                }
                for i in order
            ]
        reason = decide(signals, proba, self.thresholds, self.min_confidence_by_class, self.classes)
        confidence = None if proba is None else round(float(proba.max()), 4)
        if reason is not None:
            return {
                "text": original,
                "accepted": False,
                "abstention_reason": reason,
                "intent": None,
                "command": None,
                "confidence": confidence,
                "explanation": None,
                "syntax": None,
                "example": None,
                "message": abstention_message(
                    reason,
                    signals,
                    [CATALOG[c["intent"]]["description"] for c in candidates],
                    self.messages_version,
                ),
                "candidates": candidates,
            }
        intent = candidates[0]["intent"]
        entry = CATALOG[intent]
        return {
            "text": original,
            "accepted": True,
            "abstention_reason": None,
            "intent": intent,
            "command": entry["command"],
            "confidence": confidence,
            "explanation": entry["explanation"],
            "syntax": entry["syntax"],
            "example": entry["example"],
            "message": f"Para {entry['description']} puedes usar el comando `{entry['command']}`.",
            "candidates": candidates,
        }
