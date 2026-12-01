# Motor adaptativo (adaptive_model)

> **Estado: Fase 3. Modelo entrenado, evaluado y guardado** (`../trained_models/adaptive_model.joblib` + `adaptive_metadata.json`). Todas las métricas son sobre DATOS SINTÉTICOS. Ver la sección «Fase 3: entrenamiento y evaluación».

> **DATOS SINTÉTICOS.** El dataset `data/raw/student_performance.csv` se genera por simulación. No procede de estudiantes reales. Todas las filas llevan `is_synthetic = True`.

## Propósito

Estimar la **dificultad de aprendizaje** de la siguiente misión para cada estudiante, medida como el número de intentos que necesitará para completarla (`next_mission_attempts`). El modelo entrenado en la Fase 3 es un `GradientBoostingRegressor` (loss huber) sin `ranking_percentile`.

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

## Distribución del objetivo (revisión final de la Fase 2)

Datos medidos con la semilla 42:

| Indicador | Valor |
|---|---|
| Registros con 1 intento | 54,1 % |
| Registros con 1–2 intentos | 75,6 % |
| Registros con ≥ 3 intentos | 24,4 % |
| Registros con ≥ 4 intentos ("con dificultades") | 126 (16,4 %): 69 principiante, 43 intermedio, 14 avanzado |
| Registros con 10 (= 10 o más) | 15 (2,0 %) |
| Media / mediana / asimetría | 2,15 / 1 / 2,31 |
| Estudiantes con media ≥ 3 intentos | 10 de 80 |
| Estudiantes con ≥ 2 sesiones de ≥ 4 intentos | 32 de 80 |

- **Concentración en 1–2 intentos:** es la forma esperada en una plataforma con dificultad adaptativa. La mayoría de las misiones se resuelven pronto y existe una cola larga de casos difíciles, que es la que el modelo debe aprender a detectar.
- **Sin rebalanceo:** el dataset **no se rebalancea**. Para un regresor, sobremuestrear los casos difíciles desplazaría la media condicional que se quiere estimar y sesgaría las predicciones al alza. Si en la Fase 3 los errores en la cola resultan altos, se evaluará con métricas por tramos (MAE en `y ≥ 4`) o con `sample_weight` documentado, nunca duplicando filas.
- **Censura en 10:** el objetivo está limitado a 10. Un valor de **10 significa "10 o más intentos"**, así que las métricas de la Fase 3 deben interpretarse sabiendo que ese tramo está censurado.
- **Validación cruzada:** el conjunto train (64 estudiantes) admite `GroupKFold(n_splits=5)` por `student_id`. Cada partición de validación tiene entre 12 y 13 estudiantes, 0 estudiantes compartidos y entre 15 y 24 casos con ≥ 4 intentos. Lo verifica `tests/test_adaptive_cv_readiness.py`.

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


## Fase 3: entrenamiento y evaluación

> **Resultados sobre DATOS SINTÉTICOS.** No hay validación con estudiantes reales. La predicción de intentos **no** implica ninguna recompensa: la política de recompensas es un servicio posterior e independiente.

### Módulos

| Archivo | Contenido |
|---|---|
| `models.py` | Catálogo de algoritmos, variantes de features (A/B), grid, métricas y recorte a [1, 10]. |
| `train.py` | CV, comparación A/B, selección, refit, artefacto y reporte. `run_training(...)` acepta un grid reducido (`QUICK_GBR_GRID`) para los tests. |
| `evaluate.py` | Evaluación única sobre test: crudo frente a recortado, comparación de modelos, real frente a predicho, residuos, segmentos, subestimación e importancias. Ejecutable por separado. |
| `inference.py` | `AdaptivePredictor` según `docs/CONTRACT_PHASE3.md`. |
| `report.py` | Renderizado de `reports/adaptive_training_report.{json,md}`. |

### Comandos (desde la raíz del repo)

```powershell
# Entrenar (CV + selección + refit + artefacto + reporte). Unos 200 s en esta máquina.
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.train
#   --quick usa el grid mínimo (solo para pruebas)

# Reevaluar el artefacto guardado sobre test (verifica el hash y los datasets)
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.evaluate

# Tests
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q -k adaptive
```

### Decisiones

- **Validación:** `GroupKFold(n_splits=5)` por `student_id` sobre train. Las particiones se calculan **una sola vez** y se reutilizan para todos los modelos, configuraciones y variantes. 0 estudiantes compartidos en cada fold. Test solo se usa al final.
- **Modelos:** `DummyRegressor(median)`, `LinearRegression` y `GradientBoostingRegressor(random_state=42)` con un grid de 48 combinaciones: `n_estimators` {100, 300}, `learning_rate` {0.03, 0.1}, `max_depth` {2, 3}, `min_samples_leaf` {5, 20}, `loss` {squared_error, absolute_error, huber}.
- **Métrica de selección:** MAE medio en CV. También se registran RMSE, R², MedAE, sesgo y MAE recortado por fold (desviación con ddof=1).
- **Configuraciones degeneradas:** con `loss="absolute_error"` el GBR estima la **mediana condicional**. Como el 54 % de las filas valen 1, la mediana es 1 en casi todo el espacio y **las 16 configuraciones con `absolute_error` (en ambas variantes) predicen la constante 1**: son idénticas al Dummy (MAE 1,1091, MedAE 0, R² −0,39) y subestiman toda la cola alta (sesgo fuera de fold −6,77 en 6–10). Se marcan como degeneradas (predicción constante en todos los folds) y no pueden ser «el mejor GBR» ni la base de la comparación A/B, porque no usan las features.
- **Recorte:** la predicción se recorta a [1, 10]; el reporte da siempre las métricas cruda y recortada.

