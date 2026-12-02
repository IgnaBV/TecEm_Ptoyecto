# Motor adaptativo (adaptive_model)

> **Estado: Fase 3.1.** Versión candidata **2.0.0** entrenada en `../trained_models/versions/adaptive/2.0.0/` (reportes en `../reports/versions/adaptive/2.0.0/`). **No está promovida**: el modelo activo (raíz de `../trained_models/`) sigue siendo la 1.0.0 hasta que el responsable ejecute `python -m machine_learning.manage_models promote --engine adaptive --version 2.0.0`. Todas las métricas son sobre DATOS SINTÉTICOS.

> **DATOS SINTÉTICOS.** El dataset `data/raw/student_performance.csv` se genera por simulación. No procede de estudiantes reales. Todas las filas llevan `is_synthetic = True`. Los datos de la v1 están congelados en `data/v1/`.

## Propósito

Estimar la **dificultad de aprendizaje** de la siguiente misión para cada estudiante, medida como el número de intentos que necesitará para completarla (`next_mission_attempts`). La v1 (Fase 3) es un `GradientBoostingRegressor` (loss huber); la v2 (Fase 3.1) es un `GradientBoostingRegressor` (loss squared_error, sin pesos). Ninguna usa `ranking_percentile`.

El modelo **no** predice puntaje ni recompensas. La política de recompensas será un servicio independiente del backend en fases futuras y podrá usar esta predicción como entrada.

## Fase 3.1: versión 2.0.0

Contrato: [`docs/CONTRACT_PHASE3_1.md`](../../docs/CONTRACT_PHASE3_1.md) §1, §3, §4 y §5. La API y `AdaptivePredictor` no cambian: el mismo predictor carga la v1 y la v2, devuelve las mismas claves y acepta e ignora `ranking_percentile`.

### Generador v2 (`generate_dataset.py`)

Mismo esquema de columnas, semilla 42 e `is_synthetic=True`. Cambios frente a la v1:

| Aspecto | v1 | v2 |
|---|---|---|
| Tamaño | 767 filas, 80 estudiantes | **3.581 filas, 340 estudiantes** (7–14 sesiones; 1–8 misiones de calentamiento) |
| Objetivo | Geométrica(p) (intentos hasta el 1er éxito), recortada a [1, 10] | `1 + NegBin(r, media = μ − 1)` recortada a [1, 10], con `μ − 1 = exp(0,55 + 0,50·(difficulty − 3) − 0,80·(h_t + forma_t))`. La geométrica es el caso `r = 1`, el más ruidoso; la v2 controla el ruido con `r` |
| Efectos aleatorios por estudiante | habilidad inicial, velocidad de aprendizaje | + **ritmo propio** en el tiempo (σ 0,25 en log, independiente de la habilidad) y **dispersión propia** `r` |
| Estudiantes que requieren más apoyo | — | Latente: 30 % / 10 % / 2 % (principiante / intermedio / avanzado). Habilidad inicial −1,0 y aprendizaje ×0,5. **No se fuerzan intentos**: solo cambia el parámetro latente y su historial observable lo refleja |
| Estudiantes erráticos | — | Latente, 15 %: `r ~ U(1; 1,8)` (frente a `U(4, 8)`) y forma diaria más variable |
| Rachas | — | Forma diaria latente AR(1) por estudiante (`ρ = 0,6`), no observable; `current_streak` la refleja en parte |
| Curva de aprendizaje | `h_t = h_0 + lr·log1p(misiones)`, lr 0,75/0,55/0,35 | igual, lr 0,70/0,50/0,30 (σ 0,10) y h_0 con σ 0,45 |
| Dificultad | `round(N(2,7 + 0,45·h_0 + 0,04·misiones, 0,8))` | `round(N(3,0 + 0,25·h_0 + 0,02·(misiones − 10), 1,0))`: más ancha y menos adaptada a la habilidad |

`generate_with_latent()` devuelve además, por fila, el estado latente y la esperanza exacta `E[y | latente]` (con la censura en 10). Solo se usa para el análisis de separabilidad; nunca se guarda en el CSV ni se usa como feature.

