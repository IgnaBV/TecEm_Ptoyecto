# Motor educativo (educational_model)

> **Estado: Fase 3.1.** Modelo **activo: v1 (1.0.0)** (F1 macro en test v1 0,45). **Candidato v2 (2.0.0)** entrenado y evaluado: F1 macro CV 0,900 ± 0,021; evaluación independiente: accuracy 0,967, accuracy de aceptadas 0,986. La v2 cumple los criterios de promoción del contrato (§5), pero **no se ha promovido**: lo decide el responsable de la fase (`python -m machine_learning.manage_models promote --engine educational --version 2.0.0`). Ver «Fase 3.1: modelo v2».

## Propósito

Interpretar instrucciones escritas por el estudiante en lenguaje natural (español) y recomendar el comando Linux adecuado, como base del **tutor IA** del Laboratorio. Ejemplo: *"¿cómo veo qué hay en esta carpeta?"* → `ls`.

## Dataset v2 (Fase 3.1): `data/raw/commands.csv`

> **Procedencia: todo el dataset está redactado para el proyecto por el desarrollador asistido por IA. No son instrucciones de estudiantes reales.** El dataset v1 (240 filas) se conserva congelado en `data/v1/` y su test solo se usa como conjunto de regresión histórico.

UTF-8, **1 200 filas**, 10 intents × 120 filas, **666 frases base independientes** (65–67 por intent) y 534 variantes. Columnas: `id,text,intent,command,source,group_id,base_id`.

| Columna | Descripción |
|---|---|
| `id` | `edu2_0001`… |
| `source` | `authored_base` (frase base) o `authored_variant` (variante derivada de una base). |
| `group_id` | `<intent>_gNNN`: una base y su variante (como mucho una) comparten grupo; el split y la CV son por grupo. |
| `base_id` | `<intent>_bNNN`: la frase base de la que deriva la fila (en las bases, ella misma). |

**Cómo se genera** (`build_dataset.py`, determinista, semilla 42):

1. **Bases**: escritas a mano, una por línea, en `data/source/base_phrases_v2.txt` (archivo de datos versionado). No son producto combinatorio de plantillas. Cubren imperativo tú/usted, infinitivo, nominalizaciones ("Creación de un directorio…"), preguntas directas e indirectas, primera persona ("quiero…", "necesito…"), registro estudiantil ("me he liado…", "¿cómo me cargo un archivo?"), sinónimos (borrar/eliminar/quitar/suprimir; mover/trasladar/pasar/llevar/renombrar; copiar/duplicar/hacer una copia/respaldar; leer/ver contenido/mostrar lo que tiene/abrir para leer; listar/ver qué hay/enumerar; entrar/ir/moverme a/situarme/cambiar a; crear carpeta/directorio/nueva carpeta; dónde estoy/ruta actual; limpiar/borrar/despejar la pantalla) y nombres de archivo y rutas variados (extensiones, `~/`, `../`, `./`, rutas absolutas).
2. **Pares contrastivos** deliberados: "haz la carpeta fotos" (`mkdir`) / "Entra en la carpeta fotos" (`cd`) / "crea un archivo nuevo dentro de la carpeta fotos" (`touch`); "muévete a la carpeta descargas" (`cd`) / "mueve notas.txt a la carpeta documentos" (`mv`); "copia el archivo a la carpeta de arriba" (`cp`) / "mueve el archivo a la carpeta de arriba" (`mv`); "ver el contenido de la carpeta descargas" (`ls`) / "ver el contenido del archivo notas.md" (`cat`); "borra la pantalla de la terminal" (`clear`) / "borra el archivo notas.txt" (`rm`); "Quiero eliminar la copia que hice de notas.txt" (`rm`).
3. **Variantes** (`authored_variant`, como mucho una por base, semilla `42:<base_id>`): `typo` (sin tildes, errores verosímiles de `TYPO_MAP`: b/v, ll/y, c/s/z, h omitida, letra omitida, "n" ante p/b, k por qu; nunca en nombres de archivo ni letras dobles nuevas), `colloquial` ("q", "pa", "porfa", "oye", "profe,", "plis"…) y `rename` (otro nombre de archivo de la misma extensión, ≤ 20 % de las variantes de cada intent). Resultado: 348 `typo`, 152 `colloquial`, 34 `rename`.
4. **Filtros**: bases duplicadas tras normalizar → error; filas iguales o casi-duplicadas del **test v1** → se eliminan (resultado: 0, porque las bases se redactaron evitándolo); variantes duplicadas o casi-duplicadas de **otro grupo** → se descartan (1 duplicada); selección de variantes hasta 120 filas por intent.
5. Estadísticas del proceso en `data/raw/commands_build_stats.json`.

