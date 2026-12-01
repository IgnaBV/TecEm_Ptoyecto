# Reporte de entrenamiento: motor adaptativo

> **DATOS SINTÉTICOS.** Todas las cifras proceden de una simulación, no de estudiantes reales. La predicción de intentos **no** implica ninguna recompensa: la política de recompensas es posterior.

Convención: error = predicho − real (un sesgo negativo = subestimación). Desviaciones con ddof=1.

## Resumen

| Indicador | Valor |
|---|---|
| Modelo elegido | GradientBoostingRegressor (`gradient_boosting_regressor`), variante B |
| Hiperparámetros | learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100 |
| Features | missions_completed, accuracy, average_attempts, average_time_seconds, current_streak, difficulty, progress_rate |
| MAE CV (media ± desv.) | 1.1087 ± 0.0780 |
| RMSE CV | 1.6586 ± 0.1994 |
| R² CV | 0.1247 ± 0.0239 |
| MAE CV Dummy (mediana) | 1.1091 ± 0.1063 |
| MAE CV LinearRegression | 1.1804 ± 0.1244 |
| MAE CV mejor GBR | 1.1087 ± 0.0780 |
| GBR supera a LR en CV | sí |
| Cordura: MAE CV elegido ≤ Dummy | sí |
| Elegido − Dummy, MAE CV por fold (media ± desv.) | -0.0003 ± 0.0621; gana 2 de 5 folds |
| Elegido − Dummy, RMSE CV medio | -0.4345 |
| Test MAE crudo / recortado | 1.2044 / 1.2025 |
| Test RMSE crudo / recortado | 1.9202 / 1.9201 |
| Test R² crudo / recortado | 0.2616 / 0.2616 |
| Test MedAE crudo / recortado | 0.7124 / 0.7124 |
| Test MAE Dummy (recortado) | 1.3197 |
| ranking_percentile | excluida (B) |

**Decisión sobre `ranking_percentile`:** A no mejora a B de forma clara (mejora media -0.0064 de MAE = -0.58%; desviación de las diferencias 0.0089; A gana 0 de 5 folds). Se elige B y se excluye ranking_percentile para evitar el ciclo ranking -> recompensas -> ranking -> predicción.

**Cola alta:** En 6-10 (n=14) el sesgo medio es -5.276 intentos (media real 8.36, media predicha 3.08; 100% de filas subestimadas): el modelo SUBESTIMA la cola alta.

## Configuración

- Validación: GroupKFold(n_splits=5) por student_id, mismas particiones para todo. Métrica de selección: mae (neg_mean_absolute_error). Semilla 42.
- Grid de GBR (48 combinaciones): `n_estimators` ∈ [100, 300]; `learning_rate` ∈ [0.03, 0.1]; `max_depth` ∈ [2, 3]; `min_samples_leaf` ∈ [5, 20]; `loss` ∈ ['squared_error', 'absolute_error', 'huber'].
- Ajustes en CV: 500 (sin contar importancias ni los tramos por `loss`).
- Nota sobre `absolute_error`: loss='absolute_error' estima la mediana condicional. Con un objetivo muy asimétrico (mediana 1, media ~2.1) tiende a predecir valores bajos y a subestimar la cola alta (6-10), aunque minimice el MAE. Ver oof_bias_by_target_bin_best_gbr_per_loss y test.segments.
- Configuraciones degeneradas: Una configuración es DEGENERADA si en todos los folds predice una constante (desviación de sus predicciones < 1e-9). Equivale al Dummy y no usa las features, así que no puede representar al GBR ni servir para comparar variantes de features.
  - Variante A, configuraciones degeneradas por `loss`: absolute_error=16, huber=0, squared_error=0.
  - Variante B, configuraciones degeneradas por `loss`: huber=0, absolute_error=16, squared_error=0.

### Particiones (iguales para todos los modelos y variantes)

| Fold | Filas train | Filas val | Estud. train | Estud. val | Compartidos | Val con y≥6 |
|---|---|---|---|---|---|---|
| 0 | 500 | 120 | 52 | 12 | 0 | 4 |
| 1 | 495 | 125 | 51 | 13 | 0 | 7 |
| 2 | 495 | 125 | 51 | 13 | 0 | 5 |
| 3 | 495 | 125 | 51 | 13 | 0 | 7 |
| 4 | 495 | 125 | 51 | 13 | 0 | 11 |

