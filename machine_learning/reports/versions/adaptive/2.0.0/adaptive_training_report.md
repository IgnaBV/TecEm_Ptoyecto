# Reporte de entrenamiento: motor adaptativo v2.0.0

> **DATOS SINTÉTICOS (generador v2).** Todas las cifras proceden de una simulación, no de estudiantes reales. La predicción de intentos **no** implica ninguna recompensa. Este reporte NO promueve el modelo: la promoción es un paso explícito (`manage_models promote`).

Convención: error = predicho − real (sesgo negativo = subestimación). Métricas sobre la predicción recortada a [1, 10] y **sin ponderar**. Desviaciones con ddof=1.

## Resumen

| Indicador | Valor |
|---|---|
| Modelo elegido | GradientBoostingRegressor (`gbr_squared_error_uniform_02`) |
| Hiperparámetros | learning_rate=0.03, loss=squared_error, max_depth=2, min_samples_leaf=40, n_estimators=200, random_state=42, subsample=0.8 |
| Pesos en fit | uniform: w = 1 para todas las filas |
| Features | missions_completed, accuracy, average_attempts, average_time_seconds, current_streak, difficulty, progress_rate |
| RMSE CV (media ± desv.) | 1.5560 ± 0.1167 |
| MAE CV | 1.0914 ± 0.0803 |
| R² CV | 0.2810 ± 0.0332 |
| Supera a todos los baselines en RMSE CV | sí |
| Test RMSE / MAE / R² (recortado) | 1.4219 / 1.0164 / 0.3708 |
| Test sesgo (recortado) | 0.0354 |
| Artefacto (sha256) | `adaptive_model.joblib` `d00e2e7f61ae0252…` |

**Cola alta en test:** En 6-10 (n=46) el sesgo medio es -3.437 intentos (media real 7.52, media predicha 4.08; 98% de filas subestimadas): el modelo SUBESTIMA la cola alta.

## Baselines y referencia (CV)

| Modelo | RMSE | MAE | R² |
|---|---|---|---|
| dummy_median | 1.8660 ± 0.1688 | 1.1903 ± 0.0799 | -0.0310 ± 0.0198 |
| dummy_mean | 1.8437 ± 0.1468 | 1.3165 ± 0.0517 | -0.0080 ± 0.0117 |
| linear_regression | 1.5588 ± 0.1124 | 1.0908 ± 0.0818 | 0.2780 ± 0.0370 |
| Mejor GBR uniforme (`gbr_squared_error_uniform_02`) | 1.5560 ± 0.1167 | 1.0914 ± 0.0803 | 0.2810 ± 0.0332 |
| **Elegido** (`gbr_squared_error_uniform_02`) | 1.5560 ± 0.1167 | 1.0914 ± 0.0803 | 0.2810 ± 0.0332 |

## Regla de selección

Se elige el candidato (LinearRegression o cualquier GBR, con o sin pesos) con la MENOR RMSE media de CV (GroupKFold 5 por student_id, predicción recortada a [1, 10], sin ponderar), siempre que: (a) su MAE medio de CV no supere en más de un 5 % al del mejor GBR uniforme, y (b) su MAE fuera de fold en el segmento 1-2 no supere en más de un 25 % al del mejor GBR uniforme. 'Mejor GBR uniforme' = GBR sin pesos con menor RMSE de CV (cualquier loss). Los Dummy son baselines y no son candidatos. En empate gana el primero en el orden del grid (determinista).

- Referencia (mejor GBR uniforme): `gbr_squared_error_uniform_02`; MAE CV 1.0914, MAE 1-2 fuera de fold 0.7815.
- Umbrales: MAE CV ≤ 1.1459; MAE 1-2 ≤ 0.9769.
- Candidatos 161, elegibles 81. Elegido: `gbr_squared_error_uniform_02`.
- Menor RMSE sin restricciones: `gbr_squared_error_uniform_02` (RMSE 1.5560, MAE 1.0914, MAE 1-2 0.7815); las restricciones no cambiaron la elección.

## Configuración

- Validación: GroupKFold(n_splits=5) por student_id, mismas particiones para todo. Semilla 42. Todas las métricas sobre predicción recortada a [1, 10], sin ponderar.
- Losses: ['squared_error', 'huber']; esquemas de pesos (solo en fit): `uniform` (w = 1 para todas las filas); `hard_x1.5` (w = 1 si y <= 5; w = 1.5 si y >= 6); `hard_x2` (w = 1 si y <= 5; w = 2 si y >= 6); `hard_x3` (w = 1 si y <= 5; w = 3 si y >= 6); `sqrt_y` (w = sqrt(y) (proporcional suavizado: 1 -> 1, 4 -> 2, 9 -> 3))
- Grid de GBR por loss y esquema (16 combinaciones): `n_estimators` ∈ [200, 500]; `learning_rate` ∈ [0.03, 0.1]; `max_depth` ∈ [2, 3]; `min_samples_leaf` ∈ [10, 40]; `subsample` ∈ [0.8]
- Candidatos: 163 (160 GBR); ajustes de CV: 815.

