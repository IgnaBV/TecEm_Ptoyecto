# Reporte de entrenamiento: motor educativo v2.0.0

Modelo `rootquest_educational_intent_classifier` v2.0.0: TF-IDF (word_char_union) + Logistic Regression. Configuración elegida: `union_w1_2_c2_5__v2_placeholders__C100__cw-none`.
Generado: 2026-12-01T23:55:29Z. Solo datos medidos. Train: 946 frases.

> Dataset redactado por el desarrollador con ayuda de IA; **no son instrucciones de estudiantes reales**.

## Resumen

- F1 macro en CV (5 pliegues por grupos, solo train): **0.8997 ± 0.0211**; accuracy 0.9006 ± 0.0205 (192 configuraciones)
- Baselines CV: dummy_most_frequent F1 macro 0.0183 ± 0.0000, dummy_stratified F1 macro 0.0867 ± 0.0105
- Test v2 (n=240), clasificador: accuracy 0.9542, F1 macro 0.9541, balanced accuracy 0.9542
- Test v2, tutor (con abstención): aceptación 0.8542, accuracy de aceptadas 0.9854, aceptadas incorrectas / total 0.0125, F1 macro tras abstención 0.9057
- Umbrales: {'min_coverage': 0.7, 'min_margin': 0.4, 'min_confidence': 0.6}; por clase: no (ver CV interna); reglas v2
- Tiempo (CV + refit + calibración): 89.561 s

## Mejor configuración por familia y normalización (CV)

| Familia | Normalización | Config | F1 macro | Accuracy |
|---|---|---|---|---|
| word_char_union | v2_placeholders | union_w1_2_c2_5__v2_placeholders__C100__cw-none | 0.8997 ± 0.0211 | 0.9006 |
| char_wb | v2_placeholders | char_wb_2_4__v2_placeholders__C10__cw-balanced | 0.8960 ± 0.0224 | 0.8975 |
| word_char_union | v1 | union_w1_1_c2_4__v1__C10__cw-none | 0.8729 ± 0.0227 | 0.8742 |
| char_wb | v1 | char_wb_3_5__v1__C30__cw-balanced | 0.8583 ± 0.0139 | 0.8594 |
| word | v2_placeholders | word_1_2__v2_placeholders__C30__cw-none | 0.8308 ± 0.0114 | 0.8330 |
| word | v1 | word_1_1__v1__C100__cw-none | 0.8081 ± 0.0225 | 0.8086 |

## Top 20 configuraciones (CV, media ± desviación)