**Casi-duplicados** (criterio común, `preprocessing.near_duplicate_pairs`): iguales tras `normalize_text` o coseno TF-IDF de caracteres 3–5 ≥ 0,90. Garantías (tests): 0 con el test v1, 0 entre grupos distintos del dataset, 0 entre train y test v2.

**Evaluación independiente**: `preprocessing --exclude-eval` elimina de **train** los casi-duplicados de `data/evaluation/independent_eval.csv` y `ood_eval.csv` si existen (solo informa conteos, nunca textos). No se ejecuta por defecto: se lanza después de congelar la evaluación.

**Split v2**: `StratifiedGroupKFold` por `group_id` (80/20, semilla 42): 960 train / 240 test (96/24 por intent), 0 grupos compartidos.

**Diversidad** (reporte): proporción de bigramas distintos 0,37 (0,50 solo bases); coseno medio intra-intent 0,077 (inter-intent 0,027); máximo coseno entre grupos distintos de un mismo intent 0,76 (`consultar_ubicacion`).

**Calibración de abstención v2**: `data/abstention/ood_calibration_v2.csv`, 127 frases redactadas (`source = authored_ood_v2`): fuera de dominio 30, no soportadas (otros comandos Linux) 25, negativas 20, multi-intención 20, ambiguas/vagas 20 y no válidas 12. Sin casi-duplicados con el dataset v2 ni con los OOD v1. Los `ood_calibration.csv` y `ood_evaluation.csv` de la v1 siguen en la misma carpeta sin cambios.

**Exclusión de la evaluación (ejecutada)**: `preprocessing --exclude-eval` eliminó **14** filas de train casi-duplicadas de la evaluación independiente (se compararon sus 434 frases; por intent: cambiar_directorio 2, consultar_ubicacion 3, copiar_archivo 1, crear_archivo 1, eliminar_archivo 2, limpiar_terminal 2, listar_archivos 1, mover_archivo 2). Train queda en **946** frases y test v2 en 240. Desde ese momento el dataset está **congelado**: no se corrige en función de errores de evaluación.

Reporte del dataset v2: `../reports/versions/educational/2.0.0/educational_dataset_report.{json,md}` (la raíz de `reports/` es del modelo activo v1).

## Dataset v1 (Fase 2–3, histórico; copia en `data/v1/`)

UTF-8, 240 filas, 10 intents × 24 filas (equilibrado), 120 `group_id` (12 por intent).

| Columna | Descripción |
|---|---|
| `id` | Identificador único (`edu_0001`…). |
| `text` | Instrucción o pregunta en español, tal como la escribiría un estudiante. |
| `intent` | **Variable objetivo** (conjunto cerrado de 10 clases). |
| `command` | Comando base asociado al intent. |
| `source` | `manual` (frase base redactada a mano) o `synthetic_variation` (variante derivada artificialmente). |
| `group_id` | `<intent>_gNN`: una frase base y su variante comparten grupo, para que el split no reparta una misma plantilla entre train y test. |

| Intent | Comando |
|---|---|
| `crear_directorio` | `mkdir` |
| `crear_archivo` | `touch` |
| `listar_archivos` | `ls` |
| `cambiar_directorio` | `cd` |
| `consultar_ubicacion` | `pwd` |
| `eliminar_archivo` | `rm` |
| `copiar_archivo` | `cp` |
| `mover_archivo` | `mv` |
| `leer_archivo` | `cat` |
| `limpiar_terminal` | `clear` |

### Procedencia

Todas las frases están **redactadas para el proyecto**; ninguna procede de usuarios reales.

