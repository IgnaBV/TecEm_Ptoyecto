# Reporte del dataset adaptativo (student_performance)

> **DATOS SINTÉTICOS.** Generados por simulación; no proceden de estudiantes reales. Este reporte describe el dataset: no contiene métricas de ningún modelo (el entrenamiento es la Fase 3).

## Procedencia

- Origen: `synthetic` · generador `machine_learning.adaptive_model.generate_dataset`
- Semilla: `42` · estudiantes: `80` · sesiones por estudiante: `[6, 14]` · misiones del temario: `40`
- Proporciones de perfil: `{'principiante': 0.35, 'intermedio': 0.4, 'avanzado': 0.25}`
- Objetivo simulado: `geometric(p_success) clipped to [1, 10]`; logit de éxito `{'b0': -1.0, 'b_skill': 1.2, 'b_difficulty': 0.9}`

## Tamaño

| Conjunto | Registros | Estudiantes |
|---|---|---|
| Total | 767 | 80 |
| Train | 620 | 64 |
| Test | 147 | 16 |

Sesiones por estudiante: mín 6, media 9.59, máx 14.

Split por `student_id` (semilla 42): test = 20.0% de los estudiantes y 19.2% de los registros. Estudiantes compartidos: 0.

## Distribución por perfil

| Perfil | Estudiantes | Registros | Media next_mission_attempts |
|---|---|---|---|
| avanzado | 20 | 198 | 1.5960 |
| intermedio | 32 | 287 | 2.0941 |
| principiante | 28 | 282 | 2.5957 |

## Distribución por difficulty

| difficulty | Registros | Media next_mission_attempts |
|---|---|---|
| 1 | 32 | 1.5625 |
| 2 | 223 | 1.6457 |
| 3 | 331 | 2.0665 |
| 4 | 155 | 2.8903 |
| 5 | 26 | 3.8462 |

## Distribución del objetivo (next_mission_attempts)

| Intentos | Total | Train | Test |
|---|---|---|---|
| 1 | 415 | 339 | 76 |
| 2 | 165 | 128 | 37 |
| 3 | 61 | 51 | 10 |
| 4 | 50 | 44 | 6 |
| 5 | 28 | 24 | 4 |
| 6 | 12 | 9 | 3 |
| 7 | 13 | 11 | 2 |
| 8 | 4 | 2 | 2 |
| 9 | 4 | 3 | 1 |
| 10 | 15 | 9 | 6 |

## Estadísticas descriptivas

| Variable | count | mean | std | min | 25% | 50% | 75% | max |
|---|---|---|---|---|---|---|---|---|
| ranking_percentile | 767.0000 | 0.5000 | 0.2943 | 0.0000 | 0.2452 | 0.5000 | 0.7548 | 1.0000 |
| missions_completed | 767.0000 | 7.0156 | 3.3323 | 1.0000 | 4.0000 | 7.0000 | 9.0000 | 16.0000 |
| accuracy | 767.0000 | 0.7547 | 0.1340 | 0.2000 | 0.6667 | 0.7800 | 0.8667 | 1.0000 |
| average_attempts | 767.0000 | 2.6983 | 1.3684 | 1.0000 | 1.7208 | 2.4545 | 3.2500 | 10.0000 |
| average_time_seconds | 767.0000 | 184.4541 | 79.4444 | 69.8300 | 129.9600 | 167.9700 | 211.2900 | 736.3700 |
| current_streak | 767.0000 | 1.1525 | 1.5562 | 0.0000 | 0.0000 | 1.0000 | 2.0000 | 9.0000 |
| difficulty | 767.0000 | 2.8957 | 0.8863 | 1.0000 | 2.0000 | 3.0000 | 3.0000 | 5.0000 |
| progress_rate | 767.0000 | 0.1754 | 0.0833 | 0.0250 | 0.1000 | 0.1750 | 0.2250 | 0.4000 |
| next_mission_attempts | 767.0000 | 2.1499 | 1.8871 | 1.0000 | 1.0000 | 1.0000 | 2.0000 | 10.0000 |

## Correlación de cada feature con el objetivo

Comprobación de coherencia de la simulación (análisis del dataset, no del modelo).

| Feature | Pearson | Spearman |
|---|---|---|
| ranking_percentile | 0.2028 | 0.1995 |
| missions_completed | -0.0896 | -0.0824 |
| accuracy | -0.2338 | -0.2158 |
| average_attempts | 0.1715 | 0.1827 |
| average_time_seconds | 0.1966 | 0.2333 |
| current_streak | -0.1434 | -0.1468 |
| difficulty | 0.2755 | 0.2467 |
| progress_rate | -0.0896 | -0.0824 |

## Efecto de la experiencia (curva de aprendizaje)

Medias por tercio de las sesiones de cada estudiante (T1 = primeras, T3 = últimas).

| Perfil | accuracy T1 | accuracy T2 | accuracy T3 | intentos T1 | intentos T2 | intentos T3 |
|---|---|---|---|---|---|---|
| avanzado | 0.8368 | 0.8638 | 0.8696 | 1.5833 | 1.6154 | 1.5902 |
| intermedio | 0.7707 | 0.7947 | 0.8081 | 2.1321 | 2.2812 | 1.8353 |
| principiante | 0.5808 | 0.6641 | 0.7124 | 2.9038 | 2.5054 | 2.3176 |

A igual difficulty, media de next_mission_attempts en la primera y la segunda mitad de las sesiones:

| difficulty | 1ª mitad (n) | 2ª mitad (n) |
|---|---|---|
| 1 | 1.6190 (21) | 1.4545 (11) |
| 2 | 1.7080 (137) | 1.5465 (86) |
| 3 | 2.2545 (165) | 1.8795 (166) |
| 4 | 3.0923 (65) | 2.7444 (90) |
| 5 | 5.4545 (11) | 2.6667 (15) |

Correlación parcial de Spearman entre missions_completed y el objetivo, controlando difficulty: -0.1338.

Censura en 10: el objetivo se recorta a [1, 10]. Las filas con valor 10 significan "10 o más intentos" (15 filas, 2.0%).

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