**Distribución resultante (semilla 42)** — detalle en `../reports/versions/adaptive/2.0.0/adaptive_dataset_report.md`:

| Segmento | Total | Train (272 est.) | Test (68 est.) |
|---|---|---|---|
| 1–2 intentos | 2.519 (70,3 %) | 2.007 (70,0 %) | 512 (71,6 %) |
| 3–5 intentos | 822 (23,0 %) | 665 (23,2 %) | 157 (22,0 %) |
| 6–10 intentos | **240 (6,7 %)** | **194 (6,8 %)** | **46 (6,4 %)** |

Media 2,30, mediana 2, asimetría 2,16; 63 filas censuradas en 10 (1,8 %). 121 estudiantes tienen al menos una sesión de 6–10 y 52 tienen dos o más (v1: 34 filas 6–10 en train). Por perfil, las filas 6–10 son 148 principiante, 78 intermedio y 14 avanzado; el 59,2 % procede de estudiantes que requieren apoyo y el 16,7 % de erráticos. Dificultad 1–5: 303 / 911 / 1.352 / 771 / 244 filas, con media de intentos creciente (1,67 → 3,19). La experiencia sigue reduciendo los intentos a igual dificultad (correlación parcial de Spearman −0,083) y la precisión sube por tercios en todos los perfiles.

### ¿Las features distinguen los casos difíciles? (techo de Bayes)

`separability.py` (lo llama `preprocessing.py`) regenera el estado latente con la semilla de la procedencia, comprueba que coincide con el CSV y mide:

| Predictor | RMSE | MAE | R² | AUC y≥6 | Sesgo 6–10 |
|---|---|---|---|---|---|
| Oráculo `E[y | latente]` (techo absoluto), todo el dataset | 1,325 | 0,927 | 0,479 | 0,930 | −2,68 |
| Oráculo, test | 1,304 | 0,906 | 0,471 | 0,918 | −2,67 |
| GBR con las 7 features ajustado a `E[y | latente]` (CV por estudiante, solo train) | 1,561 | 1,081 | 0,285 | 0,865 | −3,82 |

- El **49 %** de la varianza de `y` es ruido irreducible (`Var[y | latente]` media 1,65 frente a `Var[y]` 3,37): ningún modelo puede bajar de RMSE ≈ 1,33.
- Las 7 features recuperan un R² de 0,59 de la esperanza latente; el resto depende de la forma diaria y de parámetros no observables. El **techo estimado con features es R² ≈ 0,29 / RMSE ≈ 1,56** en train.
- Separabilidad de 6–10 por feature (AUC): `accuracy` 0,17 (es decir 0,83 invertida), `average_attempts` 0,80, `average_time_seconds` 0,78, `difficulty` 0,61, `current_streak` 0,35; `missions_completed`/`progress_rate` casi nada (0,46).
- **Incluso el oráculo subestima el segmento 6–10 (−2,68 de media)**: por regresión a la media, un 6–10 incluye ruido positivo impredecible. Por tanto, parte de la subestimación de la cola alta es irreducible con este proceso; no se puede eliminar sin sesgar el resto.
- No hay relación determinista: agrupando filas con features casi idénticas, el objetivo varía en el 77,9 % de los 657 grupos (desviación media 0,96). Un GBR in-sample tampoco llega a R² ≈ 1 (lo comprueban los tests).

### Entrenamiento v2 (`train.py --version 2.0.0`)