- `manual` (120): frases base escritas a mano en `build_dataset.py` (`BASE_PHRASES`), con registros variados: formal ("Cree un directorio llamado proyectos."), informal ("hazme una carpeta pa las fotos del viaje"), preguntas, infinitivo, primera persona ("quiero…", "necesito…") y sinónimos (carpeta/directorio, archivo/fichero, borrar/eliminar/quitar/suprimir).
- `synthetic_variation` (120): una variante por frase base generada de forma determinista (semilla 42): sin tildes ni `¿ ¡`, uno o dos errores ortográficos de los que comete de verdad un estudiante (`TYPO_MAP`: b/v "archibo", "nueba"; ll/y "yamado", "pantaya"; c/s/z "nesesito", "hasme"; h omitida "ai"; "n" ante p/b "linpio", "canbiar"; letra omitida "carpta", "diretorio"; vecina del teclado "terminak"; "kiero"), a veces abreviaturas de chat ("q", "pa", "xq", "tb") y cambio de registro ("porfa", "oye", "plis"). Si la frase no tiene ninguna palabra de `TYPO_MAP`, el error de respaldo es una letra omitida o cambiada por una vecina del teclado (sin transposiciones ni letras duplicadas). Nunca se tocan nombres de archivo o rutas.

Ambigüedades resueltas a propósito: "ver el contenido **del archivo**" → `leer_archivo` y "ver el contenido **de la carpeta**" → `listar_archivos`; "moverme a la carpeta" → `cambiar_directorio` y "mover el archivo" → `mover_archivo`; "borra la pantalla" → `limpiar_terminal` y "borra el archivo" → `eliminar_archivo`. `eliminar_archivo` solo cubre archivos (no directorios) y `copiar_archivo` también (no hay copias recursivas de carpetas, que serían `cp -r`). Se evitan verbos ambiguos ("abre el directorio", "quita de en medio", "quitar el fichero de esta carpeta").

### Casi-duplicados

Se compara cada frase de test con todas las de train sobre `text_normalized` (`difflib.SequenceMatcher` y Jaccard de tokens). Tras la limpieza no hay ningún par con ratio ≥ 0.85 ni Jaccard ≥ 0.8 (máximo observado: 0.781 / 0.625); los tests `test_no_near_duplicates_*` lo garantizan para train/test y entre grupos distintos de un mismo intent (lo que protege también los pliegues de CV). Los pares parecidos que quedan son de intents distintos con la misma estructura ("¿qué comando uso para hacer un directorio?" / "…para navegar entre directorios?") y se mantienen a propósito como contraste.

## Preprocesamiento (`preprocessing.py`)

1. Carga y **valida** (`validate_dataset`): columnas, textos vacíos, intents válidos, coherencia intent↔command, ids únicos, duplicados exactos y normalizados. Devuelve `ValidationResult` (errores/advertencias); solo lanza excepción con `strict=True`.
2. **Deduplica** tras normalizar (`remove_duplicates`, conserva el primero).
3. Añade `text_normalized` (se conserva `text`).
4. **Divide** ≈80/20 con `common.splitting.stratified_group_split` (por `group_id`, estratificado por `intent`, semilla 42) y verifica 0 grupos compartidos.
5. Compara los vectorizadores candidatos usando solo train (ver abajo).
6. Escribe `data/processed/train.csv` y `test.csv` (con `base_id` en la v2) y los reportes. Dataset v2: `../reports/versions/educational/2.0.0/educational_dataset_report.{json,md}` (en la v1 iban a la raíz de `reports/`).
7. Opcional `--exclude-eval`: quita de train los casi-duplicados de la evaluación independiente (ver arriba).

### Decisiones

- **Tildes**: se pliegan por defecto (`normalize_text(..., fold_accents=True)`), porque el dataset y los estudiantes escriben a menudo sin tildes. La `ñ` se conserva (`keep_enye=True`). Ambas opciones son configurables.
- **Stopwords**: no se eliminan. En frases tan cortas, "no", "dónde", "qué", "en" o "a" cambian la intención; TF-IDF ya pondera a la baja los términos frecuentes.
- **Puntuación**: se quitan `¿?¡!,;:`, comillas y paréntesis; se conservan `.`, `/`, `~`, `-`, `_` dentro de nombres y rutas (`notas.txt`, `~/docs`, `config-servidor`, `..`). El punto final de frase se elimina.
- **Tokenización de palabras**: `token_pattern=r"(?u)[^\s]+"` para no perder palabras de una letra ni partir nombres de archivo.
- **N-gramas**: los de caracteres (`char_wb`, 2–5) hacen robusto el modelo ante errores ortográficos: "directoro" comparte casi todos sus n-gramas con "directorio", así que no queda fuera de vocabulario aunque la palabra completa sí lo esté.

