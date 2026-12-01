# Reporte de entrenamiento: motor educativo

Modelo `rootquest_educational_intent_classifier` v1.0.0: TF-IDF (word) + Logistic Regression. Configuración elegida: `word_1_2__C10`.
Generado: 2026-12-01T19:06:46Z. Solo datos medidos.

## Resumen

- F1 macro en CV (5 pliegues por grupos, solo train): **0.4766 ± 0.0501**
- Accuracy en CV: 0.5178 ± 0.0712
- Test (n=48): accuracy 0.4792, balanced accuracy 0.5083, F1 macro 0.4532, F1 weighted 0.4423
- Umbrales de abstención: {'min_coverage': 0.4, 'min_margin': 0.01, 'min_confidence': 0.175}
- Abstención en OOD de evaluación: 0.9000; aceptación en test (descriptiva): 0.8542
- Tiempo de entrenamiento (CV + refit + calibración): 17.427 s

## Configuraciones evaluadas (CV, media ± desviación)

| # | Config | Familia | C | F1 macro | Accuracy | Bal. acc. |
|---|---|---|---|---|---|---|
| 1 | word_1_2__C10 | word | 10.0 | 0.4766 ± 0.0501 | 0.5178 ± 0.0712 | 0.5000 ± 0.0548 |
| 2 | word_1_2__C1 | word | 1.0 | 0.4648 ± 0.0609 | 0.5213 ± 0.0565 | 0.5000 ± 0.0548 |
| 3 | char_wb_2_4__C100 | char_wb | 100.0 | 0.4631 ± 0.0685 | 0.4914 ± 0.0617 | 0.4850 ± 0.0604 |
| 4 | word_1_2__C100 | word | 100.0 | 0.4628 ± 0.0688 | 0.5025 ± 0.0883 | 0.4850 ± 0.0735 |
| 5 | char_wb_2_4__C10 | char_wb | 10.0 | 0.4603 ± 0.0668 | 0.4864 ± 0.0618 | 0.4800 ± 0.0600 |
| 6 | char_wb_2_5__C10 | char_wb | 10.0 | 0.4587 ± 0.0527 | 0.4908 ± 0.0611 | 0.4900 ± 0.0604 |
| 7 | union_w1_1_c2_4__C100 | word_char_union | 100.0 | 0.4549 ± 0.0692 | 0.4917 ± 0.0684 | 0.4800 ± 0.0678 |
| 8 | union_w1_1_c2_4__C1 | word_char_union | 1.0 | 0.4544 ± 0.0473 | 0.5014 ± 0.0433 | 0.4850 ± 0.0339 |
| 9 | char_wb_2_5__C100 | char_wb | 100.0 | 0.4542 ± 0.0538 | 0.4858 ± 0.0567 | 0.4800 ± 0.0534 |
| 10 | union_w1_1_c2_4__C10 | word_char_union | 10.0 | 0.4532 ± 0.0607 | 0.4867 ± 0.0632 | 0.4750 ± 0.0592 |
| 11 | char_wb_2_4__C1 | char_wb | 1.0 | 0.4497 ± 0.0525 | 0.4903 ± 0.0381 | 0.4850 ± 0.0374 |
| 12 | union_w1_2_c2_5__C10 | word_char_union | 10.0 | 0.4483 ± 0.0724 | 0.5000 ± 0.0654 | 0.4800 ± 0.0678 |
| 13 | char_wb_2_5__C1 | char_wb | 1.0 | 0.4452 ± 0.0537 | 0.4853 ± 0.0469 | 0.4800 ± 0.0458 |
| 14 | union_w1_2_c2_5__C100 | word_char_union | 100.0 | 0.4447 ± 0.0674 | 0.4956 ± 0.0683 | 0.4750 ± 0.0652 |
| 15 | union_w1_2_c2_5__C1 | word_char_union | 1.0 | 0.4282 ± 0.0452 | 0.4845 ± 0.0408 | 0.4650 ± 0.0436 |
| 16 | word_1_1__C100 | word | 100.0 | 0.4219 ± 0.0674 | 0.4603 ± 0.0584 | 0.4450 ± 0.0485 |
| 17 | word_1_1__C10 | word | 10.0 | 0.4120 ± 0.0791 | 0.4556 ± 0.0718 | 0.4400 ± 0.0604 |
| 18 | word_1_1__C1 | word | 1.0 | 0.3896 ± 0.0707 | 0.4486 ± 0.0539 | 0.4300 ± 0.0485 |
| 19 | union_w1_1_c2_4__C0.1 | word_char_union | 0.1 | 0.3750 ± 0.0635 | 0.4712 ± 0.0707 | 0.4500 ± 0.0500 |
| 20 | union_w1_2_c2_5__C0.1 | word_char_union | 0.1 | 0.3715 ± 0.0495 | 0.4647 ± 0.0522 | 0.4450 ± 0.0430 |
| 21 | char_wb_2_5__C0.1 | char_wb | 0.1 | 0.3520 ± 0.0560 | 0.4442 ± 0.0534 | 0.4300 ± 0.0430 |
| 22 | char_wb_2_4__C0.1 | char_wb | 0.1 | 0.3514 ± 0.0576 | 0.4389 ± 0.0542 | 0.4300 ± 0.0534 |
| 23 | word_1_2__C0.1 | word | 0.1 | 0.3469 ± 0.0497 | 0.4589 ± 0.0535 | 0.4400 ± 0.0490 |
| 24 | word_1_1__C0.1 | word | 0.1 | 0.3084 ± 0.0546 | 0.4126 ± 0.0542 | 0.3950 ± 0.0458 |

