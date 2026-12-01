# Motor educativo (educational_model)

> **Estado: Fase 3: modelo entrenado, evaluado y servido por `EducationalPredictor`.** Rendimiento **modesto** (F1 macro en CV 0.48 ± 0.05; en test 0.45): ver «Resultados (Fase 3)» y «Limitaciones».

## Propósito

Interpretar instrucciones escritas por el estudiante en lenguaje natural (español) y recomendar el comando Linux adecuado, como base del **tutor IA** del Laboratorio. Ejemplo: *"¿cómo veo qué hay en esta carpeta?"* → `ls`.

## Dataset `data/raw/commands.csv`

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
6. Escribe `data/processed/train.csv` y `test.csv` y los reportes `../reports/educational_dataset_report.{json,md}`.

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

## Fase 3: entrenamiento, abstención e inferencia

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

### Resultados (Fase 3)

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

### Limitaciones

- Dataset reducido (240 frases, 10 intents; la mitad son variantes sintéticas). Rendimiento modesto: casi la mitad de las instrucciones del dominio se clasifican mal.
- Test pequeño (48 frases, 4–6 por clase) y ya inspeccionado parcialmente en la Fase 2: mucha varianza.
- No extrae parámetros (nombres, rutas, opciones): solo el comando base.
- La probabilidad no garantiza pertenencia al dominio; la cobertura es una heurística y las reglas de negación y multiacción son léxicas.
- Los conjuntos OOD (53 + 30) son pequeños, sintéticos y redactados a mano.

## Comandos (desde la raíz del repo)

```powershell
# Regenerar el dataset crudo (determinista)
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.build_dataset
# Validar, deduplicar, normalizar, dividir y generar reportes
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.preprocessing
# Entrenar (CV + refit + umbrales + artefacto + reporte), unos 20 s
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.train
# Evaluar el artefacto guardado (--write-report actualiza el reporte)
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.evaluate
# Tests
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q -k educational
```

## Uso desde Python

```python
from machine_learning.educational_model.inference import EducationalPredictor
predictor = EducationalPredictor.from_files()  # verifica el SHA-256
predictor.predict("Quiero crear una carpeta")   # dict del contrato; nunca ejecuta comandos
```
