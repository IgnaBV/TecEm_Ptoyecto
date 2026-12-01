# Motor adaptativo (adaptive_model)

> **Estado: Fase 2. Los datos están listos; el entrenamiento llega en la Fase 3.** Ya existen el generador de datos, el preprocesamiento, el split y los reportes. Todavía no hay ningún modelo entrenado ni métricas de modelo.

> **DATOS SINTÉTICOS.** El dataset `data/raw/student_performance.csv` se genera por simulación. No procede de estudiantes reales. Todas las filas llevan `is_synthetic = True`.

## Propósito

Estimar la **dificultad de aprendizaje** de la siguiente misión para cada estudiante, medida como el número de intentos que necesitará para completarla (`next_mission_attempts`). El modelo previsto para la Fase 3 es un `GradientBoostingRegressor`.

El modelo **no** predice puntaje ni recompensas. La política de recompensas será un servicio independiente del backend en fases futuras y podrá usar esta predicción como entrada.

## Variables

Cada fila es una sesión: el estudiante está a punto de empezar su siguiente misión. Las predictoras describen su estado **antes** de la misión.

| Columna | Significado | Rango | Cómo se genera |
|---|---|---|---|
| `student_id` | Estudiante virtual | `S001`… | Secuencial |
| `session_id` | Sesión, único global y ordenado en el tiempo dentro del estudiante | `S001-01`… | `{student_id}-{nº de sesión:02d}` |
| `ranking_percentile` | Posición en el ranking antes de la sesión | [0, 1] | Ver la definición más abajo |
| `missions_completed` | Misiones completadas antes de la sesión | 0–40 (entero) | Acumulado; incluye de 1 a 4 misiones de calentamiento no registradas, para que haya historial desde la primera fila |
| `accuracy` | Precisión histórica en los ejercicios | [0, 1] | Aciertos acumulados ÷ ejercicios acumulados. Cada misión tiene 5 ejercicios, con aciertos ~ Binomial(5, sigmoid(habilidad, dificultad)) |
| `average_attempts` | Media histórica de intentos por misión | [1, 10] | Media de los intentos reales de las misiones previas |
| `average_time_seconds` | Tiempo medio histórico por misión | [30, 1800] s | Log-normal centrada en 150 s. Sube con la dificultad y los intentos, baja con la habilidad |
| `current_streak` | **Misiones consecutivas completadas al primer intento** | 0 ≤ racha ≤ `missions_completed` | +1 si la misión anterior se completó en 1 intento; si no, vuelve a 0 |
| `difficulty` | Dificultad de la SIGUIENTE misión, conocida antes de empezarla | 1–5 (entero) | round(N(2.7 + 0.45·habilidad_0 + 0.04·misiones, 0.8)), recortado a [1, 5]. Los avanzados reciben en media misiones más difíciles |
| `progress_rate` | Fracción del temario completada | [0, 1] | `missions_completed / 40` |
| `next_mission_attempts` | **OBJETIVO**: intentos para completar la siguiente misión | 1–10 (entero) | Geométrica(p) recortada a [1, 10], con p = sigmoid(−1.0 + 1.2·h_t − 0.9·(difficulty − 3)). **Censurado en 10**: un 10 significa «10 o más intentos» (15 filas, 2,0 % con seed 42) |
| `profile` | Perfil latente simulado | principiante / intermedio / avanzado | Proporciones 35 % / 40 % / 25 %. **Solo se usa en los reportes** |
| `is_synthetic` | Marca de procedencia | Siempre `True` | Constante |

La habilidad latente **no se exporta**. Sigue una curva de aprendizaje:

```
h_t = h_0 + lr_estudiante · log1p(missions_completed)
h_0 ~ Normal(−1 | 0 | +1 según el perfil, σ = 0,35)
lr_estudiante ~ Normal(0,75 | 0,55 | 0,35 según el perfil, σ = 0,12), mínimo 0,05
```