### Vectorizadores candidatos (sin ajustar)

`build_vectorizer(config)` devuelve un `TfidfVectorizer`/`FeatureUnion` **sin ajustar** con `preprocessor=normalize_text`:

- `word_1_2`: palabras, n-gramas (1, 2).
- `char_wb_2_5`: caracteres con bordes de palabra, (2, 5).
- `word_char_union`: unión de ambos.

`evaluate_vectorizer_candidates(train_df)` **solo recibe train**: mide tamaño de vocabulario y sparsity sobre todo train, y el % de términos fuera de vocabulario (OOV) mediante validación cruzada por grupos dentro de train (`group_kfold_splits`: `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)`; cada pliegue tiene las 10 clases en validación y 0 grupos compartidos). No entrena ningún clasificador ni calcula métricas de clasificación. El reporte incluye además un OOV sobre test rotulado como **descriptivo** (`describe_test_oov`, `used_for_selection: false`), que no se usa para elegir.

**Protocolo para la Fase 3:** la selección de configuración (vectorizador e hiperparámetros) se hará con esa misma CV por grupos sobre train; `test.csv` solo se usa una vez, en la evaluación final del modelo elegido.

## Fase 3.1: modelo v2 (2.0.0)

Artefactos en `../trained_models/versions/educational/2.0.0/` (mismos nombres que el activo) y reportes en
`../reports/versions/educational/2.0.0/` (`educational_training_report`, `educational_evaluation_report`, `educational_dataset_report`).
Comparación: `../reports/comparisons/educational_v1_vs_v2.{json,md}`. Ningún script escribe en la raíz de `trained_models/` ni de `reports/`, ni promueve.

### Archivos nuevos o cambiados

| Archivo | Cambio |
|---|---|
| `train.py` | `--version` (por defecto `2.0.0`); rejilla de 192 configuraciones; calibración v2 de la abstención; salida versionada. No lee `data/evaluation/` (lo verifica un test). |
| `evaluate.py` | `--version`; métricas del clasificador y del tutor (con abstención) en test v2, evaluación independiente y test v1; OOD por categoría con el mapeo del `MANIFEST`. |
| `compare.py` | `python -m machine_learning.educational_model.compare`: v1 frente a v2 en los mismos conjuntos y criterios del §5. Determinista. |
| `abstention.py` | Reglas léxicas v2, umbral opcional por clase y mensajes v2. Las funciones v1 no cambian. |
| `inference.py` | Lee `rules_version`, `messages_version` y `min_confidence_by_class` de los metadatos; si faltan (artefacto v1) usa el comportamiento v1. El contrato de `predict` no cambia. |
| `preprocessing.py` | Nueva `normalize_text_v2` (no se toca `normalize_text`, que referencian los pickles v1). |

### Entrenamiento v2

- **Normalización nueva** `normalize_text_v2`: aplica `normalize_text` y sustituye los nombres de archivo (`notas.txt`, `.bashrc`) por `__f__` y las rutas (`~/docs`, `/etc/x`) por `__r__`. Se conservan `..`, `.`, `~` y `../`. Motivo: la v1 memorizaba nombres concretos. En CV la sustitución sube el F1 macro unos 3–5 puntos en todas las familias.
- **Rejilla** (192 configuraciones, todas LogisticRegression lbfgs, `max_iter=5000`, semilla 42): 8 vectorizadores — palabras (1,1) y (1,2); `char_wb` (2,4), (2,5) y (3,5); `FeatureUnion` palabras+caracteres (1,1)+(2,4), (1,2)+(2,5) y (1,2)+(3,5) — × 2 normalizaciones (v1, v2) × C ∈ {1, 3, 10, 30, 100, 300} × `class_weight` ∈ {None, balanced}.
- **Selección**: `StratifiedGroupKFold(5, shuffle=True, random_state=42)` por `group_id` sobre train (946 frases), con el Pipeline completo re-ajustado en cada pliegue. Criterio: media de F1 macro (desempate: menor desviación y orden de la rejilla). Baselines `DummyClassifier`.
- **Elegido**: `union_w1_2_c2_5` (palabras 1–2 + `char_wb` 2–5) con `normalize_text_v2`, C = 100, sin `class_weight`. CV F1 macro **0,8997 ± 0,0211**, accuracy 0,9006 ± 0,0205 (Dummy most_frequent 0,0183; stratified 0,0867 ± 0,0105).
- Mejor por familia (F1 macro CV): unión+v2 0,900; `char_wb`+v2 0,896; unión+v1 0,873; `char_wb`+v1 0,858; palabras+v2 0,831; palabras+v1 0,808. Las diferencias entre las mejores configuraciones son menores que una desviación.