| # | Config | F1 macro | Accuracy | Bal. acc. |
|---|---|---|---|---|
| 1 | union_w1_2_c2_5__v2_placeholders__C100__cw-none | 0.8997 ± 0.0211 | 0.9006 ± 0.0205 | 0.9007 ± 0.0207 |
| 2 | union_w1_2_c2_5__v2_placeholders__C300__cw-none | 0.8968 ± 0.0214 | 0.8975 ± 0.0214 | 0.8977 ± 0.0213 |
| 3 | union_w1_2_c2_5__v2_placeholders__C300__cw-balanced | 0.8966 ± 0.0154 | 0.8975 ± 0.0148 | 0.8976 ± 0.0151 |
| 4 | char_wb_2_4__v2_placeholders__C10__cw-balanced | 0.8960 ± 0.0224 | 0.8975 ± 0.0209 | 0.8977 ± 0.0208 |
| 5 | char_wb_2_4__v2_placeholders__C10__cw-none | 0.8948 ± 0.0216 | 0.8964 ± 0.0200 | 0.8966 ± 0.0200 |
| 6 | union_w1_2_c2_5__v2_placeholders__C100__cw-balanced | 0.8944 ± 0.0175 | 0.8953 ± 0.0169 | 0.8954 ± 0.0171 |
| 7 | union_w1_2_c2_5__v2_placeholders__C30__cw-none | 0.8941 ± 0.0208 | 0.8953 ± 0.0196 | 0.8953 ± 0.0200 |
| 8 | char_wb_2_4__v2_placeholders__C100__cw-balanced | 0.8933 ± 0.0157 | 0.8943 ± 0.0148 | 0.8946 ± 0.0146 |
| 9 | char_wb_2_5__v2_placeholders__C30__cw-balanced | 0.8932 ± 0.0172 | 0.8943 ± 0.0166 | 0.8946 ± 0.0164 |
| 10 | char_wb_2_4__v2_placeholders__C30__cw-balanced | 0.8932 ± 0.0209 | 0.8943 ± 0.0202 | 0.8946 ± 0.0201 |
| 11 | union_w1_2_c2_5__v2_placeholders__C30__cw-balanced | 0.8931 ± 0.0209 | 0.8943 ± 0.0198 | 0.8942 ± 0.0202 |
| 12 | char_wb_2_4__v2_placeholders__C300__cw-balanced | 0.8923 ± 0.0148 | 0.8932 ± 0.0143 | 0.8935 ± 0.0140 |
| 13 | char_wb_2_4__v2_placeholders__C30__cw-none | 0.8922 ± 0.0173 | 0.8933 ± 0.0164 | 0.8936 ± 0.0163 |
| 14 | char_wb_2_5__v2_placeholders__C30__cw-none | 0.8912 ± 0.0162 | 0.8922 ± 0.0154 | 0.8925 ± 0.0152 |
| 15 | union_w1_2_c3_5__v2_placeholders__C30__cw-none | 0.8911 ± 0.0191 | 0.8922 ± 0.0190 | 0.8923 ± 0.0193 |
| 16 | char_wb_2_4__v2_placeholders__C100__cw-none | 0.8910 ± 0.0177 | 0.8922 ± 0.0167 | 0.8925 ± 0.0165 |
| 17 | union_w1_2_c2_5__v2_placeholders__C10__cw-balanced | 0.8910 ± 0.0200 | 0.8922 ± 0.0191 | 0.8922 ± 0.0195 |
| 18 | char_wb_2_4__v2_placeholders__C3__cw-none | 0.8905 ± 0.0175 | 0.8922 ± 0.0157 | 0.8923 ± 0.0157 |
| 19 | union_w1_2_c3_5__v2_placeholders__C10__cw-none | 0.8900 ± 0.0200 | 0.8911 ± 0.0198 | 0.8912 ± 0.0202 |
| 20 | union_w1_2_c2_5__v2_placeholders__C10__cw-none | 0.8900 ± 0.0192 | 0.8911 ± 0.0182 | 0.8911 ± 0.0186 |

La lista completa está en el JSON (`cv_results`).

### Mejor modelo por pliegue

| Métrica | Pliegue 0 | Pliegue 1 | Pliegue 2 | Pliegue 3 | Pliegue 4 |
|---|---|---|---|---|---|
| accuracy | 0.9000 | 0.8624 | 0.9048 | 0.9153 | 0.9206 |
| balanced_accuracy | 0.9000 | 0.8621 | 0.9047 | 0.9158 | 0.9211 |
| precision_macro | 0.9055 | 0.8736 | 0.9104 | 0.9215 | 0.9265 |
| recall_macro | 0.9000 | 0.8621 | 0.9047 | 0.9158 | 0.9211 |
| f1_macro | 0.9006 | 0.8600 | 0.9040 | 0.9140 | 0.9201 |
| precision_weighted | 0.9055 | 0.8725 | 0.9099 | 0.9210 | 0.9269 |
| recall_weighted | 0.9000 | 0.8624 | 0.9048 | 0.9153 | 0.9206 |
| f1_weighted | 0.9006 | 0.8597 | 0.9038 | 0.9135 | 0.9200 |

## Pares críticos (real a→b / b→a)

- OOF train, clasificador: crear_directorio / cambiar_directorio: 8 / 9; mover_archivo / copiar_archivo: 8 / 5; listar_archivos / leer_archivo: 4 / 4; eliminar_archivo / mover_archivo: 4 / 0
- OOF train, aceptadas: crear_directorio / cambiar_directorio: 3 / 5; mover_archivo / copiar_archivo: 5 / 3; listar_archivos / leer_archivo: 1 / 2; eliminar_archivo / mover_archivo: 2 / 0
- Test v2, clasificador: crear_directorio / cambiar_directorio: 1 / 0; mover_archivo / copiar_archivo: 0 / 0; listar_archivos / leer_archivo: 0 / 0; eliminar_archivo / mover_archivo: 0 / 0
- Test v2, aceptadas: crear_directorio / cambiar_directorio: 0 / 0; mover_archivo / copiar_archivo: 0 / 0; listar_archivos / leer_archivo: 0 / 0; eliminar_archivo / mover_archivo: 0 / 0

### Matriz de confusión OOF (filas = real, columnas = predicho)

