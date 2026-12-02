# Reporte del dataset adaptativo (student_performance)

> **DATOS SINTÉTICOS.** Generados por simulación; no proceden de estudiantes reales. Este reporte describe el dataset: no contiene métricas de ningún modelo entrenado.

## Procedencia

- Versión del dataset: `2.0.0`
- Origen: `synthetic` · generador `machine_learning.adaptive_model.generate_dataset`
- Semilla: `42` · estudiantes: `340` · sesiones por estudiante: `[7, 14]` · misiones del temario: `40`
- Proporciones de perfil: `{'principiante': 0.35, 'intermedio': 0.4, 'avanzado': 0.25}`
- Objetivo simulado: `1 + NegBin(r_student, mean) clipped to [1, 10] (10 = '10 o más')`
- Modelo de intentos: `{'formula': 'y = min(1 + NegBin(r, mean = mu - 1), 10); mu - 1 = exp(c0 + c_diff*(difficulty-3) - c_skill*(skill_t + form_t))', 'c0': 0.55, 'c_diff': 0.5, 'c_skill': 0.8}`

## Cambios del generador v2 (frente a la v1 congelada en `data/v1/`)

- Tamaño: 340 estudiantes (v1: 80) con 7-14 sesiones registradas (v1: 6-14) y 1-8 misiones de calentamiento (v1: 1-4).
- Objetivo: 1 + NegBin(r, media = mu - 1) recortado a [1, 10] (v1: geométrica, que es el caso r = 1, el más ruidoso). mu - 1 = exp(0.55 + 0.50*(difficulty-3) - 0.80*(habilidad_t + forma_t)).
- Efectos aleatorios por estudiante: habilidad inicial (sd 0.45), velocidad de aprendizaje, ritmo propio en el tiempo (sd 0.25 en log, independiente de la habilidad) y dispersión propia r.
- Estudiantes que requieren más apoyo (latente, 30 % / 10 % / 2 % por perfil): habilidad inicial -1.0 y aprendizaje x0.5. No se fuerzan intentos: solo cambia el parámetro latente y su historial lo refleja.
- Estudiantes erráticos (latente, 15 %): r ~ U(1, 1.8) (frente a U(4, 8)) y forma diaria más variable.
- Rachas: forma latente AR(1) por estudiante (rho 0.6), no observable; current_streak la refleja en parte.
- Dificultad: round(N(3.0 + 0.25*habilidad_0 + 0.02*(misiones - 10), 1.0)) en [1, 5]: distribución más ancha y menos adaptada a la habilidad que en la v1.
- Mismo esquema de columnas, is_synthetic = True y semilla fija (42).

## Tamaño

| Conjunto | Registros | Estudiantes |
|---|---|---|
| Total | 3581 | 340 |
| Train | 2866 | 272 |
| Test | 715 | 68 |

Sesiones por estudiante: mín 7, media 10.53, máx 14.

Split por `student_id` (semilla 42): test = 20.0% de los estudiantes y 20.0% de los registros. Estudiantes compartidos: 0.

## Distribución por perfil

| Perfil | Estudiantes | Registros | Media next_mission_attempts |
|---|---|---|---|
| avanzado | 85 | 897 | 1.7480 |
| intermedio | 136 | 1460 | 2.1849 |
| principiante | 119 | 1224 | 2.8342 |

## Distribución por difficulty

| difficulty | Registros | Media next_mission_attempts |
|---|---|---|
| 1 | 303 | 1.6667 |
| 2 | 911 | 1.9715 |
| 3 | 1352 | 2.3040 |
| 4 | 771 | 2.6368 |
| 5 | 244 | 3.1885 |

## Distribución del objetivo (next_mission_attempts)

| Intentos | Total | Train | Test |
|---|---|---|---|
| 1 | 1588 | 1260 | 328 |
| 2 | 931 | 747 | 184 |
| 3 | 467 | 379 | 88 |
| 4 | 236 | 189 | 47 |
| 5 | 119 | 97 | 22 |
| 6 | 88 | 67 | 21 |
| 7 | 48 | 40 | 8 |
| 8 | 26 | 24 | 2 |
| 9 | 15 | 13 | 2 |
| 10 | 63 | 50 | 13 |

## Estadísticas descriptivas