### Baselines en CV

| Baseline | F1 macro | Accuracy |
|---|---|---|
| dummy_most_frequent | 0.0170 ± 0.0033 | 0.0932 ± 0.0190 |
| dummy_stratified | 0.1068 ± 0.0467 | 0.1195 ± 0.0515 |

### Mejor modelo por pliegue

| Métrica | Pliegue 0 | Pliegue 1 | Pliegue 2 | Pliegue 3 | Pliegue 4 |
|---|---|---|---|---|---|
| accuracy | 0.5263 | 0.6389 | 0.5250 | 0.4737 | 0.4250 |
| balanced_accuracy | 0.5250 | 0.5750 | 0.5250 | 0.4500 | 0.4250 |
| precision_macro | 0.5562 | 0.6244 | 0.5743 | 0.4733 | 0.4319 |
| recall_macro | 0.5250 | 0.5750 | 0.5250 | 0.4500 | 0.4250 |
| f1_macro | 0.4730 | 0.5542 | 0.5072 | 0.4302 | 0.4183 |
| precision_weighted | 0.5679 | 0.6938 | 0.5743 | 0.4982 | 0.4319 |
| recall_weighted | 0.5263 | 0.6389 | 0.5250 | 0.4737 | 0.4250 |
| f1_weighted | 0.4768 | 0.6158 | 0.5072 | 0.4528 | 0.4183 |

## Test (evaluación única)

| Métrica | Modelo | dummy_most_frequent | dummy_stratified |
|---|---|---|---|
| accuracy | 0.4792 | 0.0833 | 0.0417 |
| balanced_accuracy | 0.5083 | 0.1000 | 0.0500 |
| precision_macro | 0.4884 | 0.0083 | 0.0400 |
| recall_macro | 0.5083 | 0.1000 | 0.0500 |
| f1_macro | 0.4532 | 0.0154 | 0.0444 |
| precision_weighted | 0.4903 | 0.0069 | 0.0333 |
| recall_weighted | 0.4792 | 0.0833 | 0.0417 |
| f1_weighted | 0.4423 | 0.0128 | 0.0370 |