| real \ pred | cambiar_di | consultar_ | copiar_arc | crear_arch | crear_dire | eliminar_a | leer_archi | limpiar_te | listar_arc | mover_arch |
|---|---|---|---|---|---|---|---|---|---|---|
| cambiar_directorio | 78 | 0 | 0 | 1 | 9 | 0 | 0 | 1 | 5 | 0 |
| consultar_ubicacion | 2 | 87 | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 0 |
| copiar_archivo | 0 | 0 | 84 | 1 | 0 | 4 | 0 | 0 | 1 | 5 |
| crear_archivo | 0 | 0 | 0 | 91 | 0 | 3 | 1 | 0 | 0 | 0 |
| crear_directorio | 8 | 0 | 0 | 1 | 86 | 0 | 0 | 0 | 1 | 0 |
| eliminar_archivo | 0 | 0 | 0 | 2 | 0 | 78 | 6 | 3 | 1 | 4 |
| leer_archivo | 0 | 0 | 0 | 0 | 0 | 0 | 92 | 0 | 4 | 0 |
| limpiar_terminal | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 92 | 0 | 0 |
| listar_archivos | 2 | 1 | 0 | 2 | 1 | 0 | 4 | 0 | 85 | 0 |
| mover_archivo | 1 | 2 | 8 | 0 | 0 | 0 | 1 | 0 | 3 | 79 |

## Test v2 (evaluación única)

| Métrica | Modelo | dummy_most_frequent | dummy_stratified |
|---|---|---|---|
| accuracy | 0.9542 | 0.1000 | 0.1042 |
| balanced_accuracy | 0.9542 | 0.1000 | 0.1042 |
| precision_macro | 0.9551 | 0.0100 | 0.1074 |
| recall_macro | 0.9542 | 0.1000 | 0.1042 |
| f1_macro | 0.9541 | 0.0182 | 0.1050 |
| precision_weighted | 0.9551 | 0.0100 | 0.1074 |
| recall_weighted | 0.9542 | 0.1000 | 0.1042 |
| f1_weighted | 0.9541 | 0.0182 | 0.1050 |

| Intent | F1 clasif. | Precision tras abst. | Recall tras abst. | F1 tras abst. | Abstenciones |
|---|---|---|---|---|---|
| cambiar_directorio | 0.9167 | 1.0000 | 0.7083 | 0.8293 | 7 |
| consultar_ubicacion | 0.9796 | 1.0000 | 0.9583 | 0.9787 | 1 |
| copiar_archivo | 0.9600 | 1.0000 | 0.8333 | 0.9091 | 4 |
| crear_archivo | 0.9167 | 0.9444 | 0.7083 | 0.8095 | 5 |
| crear_directorio | 0.9583 | 1.0000 | 0.8750 | 0.9333 | 3 |
| eliminar_archivo | 0.9565 | 1.0000 | 0.8333 | 0.9091 | 4 |
| leer_archivo | 0.9167 | 0.9167 | 0.9167 | 0.9167 | 1 |
| limpiar_terminal | 0.9796 | 1.0000 | 0.9583 | 0.9787 | 1 |
| listar_archivos | 1.0000 | 1.0000 | 0.7917 | 0.8837 | 5 |
| mover_archivo | 0.9565 | 1.0000 | 0.8333 | 0.9091 | 4 |

### Matriz de confusión test v2

| real \ pred | cambiar_di | consultar_ | copiar_arc | crear_arch | crear_dire | eliminar_a | leer_archi | limpiar_te | listar_arc | mover_arch |
|---|---|---|---|---|---|---|---|---|---|---|
| cambiar_directorio | 22 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| consultar_ubicacion | 0 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| copiar_archivo | 0 | 0 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| crear_archivo | 0 | 0 | 0 | 22 | 0 | 0 | 2 | 0 | 0 | 0 |
| crear_directorio | 1 | 0 | 0 | 0 | 23 | 0 | 0 | 0 | 0 | 0 |
| eliminar_archivo | 0 | 0 | 2 | 0 | 0 | 22 | 0 | 0 | 0 | 0 |
| leer_archivo | 0 | 0 | 0 | 2 | 0 | 0 | 22 | 0 | 0 | 0 |
| limpiar_terminal | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 24 | 0 | 0 |
| listar_archivos | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 24 | 0 |
| mover_archivo | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 22 |