### Abstención v2

Orden (gana la primera): `empty_input` → `invalid_input` → `out_of_scope` (negación v2, tarea no soportada o cobertura < `min_coverage`) → `ambiguous` (multiacción v2 o margen < `min_margin`) → `low_confidence` (probabilidad < `min_confidence`).

- **Negación v2**: más formas negadas (imperativo negativo/subjuntivo de todos los verbos de acción: "no renombres", "no dupliques", "tampoco copies"), "ni" y perífrasis ("no hace falta que…", "no es necesario…", "no tengo que…"). Excepciones: verbos de conocimiento o capacidad ("no sé cómo…", "no sé borrar…", "no puedo entrar…") y oraciones de relativo ("el archivo que no necesito").
- **Multiacción v2**: más verbos por acción, coordinadores "luego/después/entonces/antes…" y comas o punto y coma como separador de cláusulas ("crea la carpeta, entra en ella").
- **Tareas no soportadas** (nuevo, → `out_of_scope`): lexicón general de administración de Linux (instalar, permisos, procesos, red, comprimir, buscar, contar, ordenar, editores, usuarios…). "usuario" tras "de/del" no cuenta ("directorio de usuario" = HOME).
- Ninguna regla contiene frases concretas: son listas de formas verbales y de conceptos. En train (en dominio) la negación y la multiacción se disparan en 1 frase cada una ("mueve el archivo, no lo copies, …") y "no soportada" en 0. En la calibración OOD (127 frases) aciertan 20/20 negativas, 20/20 multiacción y 24/25 no soportadas.
- **Umbrales**: rejilla de 4 620 combinaciones (cobertura 0–0,9 × margen 0–0,6 × confianza 0–0,8), evaluada con probabilidades **fuera de pliegue** de train (la cobertura usa el vocabulario de cada pliegue) + `ood_calibration_v2.csv`. Se minimiza *aceptadas incorrectas en dominio / n + aceptadas OOD / n OOD* con aceptación OOF ≥ 0,80. El contrato pide ≥ 0,70; se deja margen porque las frases nuevas suelen recibir menos confianza que las de train. Elegido: `min_coverage` 0,7, `min_margin` 0,4, `min_confidence` 0,6. Resultado OOF: aceptación 0,802, accuracy de aceptadas 0,961, aceptadas incorrectas 0,032. Calibración OOD: aceptación 0,047 (sin umbrales, solo con reglas, sería 0,386).
- **Umbral por clase**: se evaluó con validación cruzada interna (elegir en la mitad de los pliegues OOF y medir en la otra). Baja el coste (0,075 frente a 0,084), pero la aceptación cae a 0,74 de media y queda por debajo de 0,80 en una de las mitades, así que **no se adopta** (`min_confidence_by_class = null`).
- **Mensajes v2**: negación → "Entiendo que NO quieres hacer esa acción… no te recomiendo ningún comando"; no soportada → "queda fuera de lo que sé recomendar… para no darte uno incorrecto"; multiacción → "mezcla varias acciones (crear y borrar). ¿Cuál quieres hacer primero?"; margen bajo → "podría corresponder a X o Y. ¿Puedes aclarar…?"; baja confianza → "No puedo recomendarte un comando con suficiente confianza. ¿Puedes reformular…?".

### Resultados v2 (cifras reales)

**Clasificador** = argmax sobre todas las frases. **Tutor** = con abstención: la accuracy se calcula solo sobre las aceptadas, e "incorrectas/total" son las recomendaciones equivocadas sobre todas las frases.