Así la accuracy sube con el tiempo, sobre todo en los principiantes, y a igual `difficulty` los intentos bajan con la experiencia. Aunque la dificultad asignada también sube con el progreso, no anula el aprendizaje: la correlación parcial de Spearman entre `missions_completed` y el objetivo, controlando `difficulty`, es negativa (−0,13), y los tests lo verifican. El reporte incluye la evolución por tercios. Todos los parámetros están definidos como constantes en `generate_dataset.py` y se copian en `student_performance.meta.json` y en el reporte.

### Definición de `ranking_percentile`

Es la posición relativa del estudiante en el ranking **antes** de la sesión: **0 = de los mejores** y **1 = de los más rezagados**. Para cada índice de sesión *k* se compara a todos los estudiantes que tienen una sesión *k* (la cohorte en ese mismo punto) con un score que usa solo historial previo:

```
score = z(accuracy) − z(average_attempts) + 0.5 · z(missions_completed) + N(0, 0.3)
ranking_percentile = (puesto − 1) / (n_cohorte − 1)    # puesto 1 = mejor score
```

## Features y objetivo

- **Features (`FEATURE_COLUMNS`)**: `ranking_percentile`, `missions_completed`, `accuracy`, `average_attempts`, `average_time_seconds`, `current_streak`, `difficulty`, `progress_rate`.
- **Objetivo (`TARGET_COLUMN`)**: `next_mission_attempts`.
- **Columnas excluidas (`EXCLUDED_COLUMNS`)**:
  - `student_id`: es un identificador que no generaliza a estudiantes nuevos. Se usa como grupo del split.
  - `session_id`: es un identificador único por fila, sin valor predictivo, y podría provocar memorización.
  - `profile`: es una variable latente de la simulación. No existe en producción y usarla filtraría la habilidad oculta.
  - `is_synthetic`: es constante y solo indica la procedencia.
- **Sin escalado ni normalización.** Gradient Boosting se basa en árboles y es invariante a la escala de las features, así que no hace falta replicar ningún escalador en el backend.

## Prevención de fugas

- Las predictoras de la fila *t* son una instantánea del historial **antes** de jugar la misión *t*. El objetivo de *t* solo entra en el historial de la fila *t+1*, igual que en la plataforma real (los tests lo verifican recalculando `average_attempts`).
- `difficulty` es la de la misión siguiente, que la plataforma conoce antes de empezarla.
- `ranking_percentile` se calcula con el historial previo de la cohorte, nunca con el objetivo.
- La habilidad y el perfil latentes no forman parte de X.

## Split por estudiante

`split_dataset` usa `machine_learning.common.splitting.group_split` por `student_id` (≈ 80/20 de estudiantes, semilla 42) y después `assert_no_group_leakage`. Todas las sesiones de un estudiante quedan en el mismo conjunto. `train.csv` y `test.csv` conservan todas las columnas por trazabilidad; `split_features_target` elimina las excluidas.

## Comandos (desde la raíz del repo)

```powershell
# 1. Generar los datos sintéticos (por defecto: seed 42, 80 estudiantes)
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.generate_dataset
#    Opciones: --seed 42 --students 80 --output <ruta.csv>

# 2. Validar, dividir y generar los reportes
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.preprocessing

# 3. Tests
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q -k adaptive
```

Salidas:

- `data/raw/student_performance.csv` y `data/raw/student_performance.meta.json`.
- `data/processed/train.csv` y `data/processed/test.csv`.
- `../reports/adaptive_dataset_report.json` y `../reports/adaptive_dataset_report.md`.

## Estado

**Fase 2: los datos están listos; el entrenamiento llega en la Fase 3.** En la Fase 3 se entrenará el `GradientBoostingRegressor` sobre `train.csv`, se evaluará en `test.csv` (MAE, RMSE y R²) y se guardará en `../trained_models/`.