## Validación cruzada por modelo y variante

| Var. | Modelo | MAE | RMSE | R² | MedAE | Sesgo | MAE recortado |
|---|---|---|---|---|---|---|---|
| A | dummy_median | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | -1.1091 ± 0.1063 | 1.1091 ± 0.1063 |
| A | linear_regression | 1.1829 ± 0.1176 | 1.6610 ± 0.1872 | 0.1189 ± 0.0743 | 0.8772 ± 0.1219 | 0.0131 ± 0.1157 | 1.1682 ± 0.1207 |
| A | gradient_boosting_regressor | 1.1152 ± 0.0805 | 1.6667 ± 0.2093 | 0.1170 ± 0.0189 | 0.7043 ± 0.0650 | -0.2183 ± 0.1730 | 1.1145 ± 0.0795 |
| B | dummy_median | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | -1.1091 ± 0.1063 | 1.1091 ± 0.1063 |
| B | linear_regression | 1.1804 ± 0.1244 | 1.6597 ± 0.1908 | 0.1206 ± 0.0744 | 0.8880 ± 0.1090 | 0.0129 ± 0.1126 | 1.1662 ± 0.1271 |
| B | gradient_boosting_regressor | 1.1087 ± 0.0780 | 1.6586 ± 0.1994 | 0.1247 ± 0.0239 | 0.7123 ± 0.0609 | -0.2088 ± 0.1683 | 1.1068 ± 0.0780 |

### Variante A: 8 features (incluye ranking_percentile)

Mejor GBR no degenerado: learning_rate=0.03, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=300 (16 de 48 configuraciones degeneradas).
Mejor del grid incluyendo degeneradas: learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100, MAE 1.1091, degenerada = True.

Mejor configuración por `loss`:

| loss | Hiperparámetros | MAE CV | RMSE CV | R² CV | Degenerada |
|---|---|---|---|---|---|
| absolute_error | learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | sí (16 degeneradas con este loss) |
| huber | learning_rate=0.03, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=300 | 1.1152 ± 0.0805 | 1.6667 ± 0.2093 | 0.1170 ± 0.0189 | no (0 degeneradas con este loss) |
| squared_error | learning_rate=0.03, loss=squared_error, max_depth=2, min_samples_leaf=20, n_estimators=300 | 1.1657 ± 0.0734 | 1.6560 ± 0.1731 | 0.1240 ± 0.0495 | no (0 degeneradas con este loss) |

Sesgo fuera de fold (CV sobre train, predicción recortada) por tramo del objetivo:

| Modelo | 1–2 | 3–5 | 6–10 |
|---|---|---|---|
| dummy_median | n=467: MAE 0.274, sesgo -0.274 | n=119: MAE 2.773, sesgo -2.773 | n=34: MAE 6.765, sesgo -6.765 |
| linear_regression | n=467: MAE 0.833, sesgo 0.744 | n=119: MAE 1.430, sesgo -1.392 | n=34: MAE 4.864, sesgo -4.864 |
| gradient_boosting_regressor | n=467: MAE 0.666, sesgo 0.521 | n=119: MAE 1.706, sesgo -1.698 | n=34: MAE 5.208, sesgo -5.208 |
| GBR mejor loss=absolute_error | n=467: MAE 0.274, sesgo -0.274 | n=119: MAE 2.773, sesgo -2.773 | n=34: MAE 6.765, sesgo -6.765 |
| GBR mejor loss=huber | n=467: MAE 0.666, sesgo 0.521 | n=119: MAE 1.706, sesgo -1.698 | n=34: MAE 5.208, sesgo -5.208 |
| GBR mejor loss=squared_error | n=467: MAE 0.822, sesgo 0.711 | n=119: MAE 1.499, sesgo -1.406 | n=34: MAE 4.708, sesgo -4.708 |

Top 10 del grid por MAE en CV:

| Hiperparámetros | MAE | RMSE | R² | MedAE | Degen. |
|---|---|---|---|---|---|
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=20, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=20, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=5, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=20, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=20, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.1, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.1, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |

### Variante B: 7 features (sin ranking_percentile)

Mejor GBR no degenerado: learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100 (16 de 48 configuraciones degeneradas).
Mejor del grid incluyendo degeneradas: learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100, MAE 1.1087, degenerada = False.

Mejor configuración por `loss`:

| loss | Hiperparámetros | MAE CV | RMSE CV | R² CV | Degenerada |
|---|---|---|---|---|---|
| huber | learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100 | 1.1087 ± 0.0780 | 1.6586 ± 0.1994 | 0.1247 ± 0.0239 | no (0 degeneradas con este loss) |
| absolute_error | learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | sí (16 degeneradas con este loss) |
| squared_error | learning_rate=0.03, loss=squared_error, max_depth=2, min_samples_leaf=20, n_estimators=300 | 1.1549 ± 0.0739 | 1.6517 ± 0.1656 | 0.1273 ± 0.0627 | no (0 degeneradas con este loss) |

Sesgo fuera de fold (CV sobre train, predicción recortada) por tramo del objetivo:

| Modelo | 1–2 | 3–5 | 6–10 |
|---|---|---|---|
| dummy_median | n=467: MAE 0.274, sesgo -0.274 | n=119: MAE 2.773, sesgo -2.773 | n=34: MAE 6.765, sesgo -6.765 |
| linear_regression | n=467: MAE 0.831, sesgo 0.743 | n=119: MAE 1.427, sesgo -1.393 | n=34: MAE 4.867, sesgo -4.867 |
| gradient_boosting_regressor | n=467: MAE 0.667, sesgo 0.524 | n=119: MAE 1.679, sesgo -1.667 | n=34: MAE 5.156, sesgo -5.156 |
| GBR mejor loss=huber | n=467: MAE 0.667, sesgo 0.524 | n=119: MAE 1.679, sesgo -1.667 | n=34: MAE 5.156, sesgo -5.156 |
| GBR mejor loss=absolute_error | n=467: MAE 0.274, sesgo -0.274 | n=119: MAE 2.773, sesgo -2.773 | n=34: MAE 6.765, sesgo -6.765 |
| GBR mejor loss=squared_error | n=467: MAE 0.812, sesgo 0.703 | n=119: MAE 1.474, sesgo -1.386 | n=34: MAE 4.713, sesgo -4.713 |

Top 10 del grid por MAE en CV:

| Hiperparámetros | MAE | RMSE | R² | MedAE | Degen. |
|---|---|---|---|---|---|
| learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100 | 1.1087 ± 0.0780 | 1.6586 ± 0.1994 | 0.1247 ± 0.0239 | 0.7123 ± 0.0609 | no |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=20, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=2, min_samples_leaf=20, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=5, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=20, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.03, loss=absolute_error, max_depth=3, min_samples_leaf=20, n_estimators=300 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |
| learning_rate=0.1, loss=absolute_error, max_depth=2, min_samples_leaf=5, n_estimators=100 | 1.1091 ± 0.1063 | 2.0931 ± 0.2522 | -0.3939 ± 0.0304 | 0.0000 ± 0.0000 | sí |

## Comparación A/B de `ranking_percentile` (pareada por fold)

Regla: Se usa A (con ranking_percentile) solo si la mejora media de MAE de A sobre B, comparando el mejor modelo QUE USA LAS FEATURES de cada variante (LR o GBR no degenerado; el Dummy y los GBR constantes no usan features y no informan sobre ranking_percentile), con las mismas particiones, es >= 1 desviación estándar de las diferencias por fold Y >= 2 % del MAE de B. Si no, se elige B.

Mejor de A: `gradient_boosting_regressor` (learning_rate=0.03, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=300), MAE 1.1152. Mejor de B: `gradient_boosting_regressor` (learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100), MAE 1.1087.