| Conjunto | Versión | Accuracy | F1 macro | Aceptación | Acc. aceptadas | Incorrectas/total |
|---|---|---|---|---|---|---|
| Evaluación independiente (300) | v1 | 0,740 | 0,740 | 0,917 | 0,775 | 0,207 |
| Evaluación independiente (300) | **v2** | **0,967** | **0,967** | 0,950 | **0,986** | 0,013 |
| Test v2 (240) | v1 | 0,742 | 0,743 | 0,858 | 0,786 | 0,183 |
| Test v2 (240) | **v2** | 0,954 | 0,954 | 0,854 | 0,985 | 0,013 |
| Test v1 (48, regresión) | v1 | 0,479 | 0,453 | 0,854 | 0,512 | 0,417 |
| Test v1 (48, regresión) | **v2** | 0,958 | 0,955 | 0,958 | 1,000 | 0,000 |

OOD de evaluación (134 frases; abstención por categoría, v1 → v2): fuera de dominio 1,00 → 1,00; no soportadas 0,75 → 0,96; negativas 0,91 → 1,00; ambiguas 0,32 → 0,73; multiacción 0,73 → 0,82; no válidas 1,00 → 1,00. Total 0,784 → 0,918; razón correcta según el MANIFEST 0,739 → 0,910. En la v2 ninguna negativa recomienda `rm` (en la v1, 1).

Pares críticos en la evaluación independiente (clasificador, a→b / b→a, v1 → v2): crear/cambiar directorio 0/3 → 0/2; mover/copiar 0/10 → 0/2; listar/leer 0/10 → 1/0; eliminar/mover 4/2 → 0/0. Errores de la v1 corregidos: "borra el archivo notas.txt" → `rm` (la v1 daba `mv`), "entra en la carpeta X" → `cd`, "muestra el contenido de X.txt" → `cat` y "copia X a Y" → `cp`.

Criterios del §5 (evaluación independiente):
- F1 macro 0,740 → 0,967 ✔
- accuracy de aceptadas 0,775 → 0,986 ✔
- aceptación OOD 0,216 → 0,082 (no aumenta) ✔

**La v2 cumple los criterios**; la promoción queda pendiente de decisión.

### Fallos estructurales observados en la evaluación final (documentados, no corregidos)

La evaluación independiente se ejecutó una sola vez, con el modelo ya fijado, y no se ajustó nada después.

- **Frases vagas aceptadas** ("quiero organizar todo" → `clear`, "algo de archivos" → `ls`): el clasificador da confianza alta a frases sin una acción concreta si contienen palabras del dominio. Abstención en ambiguas: 0,73.
- **Multiacción no detectada** cuando los verbos no están en el lexicón de acciones ("muéstrame", "dime dónde estoy", "sube un nivel"). Abstención en multiacción: 0,82.
- **`head`/`tail` aceptados como `cat`** ("las últimas 10 líneas de errores.log"): están cerca del dominio y el lexicón de no soportadas no cubre "líneas".

### Limitaciones

- **Dataset redactado por el desarrollador con ayuda de IA, no por estudiantes reales.** El rendimiento con estudiantes reales probablemente será menor.
- **La evaluación independiente la redactó el mismo tipo de autor** (IA, a ciegas del dataset): puede compartir su sesgo de estilo. Un indicio: incluso la v1 obtiene en ella 0,74 de accuracy, frente a 0,48 en su propio test. Sus cifras pueden ser optimistas.
- **El test v1 se inspeccionó en la Fase 2**: solo sirve como regresión histórica.
- **Conjuntos pequeños** (300 + 134 frases de evaluación; con 30 por intent, una frase ≈ 3,3 puntos de recall).
- **Sin parámetros**: no extrae nombres, rutas ni opciones; solo el comando base.
- **Abstención heurística**: la probabilidad no garantiza que la frase pertenezca al dominio, la cobertura es una heurística y las reglas léxicas solo cubren el español y las formulaciones previstas.

## Fase 3: entrenamiento, abstención e inferencia (v1, histórico)

### Archivos

| Archivo | Contenido |
|---|---|
| `train.py` | CV por grupos sobre train, selección, refit, calibración de la abstención, guardado del artefacto y reporte. |
| `evaluate.py` | Evaluación del artefacto **cargado** sobre test, Dummy, pares confundidos, OOD de evaluación y ejemplos del enunciado. |
| `abstention.py` | Reglas de abstención (a–e) y señal de dominio por cobertura de vocabulario. |
| `catalog.py` | Intent → `command`, `explanation`, `syntax`, `example` (exactamente las 10 clases). |
| `inference.py` | `EducationalPredictor` (contrato `docs/CONTRACT_PHASE3.md` §3). |
| `data/abstention/ood_calibration.csv` | 53 frases OOD para elegir umbrales. |
| `data/abstention/ood_evaluation.csv` | 30 frases OOD distintas, solo para evaluar. |

