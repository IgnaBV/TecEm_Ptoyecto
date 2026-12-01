# machine_learning/

> **Estado: Fase 2 completada (datasets y preprocesamiento).** Los datasets, los pipelines de preprocesamiento y los reportes de calidad están listos. **Todavía no se ha entrenado ningún modelo**: el entrenamiento corresponde a la Fase 3.

Esta carpeta reúne todo lo relacionado con los modelos de inteligencia artificial de RootQuest. Los modelos se entrenan **localmente** con scikit-learn; RootQuest no utiliza servicios externos de IA.

## Estructura

```text
machine_learning/
├── common/                  Utilidades compartidas: rutas, división train/test por grupos, reportes
├── educational_model/       Motor educativo (NLP + TF-IDF → Logistic Regression en la Fase 3)
│   ├── build_dataset.py     Genera data/raw/commands.csv (determinista)
│   ├── preprocessing.py     Normalización, validación, TF-IDF candidatos, split
│   └── data/{raw,processed}/
├── adaptive_model/          Motor adaptativo (Gradient Boosting Regressor en la Fase 3)
│   ├── generate_dataset.py  Genera data/raw/student_performance.csv (SINTÉTICO, semilla 42)
│   ├── preprocessing.py     Validación, selección de features, split por estudiante
│   └── data/{raw,processed}/
├── reports/                 Reportes de calidad de los datasets (JSON + Markdown)
├── tests/                   Pruebas con pytest
├── trained_models/          Artefactos .joblib (Fase 3; ignorados por Git)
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

# Pruebas
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q
```

Los scripts deben ejecutarse **como módulos (`-m`) desde la raíz** para que el paquete `machine_learning` sea importable. Las dependencias se instalan en `backend/.venv` (vía `scripts/setup.ps1`) porque el backend cargará los modelos entrenados.

## Prevención de fugas de datos

- **Educativo:** las frases derivadas de una misma plantilla comparten `group_id` y nunca se reparten entre train y test (`StratifiedGroupKFold`).
- **Adaptativo:** todas las sesiones de un estudiante van al mismo conjunto (`GroupShuffleSplit` por `student_id`). Las features solo contienen información disponible **antes** de la misión que se predice.
- **Vectorizador:** el TF-IDF se ajustará **solo con train** en la Fase 3.

## Reportes

`reports/educational_dataset_report.{json,md}` y `reports/adaptive_dataset_report.{json,md}` contienen solo estadísticas medidas sobre los datos: conteos, distribuciones, ausentes, duplicados, validaciones y procedencia. No contienen métricas de modelos. El Laboratorio IA los consumirá en fases posteriores.

## Integración prevista con el backend (Fase 3+)

1. Los scripts de entrenamiento guardan los artefactos en `trained_models/`.
2. Un servicio del backend (`backend/app/services/`) los carga al iniciar.
3. La API expone las predicciones; el frontend nunca accede a los modelos directamente.
