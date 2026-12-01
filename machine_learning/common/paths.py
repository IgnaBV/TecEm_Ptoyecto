"""Rutas centralizadas del paquete ``machine_learning``."""

from __future__ import annotations

from pathlib import Path

ML_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ML_ROOT / "reports"
TRAINED_MODELS_DIR = ML_ROOT / "trained_models"

EDUCATIONAL_DIR = ML_ROOT / "educational_model"
EDUCATIONAL_RAW = EDUCATIONAL_DIR / "data" / "raw" / "commands.csv"
EDUCATIONAL_PROCESSED_DIR = EDUCATIONAL_DIR / "data" / "processed"

ADAPTIVE_DIR = ML_ROOT / "adaptive_model"
ADAPTIVE_RAW = ADAPTIVE_DIR / "data" / "raw" / "student_performance.csv"
ADAPTIVE_PROCESSED_DIR = ADAPTIVE_DIR / "data" / "processed"

# Artefactos y reportes de entrenamiento (Fase 3)
EDUCATIONAL_MODEL_FILE = TRAINED_MODELS_DIR / "educational_pipeline.joblib"
EDUCATIONAL_METADATA_FILE = TRAINED_MODELS_DIR / "educational_metadata.json"
ADAPTIVE_MODEL_FILE = TRAINED_MODELS_DIR / "adaptive_model.joblib"
ADAPTIVE_METADATA_FILE = TRAINED_MODELS_DIR / "adaptive_metadata.json"
EDUCATIONAL_TRAINING_REPORT = REPORTS_DIR / "educational_training_report"  # + .json / .md
ADAPTIVE_TRAINING_REPORT = REPORTS_DIR / "adaptive_training_report"  # + .json / .md
