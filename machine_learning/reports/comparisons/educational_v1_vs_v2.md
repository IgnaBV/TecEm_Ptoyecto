# Comparación del motor educativo: v1 frente a v2

Generado por `python -m machine_learning.educational_model.compare` (determinista). Solo datos medidos.

## Advertencias

- La v2 se entrenó con un dataset más amplio (dataset v2: 1.200 frases; 946 en train tras excluir casi-duplicados de la evaluación) frente a las 192 de train de la v1: vio más datos.
- El test v2 y el dataset v2 NO existían para la v1: en test_v2 la v1 se evalúa fuera de su distribución de redacción.
- El test v1 (48 frases) se inspeccionó parcialmente en la Fase 2: es solo un conjunto de regresión histórico. El dataset v2 no contiene frases ni casi-duplicados del test v1.
- La evaluación independiente (300 + 134 frases) se redactó a ciegas del dataset v2 pero por el mismo tipo de autor (IA): posible sesgo de estilo compartido. Ningún conjunto procede de estudiantes reales.
- Cada versión aplica su propia abstención (umbrales y reglas de sus metadatos).

## Modelos

| Versión | Algoritmo | Hiperparámetros | Umbrales | Reglas | SHA-256 |
|---|---|---|---|---|---|
| 1.0.0 | TF-IDF (word) + Logistic Regression | {'vectorizer': 'word_1_2', 'normalizer': None, 'C': 10.0, 'class_weight': None} | {'min_coverage': 0.4, 'min_margin': 0.01, 'min_confidence': 0.175} | v1 | 261c68adb064ef68… |
| 2.0.0 | TF-IDF (word_char_union) + Logistic Regression | {'vectorizer': 'union_w1_2_c2_5', 'normalizer': 'v2_placeholders', 'C': 100.0, 'class_weight': None} | {'min_coverage': 0.7, 'min_margin': 0.4, 'min_confidence': 0.6} | v2 | 6ed1540427c63362… |

## Conjuntos del dominio

> **Clasificador** = argmax sobre todas las frases. **Tutor** = con abstención: «Acc. aceptadas» solo sobre las aceptadas; «Incorrectas/total» = aceptadas con intent equivocado / todas las frases.

| Conjunto | Versión | n | Accuracy | F1 macro | Aceptación | Abstención | Acc. aceptadas | Incorrectas/total | F1 macro tras abst. |
|---|---|---|---|---|---|---|---|---|---|
| independent_eval | 1.0.0 | 300 | 0.7400 | 0.7400 | 0.9167 | 0.0833 | 0.7745 | 0.2067 | 0.7377 |
| independent_eval | 2.0.0 | 300 | 0.9667 | 0.9667 | 0.9500 | 0.0500 | 0.9860 | 0.0133 | 0.9604 |
| test_v1 | 1.0.0 | 48 | 0.4792 | 0.4532 | 0.8542 | 0.1458 | 0.5122 | 0.4167 | 0.4468 |
| test_v1 | 2.0.0 | 48 | 0.9583 | 0.9548 | 0.9583 | 0.0417 | 1.0000 | 0.0000 | 0.9766 |
| test_v2 | 1.0.0 | 240 | 0.7417 | 0.7425 | 0.8583 | 0.1417 | 0.7864 | 0.1833 | 0.7237 |
| test_v2 | 2.0.0 | 240 | 0.9542 | 0.9541 | 0.8542 | 0.1458 | 0.9854 | 0.0125 | 0.9057 |

### F1 por intent en la evaluación independiente

| Intent | v1 F1 clasif. | v2 F1 clasif. | v1 F1 tras abst. | v2 F1 tras abst. | v1 abst. | v2 abst. |
|---|---|---|---|---|---|---|
| cambiar_directorio | 0.6102 | 0.9492 | 0.5965 | 0.9474 | 4 | 2 |
| consultar_ubicacion | 0.8814 | 0.9677 | 0.8814 | 0.9667 | 0 | 1 |
| copiar_archivo | 0.7234 | 0.9655 | 0.7234 | 0.9655 | 1 | 1 |
| crear_archivo | 0.8387 | 0.9677 | 0.7931 | 0.9310 | 4 | 3 |
| crear_directorio | 0.8254 | 0.9333 | 0.8525 | 0.9492 | 0 | 0 |
| eliminar_archivo | 0.6792 | 0.9831 | 0.6792 | 0.9831 | 5 | 1 |
| leer_archivo | 0.6667 | 0.9836 | 0.6522 | 1.0000 | 5 | 0 |
| limpiar_terminal | 0.8955 | 0.9831 | 0.8923 | 0.9831 | 1 | 1 |
| listar_archivos | 0.7273 | 0.9831 | 0.7097 | 0.9655 | 3 | 2 |
| mover_archivo | 0.5526 | 0.9508 | 0.5970 | 0.9123 | 2 | 4 |

### Pares críticos (a→b / b→a)

