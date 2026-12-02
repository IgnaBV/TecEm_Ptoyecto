# machine_learning/

> **Estado: Fase 3.1 completada (optimización).** Versión activa de ambos motores: **2.0.0**. La 1.0.0 (Fase 3) está archivada y se puede reactivar. Métricas de la versión activa en `reports/*_report.md`; de cada versión en `reports/versions/<motor>/<versión>/`; comparación v1 vs v2 en `reports/comparisons/`. Contrato: [docs/CONTRACT_PHASE3_1.md](../docs/CONTRACT_PHASE3_1.md).

## Versiones y modelo activo (Fase 3.1)

```powershell
.\scripts\train-models.ps1                                  # entrena la 2.0.0 en versions/ (no cambia el activo)
backend\.venv\Scripts\python.exe -m machine_learning.compare_versions   # reports/comparisons/*_v1_vs_v2.*
.\scripts\promote-model.ps1                                 # lista versiones y la activa
.\scripts\promote-model.ps1 -Model educational -Version 1.0.0   # volver a la v1 (reinicia el backend)
```

| Motor | v1 (1.0.0) | v2 (2.0.0, activa) |
|---|---|---|
| Educativo, evaluación independiente (300) | F1 macro 0,740 · acc. aceptadas 0,775 | F1 macro 0,967 · acc. aceptadas 0,986 · aceptación 0,950 |
| Educativo, OOD de evaluación (134), abstención | 0,784 | 0,918 |
| Adaptativo, test v2 (715) | RMSE 1,636 · R² 0,168 · sesgo 6–10 −4,60 | RMSE 1,422 · R² 0,371 · sesgo 6–10 −3,44 |
| Adaptativo, test v1 (147) | RMSE 1,920 | RMSE 1,915 |

Los resultados de la sección "Resultados (Fase 3)" más abajo corresponden a la v1.

Esta carpeta reúne todo lo relacionado con los modelos de inteligencia artificial de RootQuest. Los modelos se entrenan **localmente** con scikit-learn; RootQuest no utiliza servicios externos de IA.

## Estructura

```text
machine_learning/
├── common/                  Rutas, split por grupos, reportes, artefactos (joblib + SHA-256)
├── educational_model/       Motor educativo (TF-IDF + Logistic Regression)
│   ├── build_dataset.py     Genera data/raw/commands.csv (determinista)
│   ├── preprocessing.py     Normalización, validación, TF-IDF candidatos, split
│   ├── train.py             Selección por CV agrupada, umbrales de abstención, guardado
│   ├── evaluate.py          Métricas sobre test + evaluación OOD
│   ├── abstention.py        Reglas de abstención
│   ├── catalog.py           Catálogo intent → comando
│   ├── inference.py         EducationalPredictor
│   └── data/{raw,processed,abstention}/
├── adaptive_model/          Motor adaptativo (Gradient Boosting Regressor)
│   ├── generate_dataset.py  Genera data/raw/student_performance.csv (SINTÉTICO, semilla 42)
│   ├── preprocessing.py     Validación, selección de features, split por estudiante
│   ├── models.py, train.py  Grid de GBR, comparación A/B, baselines
│   ├── evaluate.py          Métricas sobre test por bandas
│   ├── inference.py         AdaptivePredictor (recorta a [1, 10])
│   └── data/{raw,processed}/
├── reports/                 Reportes de datasets y de entrenamiento (JSON + Markdown)
├── tests/                   Pruebas con pytest
├── trained_models/          Artefactos .joblib + metadatos (ignorados por Git)
├── requirements.txt         scikit-learn, pandas, numpy, joblib
└── pytest.ini
```

| Motor | Objetivo | Dataset | Detalle |
|---|---|---|---|
| Educativo | `intent` (clasificación, 10 clases) | `commands.csv`: frases redactadas para el proyecto + variantes sintéticas | [educational_model/README.md](educational_model/README.md) |
| Adaptativo | `next_mission_attempts` (regresión, 1–10) | `student_performance.csv`: **100 % sintético** | [adaptive_model/README.md](adaptive_model/README.md) |

