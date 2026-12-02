# Comparación del motor adaptativo: v1 (1.0.0) frente a v2 (2.0.0)

> **DATOS SINTÉTICOS.** Comparación sobre los mismos conjuntos. Este reporte NO promueve ninguna versión.

## Advertencias

- DATOS SINTÉTICOS: ambas versiones se entrenaron y evalúan con simulaciones, no con estudiantes reales.
- La v1 se entrenó con la distribución del generador v1 (767 filas, 80 estudiantes, objetivo geométrico). El test v2 no existía para la v1 y sigue la distribución del generador v2.
- La v2 se entrenó con el generador v2: el test v1 también está fuera de su distribución de entrenamiento.
- Los student_id se repiten entre generadores, pero son estudiantes simulados distintos: ningún estudiante del test v1 está en el train v2 ni viceversa.
- La CV de cada versión procede de su propio reporte y se calculó sobre SU train (distinto en v1 y v2): no es comparable directamente. La v1 seleccionó por MAE con predicción cruda; la v2 por RMSE con predicción recortada.

## Versiones

|  | Versión | Algoritmo | Hiperparámetros | Pesos | sha256 |
|---|---|---|---|---|---|
| v1 | 1.0.0 | gradient_boosting_regressor | learning_rate=0.1, loss=huber, max_depth=2, min_samples_leaf=20, n_estimators=100, random_state=42 | uniform (v1) | `92ef58e12974040e…` |
| v2 | 2.0.0 | gradient_boosting_regressor | learning_rate=0.03, loss=squared_error, max_depth=2, min_samples_leaf=40, n_estimators=200, random_state=42, subsample=0.8 | uniform | `d00e2e7f61ae0252…` |

Predicción recortada a [1, 10], sin ponderar. Error = predicho − real.

## test_v1 (`v1/processed/test.csv`; 147 filas, 16 estudiantes)

| Versión | RMSE | MAE | R² | MedAE | Sesgo |
|---|---|---|---|---|---|
| v1 | 1.9201 | 1.2025 | 0.2616 | 0.7124 | -0.2837 |
| v2 | 1.9146 | 1.2357 | 0.2658 | 0.7853 | -0.1840 |

| Segmento | Versión | n | MAE | RMSE | Sesgo | % subest. | Media real | Media pred. |
|---|---|---|---|---|---|---|---|---|
| 1-2 | v1 | 113 | 0.654 | 0.791 | 0.531 | 16% | 1.33 | 1.86 |
| 1-2 | v2 | 113 | 0.729 | 0.896 | 0.612 | 16% | 1.33 | 1.94 |
| 3-5 | v1 | 20 | 1.449 | 1.664 | -1.392 | 95% | 3.70 | 2.31 |
| 3-5 | v2 | 20 | 1.382 | 1.664 | -1.229 | 90% | 3.70 | 2.47 |
| 6-10 | v1 | 14 | 5.276 | 5.450 | -5.276 | 100% | 8.36 | 3.08 |
| 6-10 | v2 | 14 | 5.116 | 5.296 | -5.116 | 100% | 8.36 | 3.24 |

## test_v2 (`data/processed/test.csv`; 715 filas, 68 estudiantes)

| Versión | RMSE | MAE | R² | MedAE | Sesgo |
|---|---|---|---|---|---|
| v1 | 1.6356 | 1.1050 | 0.1676 | 0.7749 | -0.1345 |
| v2 | 1.4219 | 1.0164 | 0.3708 | 0.7575 | 0.0354 |

| Segmento | Versión | n | MAE | RMSE | Sesgo | % subest. | Media real | Media pred. |
|---|---|---|---|---|---|---|---|---|
| 1-2 | v1 | 512 | 0.757 | 0.960 | 0.566 | 20% | 1.36 | 1.93 |
| 1-2 | v2 | 512 | 0.743 | 0.922 | 0.626 | 16% | 1.36 | 1.99 |
| 3-5 | v1 | 157 | 1.217 | 1.455 | -1.111 | 90% | 3.58 | 2.47 |
| 3-5 | v2 | 157 | 1.193 | 1.403 | -0.873 | 83% | 3.58 | 2.71 |
| 6-10 | v1 | 46 | 4.596 | 4.909 | -4.596 | 100% | 7.52 | 2.93 |
| 6-10 | v2 | 46 | 3.455 | 3.904 | -3.437 | 98% | 7.52 | 4.08 |

## Validación cruzada (de los reportes de cada versión; cada una sobre SU train)

| Versión | Predicción | Selección | RMSE | MAE | R² |
|---|---|---|---|---|---|
| v1 | cruda | mae | 1.6586 ± 0.1994 | 1.1087 ± 0.0780 | 0.1247 ± 0.0239 |
| v2 | recortada | rmse | 1.5560 ± 0.1167 | 1.0914 ± 0.0803 | 0.2810 ± 0.0332 |
| hiperparámetros v1 reentrenados con train v2 | recortada | — | 1.5870 ± 0.1131 | 1.0746 ± 0.0799 | 0.2520 ± 0.0285 |

La fila «hiperparámetros v1 reentrenados con train v2» usa las mismas particiones que la CV de la v2: separa el efecto de los datos del de la configuración.

## Criterios de promoción (contrato §5)

Contrato §5: RMSE de CV de v2 < todos los baselines; RMSE de v2 < v1 en los conjuntos comunes; menor subestimación en 6-10 (sesgo menos negativo y % subestimado no mayor) en ambos; y el MAE 1-2 de v2 no supera en más de un 25% al de v1 en ambos.

| Criterio | Cumple |
|---|---|
| cv_rmse_beats_all_baselines | sí |
| rmse_improves_on_test_v1 | sí |
| reduces_6_10_underestimation_on_test_v1 | sí |
| seg_1_2_not_degraded_on_test_v1 | sí |
| rmse_improves_on_test_v2 | sí |
| reduces_6_10_underestimation_on_test_v2 | sí |
| seg_1_2_not_degraded_on_test_v2 | sí |

**Cumple todos: sí.** La decisión de promover la toma el responsable de la fase; este script NO promueve.