| Fold | MAE A | MAE B | A − B |
|---|---|---|---|
| 0 | 1.0614 | 1.0583 | 0.0031 |
| 1 | 1.0142 | 1.0137 | 0.0005 |
| 2 | 1.1299 | 1.1269 | 0.0029 |
| 3 | 1.1477 | 1.1255 | 0.0222 |
| 4 | 1.2226 | 1.2191 | 0.0036 |

Diferencia media A − B: 0.0064 (desv. 0.0089); A gana 0 folds, B gana 5. Mejora relativa de A: -0.58%. Criterios: ≥1 desv. = False, ≥2 % = False.

**Decisión: variante B.** A no mejora a B de forma clara (mejora media -0.0064 de MAE = -0.58%; desviación de las diferencias 0.0089; A gana 0 de 5 folds). Se elige B y se excluye ranking_percentile para evitar el ciclo ranking -> recompensas -> ranking -> predicción.

Por algoritmo (mismo algoritmo en A y B):

| Modelo | Media A − B | Desv. | Folds A mejor | Folds B mejor |
|---|---|---|---|---|
| dummy_median | 0.0000 | 0.0000 | 0 | 0 |
| linear_regression | 0.0026 | 0.0099 | 3 | 2 |
| gradient_boosting_regressor | 0.0064 | 0.0089 | 0 | 5 |

Control con los mismos hiperparámetros de GBR en A y B (no interviene en la decisión):

| Hiperparámetros | Media A − B | Desv. | Folds A mejor | Folds B mejor |
|---|---|---|---|---|
| params_best_of_A: learning_rate=0.03, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=300 | 0.0047 | 0.0127 | 2 | 3 |
| params_best_of_B: learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100 | 0.0065 | 0.0115 | 1 | 4 |

Importancia por permutación fuera de muestra (CV, validación de cada fold; aumento de MAE):

- Variante A, gradient_boosting_regressor: `difficulty` 0.1206 ± 0.0219, `average_time_seconds` 0.0648 ± 0.0239, `accuracy` 0.0430 ± 0.0183, `average_attempts` 0.0217 ± 0.0105, `ranking_percentile` 0.0204 ± 0.0151, `missions_completed` 0.0040 ± 0.0054, `progress_rate` 0.0040 ± 0.0047, `current_streak` -0.0032 ± 0.0052
- Variante B, gradient_boosting_regressor: `difficulty` 0.1293 ± 0.0251, `average_time_seconds` 0.0786 ± 0.0365, `accuracy` 0.0643 ± 0.0203, `average_attempts` 0.0178 ± 0.0088, `missions_completed` 0.0064 ± 0.0045, `progress_rate` 0.0036 ± 0.0039, `current_streak` -0.0046 ± 0.0045

## Evaluación final en test (única, tras la selección)

147 filas, 16 estudiantes.

| Predicción | MAE | RMSE | R² | MedAE | Sesgo |
|---|---|---|---|---|---|
| Cruda | 1.2044 | 1.9202 | 0.2616 | 0.7124 | -0.2856 |
| Recortada [1, 10] | 1.2025 | 1.9201 | 0.2616 | 0.7124 | -0.2837 |

Predicciones recortadas: 2 de 147; rango crudo [0.7493, 4.2089].

### Comparación de modelos en test (descriptiva)

| Var. | Modelo | MAE crudo / recort. | RMSE crudo / recort. | R² crudo / recort. | MedAE crudo / recort. | Sesgo crudo / recort. |
|---|---|---|---|---|---|---|
| A | dummy_median | 1.3197 / 1.3197 | 2.5951 / 2.5951 | -0.3488 / -0.3488 | 0.0000 / 0.0000 | -1.3197 / -1.3197 |
| A | linear_regression | 1.2672 / 1.2443 | 1.9206 / 1.9157 | 0.2612 / 0.2650 | 0.8186 / 0.7718 | -0.1195 / -0.0966 |
| A | gradient_boosting_regressor | 1.2139 / 1.2117 | 1.9526 / 1.9525 | 0.2364 / 0.2365 | 0.6952 / 0.6952 | -0.3097 / -0.3075 |
| B | dummy_median | 1.3197 / 1.3197 | 2.5951 / 2.5951 | -0.3488 / -0.3488 | 0.0000 / 0.0000 | -1.3197 / -1.3197 |
| B | linear_regression | 1.2686 / 1.2494 | 1.9221 / 1.9182 | 0.2600 / 0.2631 | 0.8157 / 0.8145 | -0.1018 / -0.0826 |
| B | gradient_boosting_regressor | 1.2044 / 1.2025 | 1.9202 / 1.9201 | 0.2616 / 0.2616 | 0.7124 / 0.7124 | -0.2856 / -0.2837 |