| Variable | count | mean | std | min | 25% | 50% | 75% | max |
|---|---|---|---|---|---|---|---|---|
| ranking_percentile | 3581.0000 | 0.5000 | 0.2899 | 0.0000 | 0.2500 | 0.5000 | 0.7500 | 1.0000 |
| missions_completed | 3581.0000 | 9.5281 | 4.0374 | 1.0000 | 7.0000 | 9.0000 | 12.0000 | 21.0000 |
| accuracy | 3581.0000 | 0.6886 | 0.1733 | 0.0000 | 0.6000 | 0.7111 | 0.8222 | 1.0000 |
| average_attempts | 3581.0000 | 2.6830 | 1.3182 | 1.0000 | 1.7778 | 2.3333 | 3.1250 | 10.0000 |
| average_time_seconds | 3581.0000 | 190.2996 | 89.0783 | 42.4600 | 128.6100 | 171.5200 | 228.8600 | 874.5300 |
| current_streak | 3581.0000 | 0.9344 | 1.5461 | 0.0000 | 0.0000 | 0.0000 | 1.0000 | 13.0000 |
| difficulty | 3581.0000 | 2.9280 | 1.0372 | 1.0000 | 2.0000 | 3.0000 | 4.0000 | 5.0000 |
| progress_rate | 3581.0000 | 0.2382 | 0.1009 | 0.0250 | 0.1750 | 0.2250 | 0.3000 | 0.5250 |
| next_mission_attempts | 3581.0000 | 2.2974 | 1.8357 | 1.0000 | 1.0000 | 2.0000 | 3.0000 | 10.0000 |

## Correlación de cada feature con el objetivo

Comprobación de coherencia de la simulación (análisis del dataset, no del modelo).

| Feature | Pearson | Spearman |
|---|---|---|
| ranking_percentile | 0.3779 | 0.3534 |
| missions_completed | -0.0692 | -0.0685 |
| accuracy | -0.4261 | -0.3684 |
| average_attempts | 0.4239 | 0.3420 |
| average_time_seconds | 0.3644 | 0.3088 |
| current_streak | -0.1847 | -0.2105 |
| difficulty | 0.2018 | 0.2232 |
| progress_rate | -0.0692 | -0.0685 |

## Efecto de la experiencia (curva de aprendizaje)

Medias por tercio de las sesiones de cada estudiante (T1 = primeras, T3 = últimas).

| Perfil | accuracy T1 | accuracy T2 | accuracy T3 | intentos T1 | intentos T2 | intentos T3 |
|---|---|---|---|---|---|---|
| avanzado | 0.8048 | 0.8306 | 0.8417 | 1.8667 | 1.6788 | 1.6792 |
| intermedio | 0.6824 | 0.7122 | 0.7314 | 2.2355 | 2.2254 | 2.0778 |
| principiante | 0.5257 | 0.5793 | 0.6054 | 2.9560 | 2.9627 | 2.5422 |

A igual difficulty, media de next_mission_attempts en la primera y la segunda mitad de las sesiones:

| difficulty | 1ª mitad (n) | 2ª mitad (n) |
|---|---|---|
| 1 | 1.7750 (160) | 1.5455 (143) |
| 2 | 2.0039 (511) | 1.9300 (400) |
| 3 | 2.3305 (705) | 2.2751 (647) |
| 4 | 2.7903 (372) | 2.4937 (399) |
| 5 | 3.4016 (122) | 2.9754 (122) |

Correlación parcial de Spearman entre missions_completed y el objetivo, controlando difficulty: -0.0828.

Censura en 10: el objetivo se recorta a [1, 10]. Las filas con valor 10 significan "10 o más intentos" (63 filas, 1.8%).

## Features, objetivo y columnas excluidas

- Features: `ranking_percentile`, `missions_completed`, `accuracy`, `average_attempts`, `average_time_seconds`, `current_streak`, `difficulty`, `progress_rate`
- Objetivo: `next_mission_attempts`
- Escalado: Ninguno: Gradient Boosting (árboles) es invariante a la escala de las features.

| Columna excluida | Motivo |
|---|---|
| `student_id` | Identificador: no generaliza a estudiantes nuevos y se usa como grupo del split. |
| `session_id` | Identificador único por fila: no aporta información predictiva y provocaría memorización. |
| `profile` | Perfil latente de la simulación: en producción no existe, y usarlo filtraría la habilidad oculta. |
| `is_synthetic` | Constante (siempre True): marca de procedencia, sin varianza ni valor predictivo. |

## Validaciones

| Comprobación | Resultado |
|---|---|
| Orden exacto de columnas | OK |
| Tipos | OK |
| Valores ausentes | OK (0) |
| Rangos y coherencia | OK (0 violaciones) |
| Filas duplicadas | 0 |
| session_id repetidos | 0 |
| Contaminación train/test por student_id | OK (0) |
| Resultado global | SUPERADAS |