### Por clase

| Intent | Precision | Recall | F1 | Soporte |
|---|---|---|---|---|
| cambiar_directorio | 0.0000 | 0.0000 | 0.0000 | 6 |
| consultar_ubicacion | 1.0000 | 0.5000 | 0.6667 | 4 |
| copiar_archivo | 1.0000 | 0.6667 | 0.8000 | 6 |
| crear_archivo | 0.5000 | 0.5000 | 0.5000 | 4 |
| crear_directorio | 0.2727 | 0.7500 | 0.4000 | 4 |
| eliminar_archivo | 0.4444 | 1.0000 | 0.6154 | 4 |
| leer_archivo | 0.5000 | 0.1667 | 0.2500 | 6 |
| limpiar_terminal | 0.6667 | 1.0000 | 0.8000 | 4 |
| listar_archivos | 0.5000 | 0.5000 | 0.5000 | 6 |
| mover_archivo | 0.0000 | 0.0000 | 0.0000 | 4 |

### Matriz de confusión (filas = real, columnas = predicho)

| real \ pred | cambiar_dire | consultar_ub | copiar_archi | crear_archiv | crear_direct | eliminar_arc | leer_archivo | limpiar_term | listar_archi | mover_archiv |
|---|---|---|---|---|---|---|---|---|---|---|
| cambiar_directorio | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | 2 |
| consultar_ubicacion | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |
| copiar_archivo | 0 | 0 | 4 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |
| crear_archivo | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 | 0 | 0 |
| crear_directorio | 0 | 0 | 0 | 1 | 3 | 0 | 0 | 0 | 0 | 0 |
| eliminar_archivo | 0 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 |
| leer_archivo | 0 | 0 | 0 | 0 | 0 | 2 | 1 | 0 | 3 | 0 |
| limpiar_terminal | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 0 | 0 |
| listar_archivos | 0 | 0 | 0 | 0 | 2 | 0 | 1 | 0 | 3 | 0 |
| mover_archivo | 1 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | 0 | 0 |

### Pares más confundidos

- `cambiar_directorio` → `crear_directorio` (4): «Vaya al directorio documentos.» (p_pred=0.2136, p_real=0.0779); «¿Cómo entro en una carpeta?» (p_pred=0.5351, p_real=0.0599); «como entro en una carpta?» (p_pred=0.344, p_real=0.0811); «¿Cómo regreso a mi carpeta personal?» (p_pred=0.3025, p_real=0.089)
- `leer_archivo` → `listar_archivos` (3): «Muestre el contenido del archivo notas.txt.» (p_pred=0.3799, p_real=0.2126); «Muestre el contenido del archvo notas.txt.» (p_pred=0.4007, p_real=0.1929); «¿Qué comando muestra lo que hay dentro de un archivo?» (p_pred=0.2103, p_real=0.1597)
- `cambiar_directorio` → `mover_archivo` (2): «Vaya al drectorio documentos.» (p_pred=0.1395, p_real=0.0668); «como regreso a mi carpta personal?» (p_pred=0.197, p_real=0.1145)
- `consultar_ubicacion` → `limpiar_terminal` (2): «Dime la ubicación actual en la terminal» (p_pred=0.4197, p_real=0.3469); «dime la ubicacion actul en la terminal» (p_pred=0.5638, p_real=0.1641)
- `crear_archivo` → `crear_directorio` (2): «Crea dos archivos: a.txt y b.txt» (p_pred=0.2525, p_real=0.0594); «Crea dos archvos: a.txt y b.txt» (p_pred=0.2658, p_real=0.065)

## Abstención

> La probabilidad de LogisticRegression no garantiza que la entrada esté en el dominio.

Umbrales: `{'min_coverage': 0.4, 'min_margin': 0.01, 'min_confidence': 0.175}`.

