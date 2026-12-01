"""Hace importable el paquete ``machine_learning`` desde el backend.

Por que hace falta: el backend se arranca con ``cd backend; python -m uvicorn
app.main:app``, de modo que en ``sys.path`` esta ``backend/`` pero NO la raiz del
repositorio, donde vive ``machine_learning/``. Ademas de las clases de inferencia
(``EducationalPredictor``/``AdaptivePredictor``), los artefactos joblib (pickle)
guardan referencias por nombre a funciones de ``machine_learning`` (p. ej. la
normalizacion de texto del pipeline educativo); al deserializarlos, pickle
importa ``machine_learning.<...>``, que debe poder resolverse.

La ruta se toma de ``Settings.ML_PACKAGE_ROOT`` y se AÑADE AL FINAL de
``sys.path`` (no al principio) para no ensombrecer paquetes instalados ni el
propio ``app``. Se inserta una sola vez (idempotente y protegido con un lock).
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

_LOCK = threading.Lock()


def ensure_ml_package_importable(package_root: Path) -> Path:
    """Garantiza que ``package_root`` (la raiz del repo) esta en ``sys.path``."""
    root = str(Path(package_root).resolve())
    with _LOCK:
        normalized = {str(Path(p).resolve()) for p in sys.path if p}
        if root not in normalized:
            sys.path.append(root)
    return Path(root)