### Particiones

| Fold | Filas train | Filas val | Estud. train | Estud. val | Compartidos | Val con y≥6 |
|---|---|---|---|---|---|---|
| 0 | 2295 | 571 | 218 | 54 | 0 | 37 |
| 1 | 2295 | 571 | 218 | 54 | 0 | 48 |
| 2 | 2289 | 577 | 217 | 55 | 0 | 41 |
| 3 | 2289 | 577 | 217 | 55 | 0 | 28 |
| 4 | 2296 | 570 | 218 | 54 | 0 | 40 |

## Mejor configuración por loss × pesos (CV)

| Loss / pesos | Hiperparámetros | RMSE | MAE | R² | MAE 1-2 | Sesgo 6-10 | % subest. 6-10 |
|---|---|---|---|---|---|---|---|
| squared_error / uniform | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.5560 ± 0.1167 | 1.0914 | 0.2810 | 0.782 | -3.915 | 100% |
| squared_error / hard_x1.5 | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.5614 ± 0.1122 | 1.1127 | 0.2754 | 0.848 | -3.592 | 98% |
| squared_error / hard_x2 | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.5788 ± 0.1083 | 1.1358 | 0.2585 | 0.908 | -3.343 | 98% |
| squared_error / hard_x3 | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.6319 ± 0.1049 | 1.1851 | 0.2066 | 1.010 | -2.988 | 94% |
| squared_error / sqrt_y | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.6125 ± 0.1055 | 1.2065 | 0.2260 | 1.064 | -3.208 | 97% |
| huber / uniform | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.5774 ± 0.1176 | 1.0707 | 0.2612 | 0.689 | -4.300 | 100% |
| huber / hard_x1.5 | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.5620 ± 0.1147 | 1.0860 | 0.2752 | 0.764 | -3.844 | 99% |
| huber / hard_x2 | learning_rate=0.03, max_depth=2, min_samples_leaf=40, n_estimators=200, subsample=0.8 | 1.5706 ± 0.1093 | 1.1055 | 0.2663 | 0.824 | -3.521 | 97% |
| huber / hard_x3 | learning_rate=0.03, max_depth=2, min_samples_leaf=10, n_estimators=200, subsample=0.8 | 1.6156 ± 0.1048 | 1.1549 | 0.2224 | 0.932 | -3.174 | 95% |
| huber / sqrt_y | learning_rate=0.03, max_depth=2, min_samples_leaf=10, n_estimators=200, subsample=0.8 | 1.5885 ± 0.1088 | 1.1715 | 0.2493 | 0.979 | -3.452 | 98% |

## Métricas por segmento en CV (fuera de fold)

### Elegido (`gbr_squared_error_uniform_02`)

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 2007 | 0.782 | 1.034 | 0.672 | 16% | 1.37 | 2.04 |
| 3-5 | 665 | 1.202 | 1.420 | -0.913 | 83% | 3.58 | 2.66 |
| 6-10 | 194 | 3.915 | 4.238 | -3.915 | 100% | 7.69 | 3.77 |

### Mejor GBR uniforme (`gbr_squared_error_uniform_02`)

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 2007 | 0.782 | 1.034 | 0.672 | 16% | 1.37 | 2.04 |
| 3-5 | 665 | 1.202 | 1.420 | -0.913 | 83% | 3.58 | 2.66 |
| 6-10 | 194 | 3.915 | 4.238 | -3.915 | 100% | 7.69 | 3.77 |

### dummy_median

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 2007 | 0.628 | 0.792 | 0.628 | 0% | 1.37 | 2.00 |
| 3-5 | 665 | 1.576 | 1.738 | -1.576 | 100% | 3.58 | 2.00 |
| 6-10 | 194 | 5.686 | 5.909 | -5.686 | 100% | 7.69 | 2.00 |

### dummy_mean

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 2007 | 0.940 | 1.058 | 0.940 | 0% | 1.37 | 2.31 |
| 3-5 | 665 | 1.267 | 1.463 | -1.267 | 100% | 3.58 | 2.31 |
| 6-10 | 194 | 5.380 | 5.616 | -5.380 | 100% | 7.69 | 2.31 |

### linear_regression

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 2007 | 0.817 | 1.075 | 0.691 | 14% | 1.37 | 2.06 |
| 3-5 | 665 | 1.063 | 1.296 | -0.831 | 81% | 3.58 | 2.74 |
| 6-10 | 194 | 4.020 | 4.282 | -4.010 | 99% | 7.69 | 3.68 |

## Test (715 filas, 68 estudiantes; evaluación única)

