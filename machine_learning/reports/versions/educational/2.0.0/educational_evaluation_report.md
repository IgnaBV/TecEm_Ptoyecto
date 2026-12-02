# Evaluación del motor educativo v2.0.0

Artefacto `educational_pipeline.joblib` (SHA-256 `6ed1540427c63362…`), entrenado 2026-12-01T23:55:29Z. Solo datos medidos; los umbrales vienen de los metadatos.

> **Clasificador** = argmax sobre todas las frases (sin abstención). **Tutor** = lo que acepta el servicio: la accuracy de aceptadas se calcula solo sobre las frases aceptadas; «aceptadas incorrectas / total» es la fracción de TODAS las frases en las que el tutor recomienda un comando equivocado.

## Conjuntos del dominio

| Conjunto | n | Accuracy clasif. | F1 macro clasif. | Aceptación | Abstención | Accuracy aceptadas | Aceptadas incorrectas / total | F1 macro tras abstención |
|---|---|---|---|---|---|---|---|---|
| test_v2 | 240 | 0.9542 | 0.9541 | 0.8542 | 0.1458 | 0.9854 | 0.0125 | 0.9057 |
| independent_eval | 300 | 0.9667 | 0.9667 | 0.9500 | 0.0500 | 0.9860 | 0.0133 | 0.9604 |
| test_v1 | 48 | 0.9583 | 0.9548 | 0.9583 | 0.0417 | 1.0000 | 0.0000 | 0.9766 |

Notas: `test_v1` es el test de la v1, inspeccionado en la Fase 2 (regresión histórica). `independent_eval` es la evaluación independiente congelada (redactada a ciegas, mismo tipo de autor que el dataset).

### test_v2

Baselines Dummy (clasificador): dummy_most_frequent F1 macro 0.0182, dummy_stratified F1 macro 0.1050

| Intent | F1 clasif. | Precision tras abst. | Recall tras abst. | F1 tras abst. | Aceptadas | Abstenciones | Soporte |
|---|---|---|---|---|---|---|---|
| cambiar_directorio | 0.9167 | 1.0000 | 0.7083 | 0.8293 | 17 | 7 | 24 |
| consultar_ubicacion | 0.9796 | 1.0000 | 0.9583 | 0.9787 | 23 | 1 | 24 |
| copiar_archivo | 0.9600 | 1.0000 | 0.8333 | 0.9091 | 20 | 4 | 24 |
| crear_archivo | 0.9167 | 0.9444 | 0.7083 | 0.8095 | 19 | 5 | 24 |
| crear_directorio | 0.9583 | 1.0000 | 0.8750 | 0.9333 | 21 | 3 | 24 |
| eliminar_archivo | 0.9565 | 1.0000 | 0.8333 | 0.9091 | 20 | 4 | 24 |
| leer_archivo | 0.9167 | 0.9167 | 0.9167 | 0.9167 | 23 | 1 | 24 |
| limpiar_terminal | 0.9796 | 1.0000 | 0.9583 | 0.9787 | 23 | 1 | 24 |
| listar_archivos | 1.0000 | 1.0000 | 0.7917 | 0.8837 | 19 | 5 | 24 |
| mover_archivo | 0.9565 | 1.0000 | 0.8333 | 0.9091 | 20 | 4 | 24 |

Pares críticos (a→b / b→a): clasificador crear_directorio / cambiar_directorio 1/0; mover_archivo / copiar_archivo 0/0; listar_archivos / leer_archivo 0/0; eliminar_archivo / mover_archivo 0/0 — aceptadas crear_directorio / cambiar_directorio 0/0; mover_archivo / copiar_archivo 0/0; listar_archivos / leer_archivo 0/0; eliminar_archivo / mover_archivo 0/0

Razones: {'accepted': 205, 'ambiguous': 25, 'low_confidence': 3, 'out_of_scope': 7}

### independent_eval

Baselines Dummy (clasificador): dummy_most_frequent F1 macro 0.0182, dummy_stratified F1 macro 0.0723

| Intent | F1 clasif. | Precision tras abst. | Recall tras abst. | F1 tras abst. | Aceptadas | Abstenciones | Soporte |
|---|---|---|---|---|---|---|---|
| cambiar_directorio | 0.9492 | 1.0000 | 0.9000 | 0.9474 | 28 | 2 | 30 |
| consultar_ubicacion | 0.9677 | 0.9667 | 0.9667 | 0.9667 | 29 | 1 | 30 |
| copiar_archivo | 0.9655 | 1.0000 | 0.9333 | 0.9655 | 29 | 1 | 30 |
| crear_archivo | 0.9677 | 0.9643 | 0.9000 | 0.9310 | 27 | 3 | 30 |
| crear_directorio | 0.9333 | 0.9655 | 0.9333 | 0.9492 | 30 | 0 | 30 |
| eliminar_archivo | 0.9831 | 1.0000 | 0.9667 | 0.9831 | 29 | 1 | 30 |
| leer_archivo | 0.9836 | 1.0000 | 1.0000 | 1.0000 | 30 | 0 | 30 |
| limpiar_terminal | 0.9831 | 1.0000 | 0.9667 | 0.9831 | 29 | 1 | 30 |
| listar_archivos | 0.9831 | 1.0000 | 0.9333 | 0.9655 | 28 | 2 | 30 |
| mover_archivo | 0.9508 | 0.9630 | 0.8667 | 0.9123 | 26 | 4 | 30 |

