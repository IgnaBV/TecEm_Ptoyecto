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

# Fase 3.1: versiones (ver common/model_versions.py y docs/CONTRACT_PHASE3_1.md)
MODEL_VERSIONS_DIR = TRAINED_MODELS_DIR / "versions"  # versions/<engine>/<X.Y.Z>/
REPORT_VERSIONS_DIR = REPORTS_DIR / "versions"  # versions/<engine>/<X.Y.Z>/
COMPARISONS_DIR = REPORTS_DIR / "comparisons"  # <engine>_v1_vs_v2.{json,md}
EDUCATIONAL_V1_DATA_DIR = EDUCATIONAL_DIR / "data" / "v1"  # copia congelada de la Fase 3
ADAPTIVE_V1_DATA_DIR = ADAPTIVE_DIR / "data" / "v1"  # copia congelada de la Fase 3
EDUCATIONAL_ABSTENTION_DIR = EDUCATIONAL_DIR / "data" / "abstention"
# Evaluación independiente: NUNCA se lee en entrenamiento, selección ni calibración.
EDUCATIONAL_EVALUATION_DIR = EDUCATIONAL_DIR / "data" / "evaluation"