| Modelo | RMSE | MAE | R² | Sesgo |
|---|---|---|---|---|
| Elegido (crudo) | 1.4219 | 1.0164 | 0.3708 | 0.0354 |
| Elegido (recortado) | 1.4219 | 1.0164 | 0.3708 | 0.0354 |
| dummy_median | 1.8091 | 1.1608 | -0.0184 | -0.2434 |
| dummy_mean | 1.7939 | 1.2952 | -0.0014 | 0.0675 |
| linear_regression | 1.4568 | 1.0410 | 0.3395 | 0.0522 |
| best_uniform_gbr | 1.4219 | 1.0164 | 0.3708 | 0.0354 |

### Segmentos en test (elegido)

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 512 | 0.743 | 0.922 | 0.626 | 16% | 1.36 | 1.99 |
| 3-5 | 157 | 1.193 | 1.403 | -0.873 | 83% | 3.58 | 2.71 |
| 6-10 | 46 | 3.455 | 3.904 | -3.437 | 98% | 7.52 | 4.08 |

### Segmentos en test (mejor GBR uniforme)

| Segmento | n | MAE | RMSE | Sesgo | % subestimado | Media real | Media predicha |
|---|---|---|---|---|---|---|---|
| 1-2 | 512 | 0.743 | 0.922 | 0.626 | 16% | 1.36 | 1.99 |
| 3-5 | 157 | 1.193 | 1.403 | -0.873 | 83% | 3.58 | 2.71 |
| 6-10 | 46 | 3.455 | 3.904 | -3.437 | 98% | 7.52 | 4.08 |

### Errores por perfil y dificultad (test, elegido)

| Segmento | n | MAE | RMSE | Sesgo | % subest. |
|---|---|---|---|---|---|
| perfil principiante | 245 | 1.318 | 1.808 | -0.024 | 35% |
| perfil intermedio | 300 | 0.872 | 1.204 | 0.108 | 36% |
| perfil avanzado | 170 | 0.837 | 1.112 | -0.007 | 38% |
| difficulty 1 | 46 | 0.643 | 1.192 | 0.054 | 24% |
| difficulty 2 | 159 | 0.889 | 1.246 | 0.002 | 34% |
| difficulty 3 | 279 | 0.982 | 1.336 | 0.049 | 35% |
| difficulty 4 | 179 | 1.118 | 1.577 | 0.111 | 39% |
| difficulty 5 | 52 | 1.569 | 1.914 | -0.211 | 44% |

### Real frente a predicho (test)

| Real | n | Pred. media | Pred. mín | Pred. máx |
|---|---|---|---|---|
| 1 | 328 | 1.87 | 1.05 | 4.28 |
| 2 | 184 | 2.19 | 1.08 | 5.97 |
| 3 | 88 | 2.46 | 1.29 | 5.54 |
| 4 | 47 | 2.98 | 1.50 | 6.79 |
| 5 | 22 | 3.10 | 1.71 | 5.66 |
| 6 | 21 | 3.53 | 1.76 | 5.82 |
| 7 | 8 | 3.82 | 2.03 | 7.42 |
| 8 | 2 | 4.76 | 3.05 | 6.46 |
| 9 | 2 | 3.36 | 2.86 | 3.86 |
| 10 | 13 | 5.15 | 2.62 | 7.01 |

## Importancia por permutación

| Feature | CV fuera de fold (aumento de RMSE) | Test (descriptiva) |
|---|---|---|
| difficulty | 0.2057 ± 0.0105 | 0.1790 |
| accuracy | 0.2024 ± 0.0281 | 0.2471 |
| average_attempts | 0.0504 ± 0.0178 | 0.0954 |
| average_time_seconds | 0.0165 ± 0.0137 | 0.0243 |
| current_streak | 0.0041 ± 0.0034 | 0.0042 |
| progress_rate | 0.0025 ± 0.0033 | 0.0009 |
| missions_completed | 0.0011 ± 0.0020 | 0.0014 |

## Tiempos

CV 127.7 s · permutación CV 2.7 s · evaluación test 0.7 s · total 131.5 s (n_jobs=-1).

## Limitaciones

- Datos SINTÉTICOS (generador v2): el modelo se entrenó y evaluó con una simulación, no con estudiantes reales; las métricas dependen de los supuestos del generador.
- El objetivo está censurado en 10: un 10 significa '10 o más intentos'.
- Hay ruido irreducible: incluso el predictor oráculo con el estado latente completo subestima en media el segmento 6-10 (ver el reporte del dataset v2).
- No hay validación con estudiantes reales; las métricas pueden no trasladarse a producción.
- La predicción de intentos no implica ninguna recompensa: la política de recompensas es un servicio posterior e independiente.
- La cola alta (6-10 intentos) sigue siendo minoritaria (194 filas en train, 46 en test).