### Resultados de CV (MAE media ± desv., 5 folds)

| Variante | Dummy (mediana) | LinearRegression | Mejor GBR no degenerado |
|---|---|---|---|
| A (8 features) | 1,1091 ± 0,1063 | 1,1829 ± 0,1176 | 1,1152 ± 0,0805 (huber, lr 0,03, depth 2, leaf 20, 300 árboles) |
| B (7 features, sin `ranking_percentile`) | 1,1091 ± 0,1063 | 1,1804 ± 0,1244 | **1,1087 ± 0,0780** (huber, lr 0,1, depth 2, leaf 20, 100 árboles) |

GBR supera a LinearRegression en MAE (1,1087 frente a 1,1804). Frente al Dummy, la ventaja en MAE es **prácticamente nula** (−0,0003 ± 0,0621 por fold; gana 2 de 5 folds), aunque el RMSE baja de 2,09 a 1,66 y el R² pasa de −0,39 a 0,12. Con MAE como métrica, una constante de 1 es un baseline muy difícil de batir en este objetivo tan asimétrico; el Dummy, sin embargo, no sirve para adaptar nada (predice 1 para todos).

### Análisis A/B de `ranking_percentile`

**Regla:** se usa A solo si la mejora media de MAE de A sobre B (mejor modelo que usa features en cada variante, mismas particiones) es ≥ 1 desviación estándar de las diferencias por fold **y** ≥ 2 %. Si no, B. Así se evita el ciclo ranking → recompensas → ranking → predicción.

| Fold | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| MAE A − B | 0,0031 | 0,0005 | 0,0029 | 0,0222 | 0,0036 |

Diferencia media +0,0064 (desv. 0,0089): **A es peor en los 5 folds** (−0,58 % relativo). Con los mismos hiperparámetros en A y B el resultado es similar (+0,0047 y +0,0065). Con LinearRegression, +0,0026 (A gana 3 de 5). **Decisión: variante B**, sin `ranking_percentile`.

### Modelo elegido y test (147 filas, 16 estudiantes; evaluación única)

`GradientBoostingRegressor(loss="huber", learning_rate=0.1, max_depth=2, min_samples_leaf=20, n_estimators=100, random_state=42)` con 7 features.

| Test | MAE | RMSE | R² | MedAE | Sesgo |
|---|---|---|---|---|---|
| Crudo | 1,2044 | 1,9202 | 0,2616 | 0,7124 | −0,2856 |
| Recortado [1, 10] | 1,2025 | 1,9201 | 0,2616 | 0,7124 | −0,2837 |
| Dummy (mediana) | 1,3197 | 2,5951 | −0,3488 | 0 | −1,3197 |
| LinearRegression (B, recortado) | 1,2494 | 1,9182 | 0,2631 | 0,8145 | −0,0826 |

Solo se recortan 2 de 147 predicciones (rango crudo [0,75, 4,21]).

### Errores por segmento en test (predicción recortada; sesgo = predicho − real)

| Segmento | n | MAE | Sesgo |
|---|---|---|---|
| principiante / intermedio / avanzado | 42 / 61 / 44 | 1,778 / 1,125 / 0,760 | −0,764 / −0,204 / +0,064 |
| difficulty 1 / 2 / 3 / 4 / 5 | 8 / 39 / 60 / 36 / 4 | 0,618 / 0,676 / 1,088 / 1,894 / 2,996 | +0,465 / +0,215 / −0,300 / −0,717 / −2,496 |
| objetivo 1–2 / 3–5 / 6–10 | 113 / 20 / 14 | 0,654 / 1,449 / 5,276 | +0,531 / −1,392 / −5,276 |

**Subestimación confirmada en la cola alta:** en 6–10 (n = 14) la media real es 8,36 y la predicha 3,08 (sesgo −5,28; el 100 % de las filas se subestiman; la predicción máxima en test es 4,21). En los 10 censurados (n = 6) el sesgo es −6,60. A la vez, el modelo **sobreestima** el tramo 1–2 (+0,53). Es decir, comprime las predicciones hacia la media: distingue bien el orden relativo por dificultad y perfil, pero no anticipa los casos extremos. Huber atenúa la influencia de la cola; `squared_error` la reduce algo (sesgo fuera de fold −4,71 frente a −5,16) a costa de más MAE.

### Importancias

- Permutación fuera de muestra en CV (variante B, aumento de MAE): `difficulty` 0,129, `average_time_seconds` 0,079, `accuracy` 0,064, `average_attempts` 0,018, `missions_completed` 0,006, `progress_rate` 0,004, `current_streak` −0,005. En A, `ranking_percentile` aporta 0,020 ± 0,015, pero no mejora el MAE.
- Permutación sobre test (solo descriptiva): mismo orden en las cuatro primeras (`difficulty` 0,158, `accuracy` 0,086, `average_time_seconds` 0,064).
- Impureza del GBR (sesgada hacia features continuas, calculada sobre train): `difficulty` 0,318, `average_time_seconds` 0,265, `accuracy` 0,200.

### Limitaciones

- Datos **sintéticos**; sin validación con estudiantes reales.
- El objetivo está **censurado en 10** («10 o más»).
- La **cola alta tiene pocos ejemplos** (34 filas en train y 14 en test con 6–10) y el modelo la subestima sistemáticamente.
- El rendimiento es **modesto**: R² de CV 0,12 y una ventaja en MAE sobre el Dummy dentro del ruido entre folds. Sirve para ordenar la dificultad relativa, no para predecir con precisión el número de intentos.
- La predicción **no implica ninguna recompensa**: la política de recompensas es posterior.

Detalle completo (grid entero, métricas por fold, residuos, real frente a predicho y muestra de filas): `../reports/adaptive_training_report.{json,md}`.