Artefactos (ignorados en Git, se regeneran con `train`): `../trained_models/educational_pipeline.joblib` y `educational_metadata.json`. Reporte: `../reports/educational_training_report.{json,md}`.

### Decisiones

- **Pipeline guardado** = `Pipeline([("tfidf", TfidfVectorizer|FeatureUnion con preprocessor=normalize_text), ("clf", LogisticRegression(random_state=42, max_iter=5000))])`. La normalización va dentro del vectorizador, así que la inferencia reproduce el preprocesamiento sin reajustar nada.
- **Grid (24 configuraciones)**: 3 familias × 2 rangos de n-gramas × C ∈ {0.1, 1, 10, 100}. `word` (1,1) y (1,2); `char_wb` (2,4) y (2,5); unión `word(1,1)+char_wb(2,4)` y `word(1,2)+char_wb(2,5)`. `class_weight` no se explora: train está casi equilibrado (18–20 frases por clase).
- **Validación**: `group_kfold_splits` (`StratifiedGroupKFold(5, shuffle=True, random_state=42)`, solo train, por `group_id`) y `cross_validate` con el Pipeline completo, así que el TF-IDF se ajusta dentro de cada pliegue. Selección por media de `f1_macro`; desempate por menor desviación y orden del grid. Se registran accuracy, balanced accuracy y precision/recall/F1 macro y weighted por pliegue. Baselines: `DummyClassifier` `most_frequent` y `stratified`.
- **Refit** del mejor en todo train y **una única evaluación** en test.
- **Abstención** (orden): `empty_input` → `invalid_input` (sin letras, > 300 caracteres, > 50 % de símbolos o ningún fragmento con aspecto de palabra) → `out_of_scope` (negación explícita de una acción, p. ej. "no quiero borrar", pero no "ya no lo necesito"; o cobertura de vocabulario < `min_coverage`) → `ambiguous` (≥ 2 acciones distintas coordinadas, "crear y eliminar", o margen top1−top2 < `min_margin`) → `low_confidence` (probabilidad máxima < `min_confidence`). La **cobertura** es la media, sobre las palabras de contenido (sin palabras funcionales ni rutas/nombres de archivo), de 1 si la palabra está en el vocabulario de palabras del TF-IDF ajustado o, si hay parte `char_wb`, de la fracción de sus n-gramas (≥ 3 caracteres) conocidos.
- **Umbrales**: rejilla de 1 800 combinaciones evaluada con probabilidades **fuera de muestra de train** (`cross_val_predict`, mismos pliegues; la cobertura usa el vocabulario de cada pliegue) y con `ood_calibration.csv`. Se maximiza la aceptación correcta en dominio con rechazo OOD de calibración ≥ 85 %. Se probaron 80/85/90/95 %: con 90 % la aceptación en dominio (OOF) cae de 0.81 a 0.51 para rechazar solo 2 frases OOD más (48/53 frente a 46/53), por eso se fijó 85 %. **`test.csv` no se usa** para elegir umbrales.
- **La probabilidad de LogisticRegression no garantiza que la entrada esté en el dominio**: siempre reparte probabilidad entre las 10 clases ("¿Cómo hago una pizza?" obtiene 0.46). Por eso las reglas léxicas y la cobertura van antes del umbral de confianza.
- Las frases OOD son **sintéticas y redactadas a mano** (`source = synthetic_handwritten_ood`).

### Resultados (Fase 3, v1)

Cifras de la ejecución real (`../reports/educational_training_report.md` tiene el detalle completo).