### Real frente a predicho (recortado)

| Real | n | Media pred. | Desv. pred. | Mín. | Máx. | Media cruda |
|---|---|---|---|---|---|---|
| 1 | 76 | 1.725 | 0.482 | 1.000 | 3.004 | 1.721 |
| 2 | 37 | 2.132 | 0.593 | 1.160 | 3.170 | 2.132 |
| 3 | 10 | 2.226 | 0.590 | 1.489 | 3.571 | 2.226 |
| 4 | 6 | 2.443 | 0.599 | 1.671 | 3.469 | 2.443 |
| 5 | 4 | 2.309 | 0.572 | 1.748 | 3.078 | 2.309 |
| 6 | 3 | 2.444 | 0.202 | 2.221 | 2.612 | 2.444 |
| 7 | 2 | 3.139 | 0.025 | 3.121 | 3.156 | 3.139 |
| 8 | 2 | 3.236 | 0.153 | 3.128 | 3.344 | 3.236 |
| 9 | 1 | 2.642 | — | 2.642 | 2.642 | 2.642 |
| 10 | 6 | 3.402 | 0.439 | 2.995 | 4.209 | 3.402 |

Muestra de filas:

| student_id | session_id | perfil | dific. | real | crudo | recortado |
|---|---|---|---|---|---|---|
| S001 | S001-10 | intermedio | 2 | 1 | 1.168 | 1.168 |
| S005 | S005-02 | avanzado | 3 | 1 | 1.269 | 1.269 |
| S005 | S005-09 | avanzado | 3 | 1 | 1.063 | 1.063 |
| S011 | S011-03 | principiante | 2 | 1 | 1.652 | 1.652 |
| S013 | S013-02 | principiante | 3 | 2 | 2.061 | 2.061 |
| S023 | S023-08 | avanzado | 2 | 2 | 1.502 | 1.502 |
| S031 | S031-04 | principiante | 1 | 1 | 2.110 | 2.110 |
| S032 | S032-03 | intermedio | 4 | 6 | 2.612 | 2.612 |
| S034 | S034-02 | avanzado | 4 | 1 | 1.532 | 1.532 |
| S036 | S036-08 | avanzado | 4 | 6 | 2.500 | 2.500 |
| S046 | S046-06 | intermedio | 4 | 1 | 2.719 | 2.719 |
| S068 | S068-10 | principiante | 3 | 10 | 3.040 | 3.040 |
| S069 | S069-07 | intermedio | 2 | 1 | 1.755 | 1.755 |
| S069 | S069-11 | intermedio | 3 | 1 | 2.221 | 2.221 |
| S071 | S071-04 | intermedio | 2 | 1 | 1.562 | 1.562 |

### Residuos (predicho recortado − real)

Media -0.2837, desv. 1.9055, mín. -7.0048, máx. 2.0043.

| Percentil | 1 | 5 | 10 | 25 | 50 | 75 | 90 | 95 | 99 |
|---|---|---|---|---|---|---|---|---|---|
| Error | -6.845 | -4.807 | -3.077 | -0.537 | 0.312 | 0.755 | 1.196 | 1.469 | 1.768 |

| Intervalo | n |
|---|---|
| (-inf, -5] | 7 |
| (-5, -3] | 8 |
| (-3, -2] | 3 |
| (-2, -1] | 8 |
| (-1, -0.5] | 12 |
| (-0.5, 0.5] | 43 |
| (0.5, 1] | 42 |
| (1, 2] | 23 |
| (2, 3] | 1 |
| (3, 5] | 0 |
| (5, inf] | 0 |

### Errores por segmento (predicción recortada)

**Perfil (solo análisis)**