Pares más confundidos (clasificador):
- `crear_archivo` → `leer_archivo` (2): «añade el archivo README.md sin contenido»; «añade el archvo readme.md sin contenido»
- `eliminar_archivo` → `copiar_archivo` (2): «Quiero eliminar la copia que hice de notas.txt»; «quiero eliminar la copia q hice de notas.txt xfa»
- `leer_archivo` → `crear_archivo` (2): «¿Cómo leo un fichero de texto sin abrir un editor?»; «profe, como leo un fichero de texto sin abrir un editor?»
- `cambiar_directorio` → `consultar_ubicacion` (1): «sal de esta carpeta»
- `cambiar_directorio` → `limpiar_terminal` (1): «haz que la terminal esté en la carpeta entregas»

## Abstención v2

> La probabilidad de LogisticRegression no garantiza que la entrada esté en el dominio.

Criterio: Rejilla de 4620 combinaciones (cobertura x margen x confianza). Datos: probabilidades fuera de pliegue de train (cross_val_predict, mismos 5 pliegues por grupos; la cobertura usa el vocabulario de cada pliegue) + ood_calibration_v2.csv. Se minimiza coste = aceptadas incorrectas en dominio / n + aceptadas OOD / n OOD, sujeto a aceptación OOF en dominio >= 0.8 (objetivo del contrato >= 0,70; margen de seguridad). Desempate: mayor aceptación y umbrales más bajos. Umbral por clase: solo si en validación cruzada interna (pliegues pares/impares) reduce el coste. Ni test ni la evaluación independiente se usan.

Orden de reglas: empty_input → invalid_input → out_of_scope → ambiguous → low_confidence

- Punto elegido (OOF + calibración): aceptación en dominio 0.8023, accuracy de aceptadas 0.9605, aceptadas incorrectas 0.0317, aceptación OOD de calibración 0.0472
- Solo reglas (sin umbrales): aceptación 0.9989, accuracy de aceptadas 0.9005, aceptación OOD 0.3858

### Reglas léxicas (falsas abstenciones en train vs. aciertos en calibración)

| Regla | Train (en dominio) disparadas | Calibración OOD disparadas | Por categoría |
|---|---|---|---|
| negation | 1 (0.0011) | 20 | {'ambiguous': 0, 'invalid': 0, 'multi_intent': 0, 'negative': 20, 'out_of_domain': 0, 'unsupported': 0} |
| multi | 1 (0.0011) | 20 | {'ambiguous': 0, 'invalid': 0, 'multi_intent': 20, 'negative': 0, 'out_of_domain': 0, 'unsupported': 0} |
| unsupported | 0 (0.0000) | 27 | {'ambiguous': 0, 'invalid': 0, 'multi_intent': 0, 'negative': 1, 'out_of_domain': 2, 'unsupported': 24} |

### Restricciones de aceptación probadas

| Aceptación mínima | Cumplida | cobertura | margen | confianza | Aceptación OOF | Acc. aceptadas OOF | Incorrectas OOF | Aceptación OOD |
|---|---|---|---|---|---|---|---|---|
| 0.70 | True | 0.7 | 0.6 | 0.75 | 0.7019 | 0.9819 | 0.0127 | 0.0315 |
| 0.75 | True | 0.7 | 0.0 | 0.7 | 0.7558 | 0.9720 | 0.0211 | 0.0394 |
| 0.80 | True | 0.7 | 0.4 | 0.6 | 0.8023 | 0.9605 | 0.0317 | 0.0472 |
| 0.85 | True | 0.7 | 0.25 | 0.5 | 0.8552 | 0.9456 | 0.0465 | 0.0551 |
| 0.90 | True | 0.7 | 0.02 | 0.45 | 0.9027 | 0.9297 | 0.0634 | 0.0709 |

### Curva de min_confidence (otros umbrales fijos)

| min_confidence | Aceptación OOF | Acc. aceptadas OOF | Incorrectas OOF | Aceptación OOD |
|---|---|---|---|---|
| 0.0 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.025 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.05 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.075 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.1 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.125 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.15 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.175 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.2 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.225 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.25 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.275 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.3 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.325 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.35 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.375 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.4 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.425 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.45 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.475 | 0.8097 | 0.9543 | 0.0370 | 0.0551 |
| 0.5 | 0.8097 | 0.9543 | 0.0370 | 0.0472 |
| 0.525 | 0.8097 | 0.9543 | 0.0370 | 0.0472 |
| 0.55 | 0.8087 | 0.9556 | 0.0359 | 0.0472 |
| 0.575 | 0.8076 | 0.9568 | 0.0349 | 0.0472 |
| 0.6 | 0.8023 | 0.9605 | 0.0317 | 0.0472 |
| 0.625 | 0.7970 | 0.9629 | 0.0296 | 0.0472 |
| 0.65 | 0.7865 | 0.9637 | 0.0285 | 0.0472 |
| 0.675 | 0.7706 | 0.9698 | 0.0233 | 0.0472 |
| 0.7 | 0.7558 | 0.9720 | 0.0211 | 0.0394 |
| 0.725 | 0.7336 | 0.9741 | 0.0190 | 0.0315 |
| 0.75 | 0.7104 | 0.9777 | 0.0159 | 0.0315 |
| 0.775 | 0.6860 | 0.9815 | 0.0127 | 0.0315 |
| 0.8 | 0.6607 | 0.9824 | 0.0116 | 0.0315 |