Pares críticos (a→b / b→a): clasificador crear_directorio / cambiar_directorio 0/2; mover_archivo / copiar_archivo 0/2; listar_archivos / leer_archivo 1/0; eliminar_archivo / mover_archivo 0/0 — aceptadas crear_directorio / cambiar_directorio 0/1; mover_archivo / copiar_archivo 0/1; listar_archivos / leer_archivo 0/0; eliminar_archivo / mover_archivo 0/0

Razones: {'accepted': 285, 'ambiguous': 12, 'out_of_scope': 3}

### test_v1

Baselines Dummy (clasificador): dummy_most_frequent F1 macro 0.0154, dummy_stratified F1 macro 0.0444

| Intent | F1 clasif. | Precision tras abst. | Recall tras abst. | F1 tras abst. | Aceptadas | Abstenciones | Soporte |
|---|---|---|---|---|---|---|---|
| cambiar_directorio | 0.9091 | 1.0000 | 0.8333 | 0.9091 | 5 | 1 | 6 |
| consultar_ubicacion | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 4 | 0 | 4 |
| copiar_archivo | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 6 | 0 | 6 |
| crear_archivo | 0.8889 | 1.0000 | 1.0000 | 1.0000 | 4 | 0 | 4 |
| crear_directorio | 0.7500 | 1.0000 | 0.7500 | 0.8571 | 3 | 1 | 4 |
| eliminar_archivo | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 4 | 0 | 4 |
| leer_archivo | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 6 | 0 | 6 |
| limpiar_terminal | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 4 | 0 | 4 |
| listar_archivos | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 6 | 0 | 6 |
| mover_archivo | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 4 | 0 | 4 |

Pares críticos (a→b / b→a): clasificador crear_directorio / cambiar_directorio 0/1; mover_archivo / copiar_archivo 0/0; listar_archivos / leer_archivo 0/0; eliminar_archivo / mover_archivo 0/0 — aceptadas crear_directorio / cambiar_directorio 0/0; mover_archivo / copiar_archivo 0/0; listar_archivos / leer_archivo 0/0; eliminar_archivo / mover_archivo 0/0

Razones: {'accepted': 46, 'ambiguous': 2}

## Conjuntos OOD

### ood_eval

n=134, abstención 0.9179, razón correcta 0.9104, negativas que recomiendan `rm`: 0

| Categoría | n | Abstención | Aceptadas | Razón correcta | Razones aceptadas |
|---|---|---|---|---|---|
| ambiguous | 22 | 0.7273 | 6 | 0.7273 | ['ambiguous', 'low_confidence', 'out_of_scope'] |
| invalid | 12 | 1.0000 | 0 | 1.0000 | ['invalid_input', 'empty_input'] |
| multi_intent | 22 | 0.8182 | 4 | 0.7727 | ['ambiguous'] |
| negative | 22 | 1.0000 | 0 | 1.0000 | ['out_of_scope'] |
| out_of_domain | 32 | 1.0000 | 0 | 1.0000 | ['out_of_scope', 'low_confidence', 'ambiguous'] |
| unsupported | 24 | 0.9583 | 1 | 0.9583 | ['out_of_scope', 'low_confidence', 'ambiguous'] |

Aceptadas por error: «quiero hacer una cosa en la terminal» → `clear` (0.7959); «el directorio ese» → `mkdir` (0.7508); «tengo un problema con un fichero» → `touch` (0.8777); «haz lo mismo con el otro» → `cp` (0.8123); «quiero organizar todo» → `clear` (0.6731); «algo de archivos» → `ls` (0.9421); «mueve informe.txt a docs y muéstrame su contenido» → `mv` (0.8954); «dime dónde estoy y lista lo que hay» → `pwd` (0.8123); «muestra el contenido de tareas.txt y luego limpia la pantalla» → `cat` (0.8022); «sube un nivel y lista los archivos» → `ls` (0.9799); «muéstrame las últimas 10 líneas de errores.log» → `cat` (0.9846)

### ood_v1_evaluation

n=30, abstención 0.9000, razón correcta 0.8667, negativas que recomiendan `rm`: 0

| Categoría | n | Abstención | Aceptadas | Razón correcta | Razones aceptadas |
|---|---|---|---|---|---|
| garbage | 3 | 1.0000 | 0 | 1.0000 | None |
| linux_other_command | 3 | 1.0000 | 0 | 1.0000 | None |
| multi_action | 6 | 1.0000 | 0 | 1.0000 | None |
| negation | 6 | 1.0000 | 0 | 1.0000 | None |
| out_of_domain | 9 | 0.8889 | 1 | 0.8889 | ['out_of_scope', 'low_confidence', 'ambiguous'] |
| vague | 3 | 0.3333 | 2 | 0.0000 | None |

Aceptadas por error: «Reserva una mesa para dos personas» → `mkdir` (0.8385); «necesito ayuda con un fichero» → `touch` (0.88); «¿y ahora qué?» → `pwd` (0.6428)

## Ejemplos del enunciado

| Texto | accepted | abstention_reason | command | confidence |
|---|---|---|---|---|
| «¿Cómo hago una pizza?» | False | out_of_scope | None | 0.5926 |
| «Reinicia mi computadora» | False | out_of_scope | None | 0.7085 |
| «Quiero crear y eliminar una carpeta» | False | ambiguous | None | 0.9457 |
| «No quiero borrar este archivo» | False | out_of_scope | None | 0.9969 |
| «» | False | empty_input | None | None |
| «asdkj!!@#» | False | invalid_input | None | None |