## Segmentos del objetivo

| Segmento | Total | Train | Test |
|---|---|---|---|
| 1-2 | 2519 (70.3%) | 2007 (70.0%) | 512 (71.6%) |
| 3-5 | 822 (23.0%) | 665 (23.2%) | 157 (22.0%) |
| 6-10 | 240 (6.7%) | 194 (6.8%) | 46 (6.4%) |

Media 2.297, mediana 2.0, asimetría 2.158. Estudiantes con al menos una sesión de 6-10 intentos: 121; con dos o más: 52.

## Separabilidad de los casos difíciles y techo de Bayes

Análisis descriptivo con el estado LATENTE del generador (no existe en producción, no está en el CSV y no interviene en el entrenamiento). El techo con features se estima solo con TRAIN.

### Techo de error

| Predictor | Conjunto | RMSE | MAE | R² | AUC y≥6 | Sesgo 6-10 |
|---|---|---|---|---|---|---|
| Oráculo E[y | latente] (techo absoluto) | all | 1.3254 | 0.9274 | 0.4786 | 0.9300 | -2.6837 |
| Oráculo E[y | latente] (techo absoluto) | train | 1.3308 | 0.9327 | 0.4802 | 0.9333 | -2.6861 |
| Oráculo E[y | latente] (techo absoluto) | test | 1.3037 | 0.9062 | 0.4711 | 0.9179 | -2.6737 |
| GBR(7 features) ajustado a E[y|latente], CV | train | 1.5607 | 1.0813 | 0.2851 | 0.8650 | -3.8170 |

- Varianza de y: 3.3690; varianza condicional media Var[y | latente]: 1.6500 → 49.0% de la varianza es ruido irreducible del generador (ningún modelo puede explicarla).
- Las 7 features recuperan un R² de 0.5857 de la esperanza latente (el resto depende de la forma diaria AR(1) y de parámetros no observables).
- Incluso el oráculo subestima en media el segmento 6-10: es un efecto de regresión a la media, porque esos valores incluyen ruido positivo que no es predecible.
- GBR {'n_estimators': 300, 'learning_rate': 0.05, 'max_depth': 3, 'min_samples_leaf': 20} ajustado a E[y|latente] (objetivo sin ruido) con GroupKFold(5) por student_id sobre TRAIN; predicción fuera de fold, recortada a [1, 10].

### Features frente a casos difíciles (y ≥ 6)

| Feature | Pearson y | Spearman y | Pearson 1[y≥6] | AUC y≥6 | Media 1-2 | Media 3-5 | Media 6-10 |
|---|---|---|---|---|---|---|---|
| missions_completed | -0.0692 | -0.0685 | -0.0370 | 0.4588 | 9.6713 | 9.2518 | 8.9708 |
| accuracy | -0.4261 | -0.3684 | -0.3269 | 0.1712 | 0.7267 | 0.6336 | 0.4774 |
| average_attempts | 0.4239 | 0.3420 | 0.3260 | 0.8002 | 2.3975 | 3.0899 | 4.2862 |
| average_time_seconds | 0.3644 | 0.3088 | 0.2869 | 0.7814 | 173.3739 | 214.3312 | 285.6408 |
| current_streak | -0.1847 | -0.2105 | -0.1143 | 0.3537 | 1.1024 | 0.6119 | 0.2750 |
| difficulty | 0.2018 | 0.2232 | 0.1080 | 0.6126 | 2.8079 | 3.1740 | 3.3458 |
| progress_rate | -0.0692 | -0.0685 | -0.0370 | 0.4588 | 0.2418 | 0.2313 | 0.2243 |

### Composición latente por segmento

| Segmento | n | % requiere apoyo | % errático | Por perfil |
|---|---|---|---|---|
| 1-2 | 2519 | 7.9% | 12.0% | {'avanzado': 743, 'intermedio': 1052, 'principiante': 724} |
| 3-5 | 822 | 24.8% | 11.9% | {'avanzado': 140, 'intermedio': 330, 'principiante': 352} |
| 6-10 | 240 | 59.2% | 16.7% | {'avanzado': 14, 'intermedio': 78, 'principiante': 148} |

Estudiantes: 340; requieren apoyo 52; erráticos 44.

### Ausencia de relación determinista

Agrupando filas con features casi idénticas (difficulty exacta; accuracy/0.1; average_attempts/0.5; average_time_seconds/30; missions_completed//5): 657 grupos con ≥ 2 filas (2418 filas); en el 77.9% de ellos el objetivo varía (desviación media dentro del grupo 0.9630).