El motor adaptativo **predice la dificultad de aprendizaje**, medida como los intentos que necesitará el estudiante en la siguiente misión. La política de recompensas **no** forma parte del modelo: será un servicio independiente del backend en fases posteriores.

## Comandos (desde la raíz del repositorio)

```powershell
# Motor educativo: generar dataset y procesarlo
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.build_dataset
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.preprocessing

# Motor adaptativo: generar datos sintéticos y procesarlos
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.generate_dataset
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.preprocessing

# Entrenar y evaluar ambos motores (unos 4 minutos)
.\scripts\train-models.ps1
.\scripts\train-models.ps1 -Model educational   # o adaptive
.\scripts\train-models.ps1 -EvaluateOnly        # solo evalúa los artefactos existentes

# Pruebas
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q
```

Los scripts deben ejecutarse **como módulos (`-m`) desde la raíz** para que el paquete `machine_learning` sea importable. Las dependencias se instalan en `backend/.venv` (vía `scripts/setup.ps1`) porque el backend cargará los modelos entrenados.

## Prevención de fugas de datos

- **Educativo:** las frases derivadas de una misma plantilla comparten `group_id` y nunca se reparten entre train y test (`StratifiedGroupKFold`).
- **Adaptativo:** todas las sesiones de un estudiante van al mismo conjunto (`GroupShuffleSplit` por `student_id`). Las features solo contienen información disponible **antes** de la misión que se predice.
- **Vectorizador:** el TF-IDF se ajusta **solo con train**, dentro del Pipeline de cada partición de CV.
- **Test:** solo lo usa `evaluate.py`. Hiperparámetros y umbrales de abstención se eligen con CV sobre train y un conjunto OOD de calibración separado del de evaluación.

## Resultados (Fase 3)

| Motor | Modelo elegido | CV | Test | Baseline Dummy (test) |
|---|---|---|---|---|
| Educativo | TF-IDF palabras 1–2 + LogReg C=10 | F1 macro 0,477 ± 0,050 | F1 macro 0,453 · accuracy 0,479 | F1 macro 0,02–0,04 |
| Adaptativo | GBR huber, depth 2, lr 0,1, 100 árboles, sin `ranking_percentile` | MAE 1,109 ± 0,078 (Dummy 1,109) | MAE 1,20 · RMSE 1,92 · R² 0,26 | MAE 1,32 · RMSE 2,60 · R² −0,35 |

Abstención educativa: se abstiene en 27 de 30 frases fuera de dominio (90 %). Detalle completo en `reports/*_training_report.md`.

**Limitaciones:**
- Dataset educativo pequeño (240 frases, ~19 por clase en train) y test de 48 frases, parcialmente inspeccionado durante la revisión de la Fase 2. `cambiar_directorio` y `mover_archivo` tienen F1 = 0 en test.
- El motor adaptativo se entrenó con datos **100 % sintéticos**: sus métricas no dicen nada sobre estudiantes reales. Subestima sistemáticamente los casos difíciles (6–10 intentos).
- Ninguno de los modelos tiene eficacia pedagógica demostrada.

## Reportes

- `reports/*_dataset_report.{json,md}`: estadísticas de los datos (conteos, distribuciones, ausentes, duplicados, procedencia).
- `reports/*_training_report.{json,md}`: métricas de CV y test, baselines, matriz de confusión o errores por banda, importancias y limitaciones. El backend los expone en `GET /api/v1/ai/metrics`.

## Integración con el backend

1. `train.py` guarda el artefacto y sus metadatos (con SHA-256) en `trained_models/`.
2. `backend/app/services/ai/` los carga al iniciar, tras añadir la raíz del repo a `sys.path` (`ml_path.py`) y verificar el hash.
3. La API expone las predicciones en `/api/v1/ai/*`; el frontend nunca accede a los modelos directamente. Contrato: [docs/CONTRACT_PHASE3.md](../docs/CONTRACT_PHASE3.md).