| Conjunto | Versión | crear_directorio / cambiar_directorio (clasif.) | mover_archivo / copiar_archivo (clasif.) | listar_archivos / leer_archivo (clasif.) | eliminar_archivo / mover_archivo (clasif.) | aceptadas |
|---|---|---|---|---|---|---|
| independent_eval | 1.0.0 | 0/3 | 0/10 | 0/10 | 4/2 | 0/2; 0/9; 0/8; 2/2 |
| independent_eval | 2.0.0 | 0/2 | 0/2 | 1/0 | 0/0 | 0/1; 0/1; 0/0; 0/0 |
| test_v1 | 1.0.0 | 0/4 | 0/1 | 1/3 | 0/2 | 0/4; 0/1; 0/3; 0/1 |
| test_v1 | 2.0.0 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0; 0/0; 0/0; 0/0 |
| test_v2 | 1.0.0 | 0/2 | 1/4 | 2/5 | 2/4 | 0/2; 1/4; 2/3; 2/1 |
| test_v2 | 2.0.0 | 1/0 | 0/0 | 0/0 | 0/0 | 0/0; 0/0; 0/0; 0/0 |

## OOD de evaluación (abstención por categoría; razón correcta según MANIFEST)

| Versión | Abstención total | Razón correcta | ambiguous (abst. / razón) | invalid (abst. / razón) | multi_intent (abst. / razón) | negative (abst. / razón) | out_of_domain (abst. / razón) | unsupported (abst. / razón) | Negativas → rm |
|---|---|---|---|---|---|---|---|---|---|
| 1.0.0 | 0.7836 | 0.7388 | 0.3182 / 0.3182 | 1.0000 / 1.0000 | 0.7273 / 0.4545 | 0.9091 / 0.9091 | 1.0000 / 1.0000 | 0.7500 / 0.7500 | 1 |
| 2.0.0 | 0.9179 | 0.9104 | 0.7273 / 0.7273 | 1.0000 / 1.0000 | 0.8182 / 0.7727 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 0.9583 / 0.9583 | 0 |

- Aceptadas por error (1.0.0): [ambiguous] «haz algo con el archivo» → `mv`; [ambiguous] «ayuda con la carpeta» → `cd`; [ambiguous] «el archivo notas.txt» → `mv`; [ambiguous] «no sé qué hacer con esto» → `pwd`; [ambiguous] «quiero hacer una cosa en la terminal» → `clear`; [ambiguous] «necesito un comando» → `touch`; [ambiguous] «carpeta proyectos» → `cd`; [ambiguous] «el directorio ese» → `rm`; [ambiguous] «gestiona mis archivos» → `ls`; [ambiguous] «haz lo que tengas que hacer con la carpeta src» → `cd`; [ambiguous] «trabaja con el archivo main.py» → `mv`; [ambiguous] «haz lo mismo con el otro» → `mkdir`; [ambiguous] «quiero organizar todo» → `clear`; [ambiguous] «algo de archivos» → `ls`; [ambiguous] «procesa la carpeta descargas» → `cd`; [negative] «no hace falta que listes los archivos» → `ls`; [negative] «no renombres informe.txt» → `rm`; [multi_intent] «mueve informe.txt a docs y muéstrame su contenido» → `ls`; [multi_intent] «dime dónde estoy y lista lo que hay» → `cat`; [multi_intent] «limpia la pantalla y después enséñame en qué carpeta estoy» → `pwd`; [multi_intent] «muestra el contenido de tareas.txt y luego limpia la pantalla» → `ls`; [multi_intent] «sube un nivel y lista los archivos» → `ls`; [multi_intent] «ve a la carpeta descargas y borra instalador.zip» → `cd`; [unsupported] «comprime la carpeta proyectos en un zip» → `cd`; [unsupported] «haz ping a google.com» → `mv`; [unsupported] «busca todos los archivos .py en el sistema» → `ls`; [unsupported] «reinicia el ordenador desde la terminal» → `cat`; [unsupported] «crea un usuario nuevo en el sistema» → `touch`; [unsupported] «¿cómo creo un enlace simbólico a un archivo?» → `touch`
- Aceptadas por error (2.0.0): [ambiguous] «quiero hacer una cosa en la terminal» → `clear`; [ambiguous] «el directorio ese» → `mkdir`; [ambiguous] «tengo un problema con un fichero» → `touch`; [ambiguous] «haz lo mismo con el otro» → `cp`; [ambiguous] «quiero organizar todo» → `clear`; [ambiguous] «algo de archivos» → `ls`; [multi_intent] «mueve informe.txt a docs y muéstrame su contenido» → `mv`; [multi_intent] «dime dónde estoy y lista lo que hay» → `pwd`; [multi_intent] «muestra el contenido de tareas.txt y luego limpia la pantalla» → `cat`; [multi_intent] «sube un nivel y lista los archivos» → `ls`; [unsupported] «muéstrame las últimas 10 líneas de errores.log» → `cat`

## Criterios de promoción (§5)

docs/CONTRACT_PHASE3_1.md §5 (educativo): F1 macro y accuracy de aceptadas mayores en la evaluación independiente, sin aumentar la aceptación de frases OOD de evaluación.

| Criterio | v1 | v2 | Cumple |
|---|---|---|---|
| independent_f1_macro_improves | 0.7400 | 0.9667 | sí |
| independent_accepted_accuracy_improves | 0.7745 | 0.9860 | sí |
| ood_eval_acceptance_not_increased | 0.2164 | 0.0821 | sí |

**La v2 cumple los criterios de promoción.** La decisión de promover la toma el responsable de la fase (manage_models promote); este script no promueve.