### Umbral de confianza por clase

Validación cruzada interna (mitades de pliegues OOF): coste medio global 0.0843 vs por clase 0.0751; aceptación media 0.8023 vs 0.7424. Adoptado: **no**. Candidatos: {'cambiar_directorio': 0.7, 'consultar_ubicacion': 0.6, 'copiar_archivo': 0.675, 'crear_archivo': 0.6, 'crear_directorio': 0.675, 'eliminar_archivo': 0.6, 'leer_archivo': 0.6, 'limpiar_terminal': 0.6, 'listar_archivos': 0.675, 'mover_archivo': 1.0}

### Conjunto de calibración con el modelo final (usado para elegir: descriptivo)

| Categoría | n | Abstención | Razón correcta |
|---|---|---|---|
| ambiguous | 20 | 0.8000 | 0.8000 |
| invalid | 12 | 1.0000 | 1.0000 |
| multi_intent | 20 | 1.0000 | 1.0000 |
| negative | 20 | 1.0000 | 1.0000 |
| out_of_domain | 30 | 0.9667 | 0.9667 |
| unsupported | 25 | 0.9600 | 0.9600 |

### Ejemplos del enunciado (salida real)

| Texto | accepted | abstention_reason | command | confidence |
|---|---|---|---|---|
| «¿Cómo hago una pizza?» | False | out_of_scope | None | 0.5926 |
| «Reinicia mi computadora» | False | out_of_scope | None | 0.7085 |
| «Quiero crear y eliminar una carpeta» | False | ambiguous | None | 0.9457 |
| «No quiero borrar este archivo» | False | out_of_scope | None | 0.9969 |
| «» | False | empty_input | None | None |
| «asdkj!!@#» | False | invalid_input | None | None |

## Limitaciones

- Dataset v2 (1.200 frases, 666 bases) redactado por el desarrollador con ayuda de IA para el proyecto: NO son instrucciones de estudiantes reales; el rendimiento con texto real puede ser menor.
- La evaluación independiente la redactó el mismo tipo de autor (IA, a ciegas del dataset): puede compartir su sesgo de estilo y sus métricas pueden ser optimistas.
- El test v1 (48 frases) se inspeccionó parcialmente en la Fase 2: es solo un conjunto de regresión histórico.
- El modelo solo identifica el comando base: no extrae parámetros (nombres de archivo, rutas, opciones).
- La probabilidad de LogisticRegression no garantiza que la entrada pertenezca al dominio: siempre reparte probabilidad entre las 10 clases. La abstención combina reglas léxicas, cobertura de vocabulario y umbrales.
- Las reglas de negación, multiacción y tareas no soportadas son léxicas (español) y pueden fallar con formulaciones no previstas.
- Los conjuntos OOD (calibración 127 frases) son pequeños y redactados a mano.

## Evaluación final (evaluate.py)

| Conjunto | n | Accuracy clasif. | F1 macro clasif. | Aceptación | Abstención | Accuracy aceptadas | Aceptadas incorrectas / total | F1 macro tras abstención |
|---|---|---|---|---|---|---|---|---|
| test_v2 | 240 | 0.9542 | 0.9541 | 0.8542 | 0.1458 | 0.9854 | 0.0125 | 0.9057 |
| independent_eval | 300 | 0.9667 | 0.9667 | 0.9500 | 0.0500 | 0.9860 | 0.0133 | 0.9604 |
| test_v1 | 48 | 0.9583 | 0.9548 | 0.9583 | 0.0417 | 1.0000 | 0.0000 | 0.9766 |

- ood_eval: abstención 0.9179, razón correcta 0.9104
- ood_v1_evaluation: abstención 0.9000, razón correcta 0.8667

Detalle: `educational_evaluation_report.md`.