- **Elegido**: `word_1_2`, C = 10. F1 macro CV **0.4766 ± 0.0501** (accuracy 0.5178 ± 0.0712).
- Top 5 CV (F1 macro): `word_1_2`/C10 0.4766 ± 0.0501; `word_1_2`/C1 0.4648 ± 0.0609; `char_wb_2_4`/C100 0.4631 ± 0.0685; `word_1_2`/C100 0.4628 ± 0.0688; `char_wb_2_4`/C10 0.4603 ± 0.0668. Las diferencias entre los mejores están muy por debajo de una desviación.
- Dummy en CV: `most_frequent` 0.0170 ± 0.0033, `stratified` 0.1068 ± 0.0467.
- **Test (n = 48)**: accuracy 0.4792, balanced accuracy 0.5083, F1 macro 0.4532, F1 weighted 0.4423 (Dummy: F1 macro 0.0154 y 0.0444).
- Más confundidos en test: `cambiar_directorio` → `crear_directorio` (4, p. ej. "Vaya al directorio documentos."), `leer_archivo` → `listar_archivos` (3, "Muestre el contenido del archivo notas.txt."), `cambiar_directorio` → `mover_archivo` (2), `consultar_ubicacion` → `limpiar_terminal` (2, "Dime la ubicación actual en la terminal"), `crear_archivo` → `crear_directorio` (2). `cambiar_directorio` y `mover_archivo` tienen F1 0 en test. El modelo se apoya en sustantivos ("directorio", "terminal", "contenido") más que en el verbo, algo esperable con ~19 frases por clase en las que cada grupo es una paráfrasis distinta.
- **Umbrales**: `min_coverage` 0.4, `min_margin` 0.01, `min_confidence` 0.175.
- **OOD de evaluación (30)**: abstención 0.90 (27/30); razón esperada 0.83. Negaciones y multiacción 6/6, basura 3/3, otros comandos Linux 3/3, fuera de dominio 8/9, vagas 1/3. Aceptadas por error: "¿Cómo cambio el fondo de pantalla?" → `mv`, "necesito ayuda con un fichero" → `touch`, "¿y ahora qué?" → `pwd`. Ninguna negación recomienda `rm`.
- **Ejemplos del enunciado**: pizza → `out_of_scope`; "Reinicia mi computadora" → `out_of_scope`; "Quiero crear y eliminar una carpeta" → `ambiguous`; "No quiero borrar este archivo" → `out_of_scope`; `""` → `empty_input`; "asdkj!!@#" → `invalid_input`.
- Test descriptivo con abstención: acepta 85.4 %; aceptadas y correctas 43.8 %; accuracy entre aceptadas 0.51 (la abstención apenas filtra los errores de clasificación dentro del dominio).

### Limitaciones (v1)

- Dataset reducido (240 frases, 10 intents; la mitad son variantes sintéticas). Rendimiento modesto: casi la mitad de las instrucciones del dominio se clasifican mal.
- Test pequeño (48 frases, 4–6 por clase) y ya inspeccionado parcialmente en la Fase 2: mucha varianza.
- No extrae parámetros (nombres, rutas, opciones): solo el comando base.
- La probabilidad no garantiza pertenencia al dominio; la cobertura es una heurística y las reglas de negación y multiacción son léxicas.
- Los conjuntos OOD (53 + 30) son pequeños, sintéticos y redactados a mano.

## Comandos (desde la raíz del repo)

```powershell
# Regenerar el dataset crudo (determinista)
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.build_dataset
# Validar, deduplicar, normalizar, dividir y quitar de train los casi-duplicados de la evaluación congelada
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.preprocessing --exclude-eval
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.evaluation_manifest --check
# Entrenar la v2 (192 configuraciones + calibración, ~90 s) -> trained_models/versions/educational/2.0.0/
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.train --version 2.0.0
# Evaluación final (test v2, evaluación independiente, test v1, OOD) -> reports/versions/educational/2.0.0/
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.evaluate --version 2.0.0
# Comparación v1 frente a v2 -> reports/comparisons/educational_v1_vs_v2.{json,md}
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.compare
# Promover (decisión del responsable; ningún script de entrenamiento lo hace)
backend\.venv\Scripts\python.exe -m machine_learning.manage_models promote --engine educational --version 2.0.0
# Tests
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q -k educational
```

## Uso desde Python

```python
from machine_learning.educational_model.inference import EducationalPredictor
predictor = EducationalPredictor.from_files()  # modelo activo; verifica el SHA-256
# versión archivada: EducationalPredictor.from_files(*model_paths("educational", "2.0.0"))  (common.model_versions)
predictor.predict("Quiero crear una carpeta")   # dict del contrato; nunca ejecuta comandos
```