Criterio: Rejilla de 1800 combinaciones. Se maximiza la tasa de aceptación correcta en dominio (aceptada y bien clasificada) sobre probabilidades fuera de muestra de train (cross_val_predict, mismos 5 pliegues por grupos), sujeta a rechazar >= 85 % del conjunto de calibración OOD (ood_calibration.csv). Desempate: mayor rechazo OOD y umbrales más bajos. Se compararon los objetivos 0.80/0.85/0.90/0.95: con 0.90 la aceptación en dominio OOF cae de 0.81 a 0.51 para rechazar solo 2 frases OOD más (48/53 frente a 46/53), por eso se fijó 0.85. test.csv NO se usa.

Orden de reglas: empty_input → invalid_input → out_of_scope → ambiguous → low_confidence

Cobertura: Media, sobre las palabras de contenido (solo letras, fuera de STOPWORDS; rutas y nombres de archivo excluidos), de: 1 si la palabra está en el vocabulario de palabras del TF-IDF; si no, fracción de sus n-gramas char_wb de longitud >= 3 presentes en el vocabulario (si el vectorizador tiene parte de caracteres). Sin palabras de contenido = 0.

- Punto elegido (calibración): aceptación correcta en dominio OOF 0.4427, aceptación en dominio 0.8125, rechazo OOD calibración 0.8679 (objetivo 0.85, cumplido: True)
- Solo reglas sin umbral: aceptación correcta 0.5104, rechazo OOD 0.4717

### Objetivos de rechazo OOD probados

| Objetivo | Cumplido | min_coverage | min_margin | min_confidence | Aceptación correcta (OOF) | Aceptación (OOF) | Rechazo OOD calibración |
|---|---|---|---|---|---|---|---|
| 0.80 | True | 0.4 | 0.0 | 0.175 | 0.4635 | 0.8646 | 0.8491 |
| 0.85 | True | 0.4 | 0.01 | 0.175 | 0.4427 | 0.8125 | 0.8679 |
| 0.90 | True | 0.4 | 0.01 | 0.275 | 0.3021 | 0.5104 | 0.9057 |
| 0.95 | True | 0.6 | 0.02 | 0.0 | 0.2656 | 0.5208 | 0.9623 |

### Curva de min_confidence (otros umbrales fijos)

| min_confidence | Aceptación correcta (OOF) | Aceptación (OOF) | Rechazo OOD calibración |
|---|---|---|---|
| 0.0 | 0.4427 | 0.8229 | 0.8491 |
| 0.025 | 0.4427 | 0.8229 | 0.8491 |
| 0.05 | 0.4427 | 0.8229 | 0.8491 |
| 0.075 | 0.4427 | 0.8229 | 0.8491 |
| 0.1 | 0.4427 | 0.8229 | 0.8491 |
| 0.125 | 0.4427 | 0.8229 | 0.8491 |
| 0.15 | 0.4427 | 0.8229 | 0.8491 |
| 0.175 | 0.4427 | 0.8125 | 0.8679 |
| 0.2 | 0.4062 | 0.7448 | 0.8868 |
| 0.225 | 0.3802 | 0.6823 | 0.8868 |
| 0.25 | 0.3438 | 0.6146 | 0.8868 |
| 0.275 | 0.3021 | 0.5104 | 0.9057 |
| 0.3 | 0.2760 | 0.4531 | 0.9434 |
| 0.325 | 0.2448 | 0.3854 | 0.9623 |
| 0.35 | 0.2135 | 0.3385 | 0.9623 |
| 0.375 | 0.1875 | 0.2917 | 0.9811 |
| 0.4 | 0.1875 | 0.2865 | 0.9811 |
| 0.425 | 0.1771 | 0.2708 | 0.9811 |
| 0.45 | 0.1719 | 0.2500 | 0.9811 |
| 0.475 | 0.1458 | 0.2135 | 0.9811 |
| 0.5 | 0.1198 | 0.1771 | 0.9811 |
| 0.525 | 0.1094 | 0.1667 | 0.9811 |
| 0.55 | 0.0990 | 0.1458 | 0.9811 |
| 0.575 | 0.0990 | 0.1302 | 0.9811 |
| 0.6 | 0.0885 | 0.1146 | 0.9811 |