- `GroupKFold(5)` por `student_id` sobre train, particiones calculadas una vez. 7 features. Métrica principal **RMSE**; secundarias MAE y R². Todas las métricas son **sin ponderar** y sobre la predicción recortada a [1, 10].
- Baselines: `DummyRegressor` (mediana), `DummyRegressor` (media) y `LinearRegression`.
- GBR con `loss` ∈ {squared_error, huber} × pesos ∈ {`uniform`, `hard_x1.5`, `hard_x2`, `hard_x3` (w = 1 si y ≤ 5, w = 1,5/2/3 si y ≥ 6), `sqrt_y` (w = √y, proporcional suavizado)} × grid de 16 combinaciones (`n_estimators` {200, 500}, `learning_rate` {0,03; 0,1}, `max_depth` {2, 3}, `min_samples_leaf` {10, 40}, `subsample` 0,8): **160 GBR + 3 baselines = 815 ajustes de CV**, ~2 min con `n_jobs=-1`. Los pesos se pasan **solo** a `fit` (`sample_weight`).
- **Regla de selección (contrato §3):** menor RMSE de CV entre LinearRegression y todos los GBR, siempre que el MAE de CV no supere en más de un 5 % al del mejor GBR uniforme (menor RMSE entre los uniformes) ni el MAE 1–2 fuera de fold en más de un 25 %. Los Dummy son baselines, no candidatos.
- Métricas por segmento (n, MAE, RMSE, sesgo, % subestimado, media real y predicha) en CV fuera de fold y en test; importancias por permutación (aumento de RMSE) fuera de fold y en test.
- Salidas: `trained_models/versions/adaptive/2.0.0/adaptive_model.joblib` + `adaptive_metadata.json` (SHA-256, versión, features, pesos, regla, hashes de datasets, `is_synthetic`) y `reports/versions/adaptive/2.0.0/adaptive_training_report.{json,md}`. Nunca escribe en la raíz ni promueve.

**Resultado:** gana `GradientBoostingRegressor(loss="squared_error", learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8, random_state=42)` **sin pesos** (es a la vez el mejor GBR uniforme y el de menor RMSE sin restricciones; 81 de 161 candidatos cumplían las restricciones).

| CV (5 folds) | RMSE | MAE | R² |
|---|---|---|---|
| **Elegido** | **1,5560 ± 0,1167** | 1,0914 ± 0,0803 | 0,2810 ± 0,0332 |
| LinearRegression | 1,5588 ± 0,1124 | 1,0908 ± 0,0818 | 0,2780 ± 0,0370 |
| Dummy (media) | 1,8437 ± 0,1468 | 1,3165 ± 0,0517 | −0,0080 ± 0,0117 |
| Dummy (mediana) | 1,8660 ± 0,1688 | 1,1903 ± 0,0799 | −0,0310 ± 0,0198 |

El elegido está prácticamente en el techo estimado con features (RMSE 1,561 / R² 0,285), y LinearRegression queda a 0,003 de RMSE: con estas 7 features no queda mucha estructura no lineal por explotar.

**Efecto de los pesos (mejor configuración de cada combinación, CV):** ponderar los casos difíciles reduce la subestimación de 6–10, pero siempre empeora el RMSE global y el MAE 1–2, así que la regla no los elige:

| Loss / pesos | RMSE | MAE | MAE 1–2 | Sesgo 6–10 | % subest. 6–10 |
|---|---|---|---|---|---|
| squared_error / uniform | 1,5560 | 1,0914 | 0,782 | −3,915 | 100 % |
| squared_error / hard_x1.5 | 1,5614 | 1,1127 | 0,848 | −3,592 | 98 % |
| squared_error / hard_x2 | 1,5788 | 1,1358 | 0,908 | −3,343 | 98 % |
| squared_error / hard_x3 | 1,6319 | 1,1851 | 1,010 | −2,988 | 94 % |
| squared_error / sqrt_y | 1,6125 | 1,2065 | 1,064 | −3,208 | 97 % |
| huber / uniform | 1,5774 | 1,0707 | 0,689 | −4,300 | 100 % |
| huber / hard_x1.5 | 1,5620 | 1,0860 | 0,764 | −3,844 | 99 % |
| huber / hard_x2 | 1,5706 | 1,1055 | 0,824 | −3,521 | 97 % |
| huber / hard_x3 | 1,6156 | 1,1549 | 0,932 | −3,174 | 95 % |
| huber / sqrt_y | 1,5885 | 1,1715 | 0,979 | −3,452 | 98 % |

**Segmentos del elegido** (sesgo = predicho − real):