| Segmento | n | Media real | Media pred. | MAE | Sesgo | % subestimado |
|---|---|---|---|---|---|---|
| principiante | 42 | 3.095 | 2.331 | 1.778 | -0.764 | 43% |
| intermedio | 61 | 2.295 | 2.091 | 1.125 | -0.204 | 38% |
| avanzado | 44 | 1.614 | 1.677 | 0.760 | 0.064 | 23% |

**Dificultad**

| Segmento | n | Media real | Media pred. | MAE | Sesgo | % subestimado |
|---|---|---|---|---|---|---|
| 1 | 8 | 1.125 | 1.590 | 0.618 | 0.465 | 12% |
| 2 | 39 | 1.436 | 1.651 | 0.676 | 0.215 | 26% |
| 3 | 60 | 2.233 | 1.933 | 1.088 | -0.300 | 42% |
| 4 | 36 | 3.333 | 2.616 | 1.894 | -0.717 | 33% |
| 5 | 4 | 5.500 | 3.004 | 2.996 | -2.496 | 75% |

**Tramo del objetivo**

| Segmento | n | Media real | Media pred. | MAE | Sesgo | % subestimado |
|---|---|---|---|---|---|---|
| 1-2 | 113 | 1.327 | 1.858 | 0.654 | 0.531 | 16% |
| 3-5 | 20 | 3.700 | 2.308 | 1.449 | -1.392 | 95% |
| 6-10 | 14 | 8.357 | 3.081 | 5.276 | -5.276 | 100% |

### Subestimación de la cola alta

| Grupo | n | Media real | Media pred. | Sesgo | % subestimado | Pred. máx. |
|---|---|---|---|---|---|---|
| 6-10 | 14 | 8.357 | 3.081 | -5.276 | 100% | 4.209 |
| ge_4 | 24 | 6.708 | 2.793 | -3.915 | 100% | 4.209 |
| eq_10_censored | 6 | 10.000 | 3.402 | -6.598 | 100% | 4.209 |
| 1-2 | 113 | 1.327 | 1.858 | 0.531 | 16% | 3.170 |

**En 6-10 (n=14) el sesgo medio es -5.276 intentos (media real 8.36, media predicha 3.08; 100% de filas subestimadas): el modelo SUBESTIMA la cola alta.**

### Importancia de variables

Permutación sobre test (Descriptiva: calculada sobre TEST después de la selección; no se usó para elegir nada. 20 repeticiones, aumento de MAE):

| Feature | Media | Desv. |
|---|---|---|
| difficulty | 0.1575 | 0.0328 |
| accuracy | 0.0857 | 0.0304 |
| average_time_seconds | 0.0644 | 0.0193 |
| average_attempts | 0.0287 | 0.0113 |
| progress_rate | 0.0089 | 0.0064 |
| missions_completed | 0.0072 | 0.0059 |
| current_streak | -0.0013 | 0.0011 |

Impureza del GBR (modelo elegido). **Advertencia:** La importancia por impureza se calcula sobre train, está sesgada hacia features continuas con muchos cortes posibles y no mide el efecto sobre el error fuera de muestra.

| Feature | Importancia |
|---|---|
| difficulty | 0.3178 |
| average_time_seconds | 0.2651 |
| accuracy | 0.1995 |
| average_attempts | 0.1305 |
| missions_completed | 0.0415 |
| progress_rate | 0.0396 |
| current_streak | 0.0060 |

## Tiempos

- training_cv_and_refit: 196.2 s
- test_evaluation: 1.9 s

## Limitaciones

- Datos SINTÉTICOS: el modelo se entrenó y evaluó con una simulación, no con estudiantes reales.
- El objetivo está censurado en 10: un 10 significa '10 o más intentos'; el modelo no puede distinguir valores mayores.
- No hay validación con estudiantes reales; las métricas pueden no trasladarse a producción.
- La predicción de intentos no implica ninguna recompensa: la política de recompensas es un servicio posterior e independiente.
- La cola alta (6-10 intentos) tiene pocos ejemplos (34 en train, 14 en test); los errores en ese tramo son grandes y poco estables.