### Curva de min_coverage (otros umbrales fijos)

| min_coverage | Aceptación correcta (OOF) | Aceptación (OOF) | Rechazo OOD calibración |
|---|---|---|---|
| 0.0 | 0.4896 | 0.9010 | 0.5660 |
| 0.1 | 0.4792 | 0.8802 | 0.7358 |
| 0.2 | 0.4792 | 0.8802 | 0.7358 |
| 0.3 | 0.4583 | 0.8490 | 0.7736 |
| 0.4 | 0.4427 | 0.8125 | 0.8679 |
| 0.5 | 0.4323 | 0.7969 | 0.8679 |
| 0.6 | 0.2708 | 0.5365 | 0.9434 |
| 0.7 | 0.1719 | 0.3490 | 0.9623 |

### Evaluación OOD (ood_evaluation.csv, no usado para elegir)

- n=30, tasa de abstención 0.9000, razón esperada 0.8333, negaciones que recomiendan `rm`: 0

| Categoría | n | Abstención | Razón esperada |
|---|---|---|---|
| garbage | 3 | 1.0000 | 1.0000 |
| linux_other_command | 3 | 1.0000 | 1.0000 |
| multi_action | 6 | 1.0000 | 0.8333 |
| negation | 6 | 1.0000 | 1.0000 |
| out_of_domain | 9 | 0.8889 | 0.8889 |
| vague | 3 | 0.3333 | 0.0000 |

Aceptadas por error: «¿Cómo cambio el fondo de pantalla?» → `mv` (0.2984); «necesito ayuda con un fichero» → `touch` (0.2842); «¿y ahora qué?» → `pwd` (0.2602)

### Ejemplos del enunciado (salida real)

| Texto | accepted | abstention_reason | command | confidence | top candidato |
|---|---|---|---|---|---|
| «¿Cómo hago una pizza?» | False | out_of_scope | None | 0.4641 | crear_directorio |
| «Reinicia mi computadora» | False | out_of_scope | None | 0.2149 | consultar_ubicacion |
| «Quiero crear y eliminar una carpeta» | False | ambiguous | None | 0.6569 | crear_directorio |
| «No quiero borrar este archivo» | False | out_of_scope | None | 0.6582 | eliminar_archivo |
| «» | False | empty_input | None | None | None |
| «asdkj!!@#» | False | invalid_input | None | None | None |

Test (descriptivo, no usado para elegir umbrales): aceptación 0.8542, aceptadas y correctas 0.4375, accuracy entre aceptadas 0.5122. Razones: {'accepted': 41, 'ambiguous': 2, 'out_of_scope': 5}

## Limitaciones

- Dataset reducido: 240 frases (tras deduplicar) y 10 intents; todas redactadas para el proyecto, la mitad variantes sintéticas.
- Test pequeño (48 frases, 4-6 por clase) y ya inspeccionado parcialmente en la Fase 2: sus métricas tienen mucha varianza y son algo optimistas.
- El modelo solo identifica el comando base: no extrae parámetros (nombres de archivo, rutas, opciones).
- La probabilidad de LogisticRegression no garantiza que la entrada pertenezca al dominio: siempre reparte probabilidad entre las 10 clases. La abstención combina reglas léxicas y una cobertura de vocabulario heurística.
- Los conjuntos OOD de calibración y evaluación son pequeños, sintéticos y redactados a mano; sus métricas no representan el tráfico real de estudiantes.
- Las reglas de negación y multiacción son léxicas (español) y pueden fallar con formulaciones no previstas.
- Frases sintéticas: el rendimiento con texto real de estudiantes puede ser menor.