| Segmento | CV n | CV MAE | CV RMSE | CV sesgo | CV % subest. | Test n | Test MAE | Test RMSE | Test sesgo | Test % subest. |
|---|---|---|---|---|---|---|---|---|---|---|
| 1–2 | 2.007 | 0,782 | 1,034 | +0,672 | 16 % | 512 | 0,743 | 0,922 | +0,626 | 16 % |
| 3–5 | 665 | 1,202 | 1,420 | −0,913 | 83 % | 157 | 1,193 | 1,403 | −0,873 | 83 % |
| 6–10 | 194 | 3,915 | 4,238 | −3,915 | 100 % | 46 | 3,455 | 3,904 | −3,437 | 98 % |

Test (715 filas, 68 estudiantes, recortado): RMSE 1,4219, MAE 1,0164, R² 0,3708, sesgo +0,035 (LinearRegression 1,4568; Dummy media 1,7939; Dummy mediana 1,8091). Importancia por permutación fuera de fold (aumento de RMSE): `difficulty` 0,206, `accuracy` 0,202, `average_attempts` 0,050, `average_time_seconds` 0,017; el resto < 0,005.

### Comparación v1 frente a v2 (`compare.py`)

`python -m machine_learning.adaptive_model.compare` carga ambas versiones con `AdaptivePredictor` (verifica el hash), las evalúa sobre el test v1 y el test v2 y escribe `../reports/comparisons/adaptive_v1_vs_v2.{json,md}` (determinista, sin marcas de tiempo). **La v1 se entrenó con la distribución del generador v1**; el test v2 no existía para ella.

| Conjunto | Versión | RMSE | MAE | R² | Sesgo 6–10 | % subest. 6–10 | MAE 1–2 |
|---|---|---|---|---|---|---|---|
| test v1 (147 filas) | v1 | 1,9201 | 1,2025 | 0,2616 | −5,276 | 100 % | 0,654 |
| test v1 | v2 | 1,9146 | 1,2357 | 0,2658 | −5,116 | 100 % | 0,729 |
| test v2 (715 filas) | v1 | 1,6356 | 1,1050 | 0,1676 | −4,596 | 100 % | 0,757 |
| test v2 | v2 | 1,4219 | 1,0164 | 0,3708 | −3,437 | 98 % | 0,743 |

CV de los hiperparámetros de la v1 reentrenados con el train v2: RMSE 1,5870, MAE 1,0746, R² 0,2520 (la mejora sobre la v1 viene sobre todo de los datos; la nueva configuración añade −0,031 de RMSE).

**Criterios de promoción §5:** cumple los cuatro (RMSE de CV mejor que todos los baselines; menor RMSE que la v1 en ambos test; menos subestimación en 6–10 en ambos; MAE 1–2 a lo sumo +11,5 % en el test v1 y −1,8 % en el test v2, dentro del 25 %). Matiz: en el test v1 las mejoras son marginales (RMSE −0,006, sesgo 6–10 +0,16) y el MAE global empeora (+0,033). La decisión de promover corresponde al responsable de la fase.

### Comandos v2 (desde la raíz del repo)

```powershell
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.generate_dataset     # 340 estudiantes, seed 42
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.preprocessing        # split + reporte v2 + separabilidad
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.train --version 2.0.0   # ~2 min; --quick para pruebas
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.evaluate --version 2.0.0
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.compare
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q -k "adaptive or model_versions"
```

### Limitaciones v2

- Datos **sintéticos**; las conclusiones (incluido el techo de Bayes) dependen de los supuestos del generador.
- La cola alta sigue **subestimada** (−3,4 en test): en parte es irreducible (el oráculo también subestima −2,7) y en parte falta información en las features (forma diaria no observable). La ponderación la reduce, pero a costa del RMSE global y del segmento 1–2.
- Objetivo **censurado en 10**.
- La predicción no implica ninguna recompensa.

---

Las secciones siguientes describen la **v1 (Fase 2 y Fase 3)** y se conservan como referencia histórica. Las columnas y la prevención de fugas siguen valiendo para la v2; los parámetros del generador y las cifras son los de la v1.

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
