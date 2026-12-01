# Reporte del dataset adaptativo (student_performance)

> **DATOS SINTÉTICOS.** Generados por simulación; no proceden de estudiantes reales. Este reporte describe el dataset: no contiene métricas de ningún modelo (el entrenamiento es la Fase 3).

## Procedencia

- Origen: `synthetic` · generador `machine_learning.adaptive_model.generate_dataset`
- Semilla: `42` · estudiantes: `80` · sesiones por estudiante: `[6, 14]` · misiones del temario: `40`
- Proporciones de perfil: `{'principiante': 0.35, 'intermedio': 0.4, 'avanzado': 0.25}`
- Objetivo simulado: `geometric(p_success) clipped to [1, 10]`; logit de éxito `{'b0': -0.3, 'b_skill': 1.2, 'b_difficulty': 0.9, 'learning_rate': 0.03}`

## Tamaño

| Conjunto | Registros | Estudiantes |
|---|---|---|
| Total | 781 | 80 |
| Train | 616 | 64 |
| Test | 165 | 16 |

Sesiones por estudiante: mín 6, media 9.76, máx 14.

Split por `student_id` (semilla 42): test = 20.0% de los estudiantes y 21.1% de los registros. Estudiantes compartidos: 0.

## Distribución por perfil

| Perfil | Estudiantes | Registros | Media next_mission_attempts |
|---|---|---|---|
| avanzado | 20 | 199 | 1.6281 |
| intermedio | 32 | 320 | 2.1156 |
| principiante | 28 | 262 | 3.7748 |

## Distribución por difficulty

| difficulty | Registros | Media next_mission_attempts |
|---|---|---|
| 1 | 57 | 1.8947 |
| 2 | 182 | 2.1758 |
| 3 | 337 | 2.5727 |
| 4 | 173 | 3.0462 |
| 5 | 32 | 2.8750 |

## Distribución del objetivo (next_mission_attempts)

| Intentos | Total | Train | Test |
|---|---|---|---|
| 1 | 382 | 296 | 86 |
| 2 | 160 | 127 | 33 |
| 3 | 74 | 59 | 15 |
| 4 | 47 | 40 | 7 |
| 5 | 26 | 21 | 5 |
| 6 | 20 | 15 | 5 |
| 7 | 20 | 16 | 4 |
| 8 | 12 | 10 | 2 |
| 9 | 8 | 6 | 2 |
| 10 | 32 | 26 | 6 |

## Estadísticas descriptivas

| Variable | count | mean | std | min | 25% | 50% | 75% | max |
|---|---|---|---|---|---|---|---|---|
| ranking_percentile | 781.0000 | 0.5000 | 0.2942 | 0.0000 | 0.2439 | 0.5000 | 0.7561 | 1.0000 |
| missions_completed | 781.0000 | 7.4533 | 3.5412 | 1.0000 | 5.0000 | 7.0000 | 10.0000 | 17.0000 |
| accuracy | 781.0000 | 0.6504 | 0.1830 | 0.1000 | 0.5200 | 0.6833 | 0.8000 | 1.0000 |
| average_attempts | 781.0000 | 2.5316 | 1.1796 | 1.0000 | 1.6000 | 2.3333 | 3.1667 | 8.0000 |
| average_time_seconds | 781.0000 | 198.6835 | 77.5170 | 76.5100 | 145.8500 | 181.4500 | 228.9800 | 617.2400 |
| current_streak | 781.0000 | 1.0679 | 1.5373 | 0.0000 | 0.0000 | 0.0000 | 2.0000 | 9.0000 |
| difficulty | 781.0000 | 2.9245 | 0.9517 | 1.0000 | 2.0000 | 3.0000 | 4.0000 | 5.0000 |
| progress_rate | 781.0000 | 0.1863 | 0.0885 | 0.0250 | 0.1250 | 0.1750 | 0.2500 | 0.4250 |
| next_mission_attempts | 781.0000 | 2.5480 | 2.3576 | 1.0000 | 1.0000 | 2.0000 | 3.0000 | 10.0000 |

## Correlación de cada feature con el objetivo

Comprobación de coherencia de la simulación (análisis del dataset, no del modelo).

| Feature | Pearson | Spearman |
|---|---|---|
| ranking_percentile | 0.3204 | 0.2803 |
| missions_completed | -0.0223 | -0.0099 |
| accuracy | -0.3819 | -0.3050 |
| average_attempts | 0.2381 | 0.2259 |
| average_time_seconds | 0.2435 | 0.2352 |
| current_streak | -0.1309 | -0.1423 |
| difficulty | 0.1425 | 0.1828 |
| progress_rate | -0.0223 | -0.0099 |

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
