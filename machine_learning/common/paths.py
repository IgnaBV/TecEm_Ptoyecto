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
