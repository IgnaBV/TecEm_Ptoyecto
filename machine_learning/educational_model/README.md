# Motor educativo (educational_model)

> **Estado: Fase 2: datos listos; entrenamiento en Fase 3.** Existen el dataset, el preprocesamiento NLP, la división train/test y los reportes de calidad. **Todavía no hay ningún modelo entrenado** ni métricas de clasificación.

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
- `synthetic_variation` (120): una variante por frase base generada de forma determinista (semilla 42): sin tildes ni `¿ ¡`, errores ortográficos moderados ("directoro", "archvo", "carpta", "kiero") o de tecleo, y a veces cambio de registro ("porfa", "oye", "plis"). Nunca se cambia solo el nombre del archivo.

Ambigüedades resueltas a propósito: "ver el contenido **del archivo**" → `leer_archivo` y "ver el contenido **de la carpeta**" → `listar_archivos`; "moverme a la carpeta" → `cambiar_directorio` y "mover el archivo" → `mover_archivo`; "borra la pantalla" → `limpiar_terminal` y "borra el archivo" → `eliminar_archivo`. `eliminar_archivo` solo cubre archivos (no directorios).

## Preprocesamiento (`preprocessing.py`)

1. Carga y **valida** (`validate_dataset`): columnas, textos vacíos, intents válidos, coherencia intent↔command, ids únicos, duplicados exactos y normalizados. Devuelve `ValidationResult` (errores/advertencias); solo lanza excepción con `strict=True`.
2. **Deduplica** tras normalizar (`remove_duplicates`, conserva el primero).
3. Añade `text_normalized` (se conserva `text`).
4. **Divide** ≈80/20 con `common.splitting.stratified_group_split` (por `group_id`, estratificado por `intent`, semilla 42) y verifica 0 grupos compartidos.
5. Escribe `data/processed/train.csv` y `test.csv` y los reportes `../reports/educational_dataset_report.{json,md}`.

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

`evaluate_vectorizer_candidates(train_df, test_df)` solo mide tamaño de vocabulario, sparsity y % de términos de test fuera de vocabulario (OOV). No entrena ningún clasificador ni calcula métricas de clasificación; la elección final se hará en la Fase 3.

## Comandos (desde la raíz del repo)

```powershell
# Regenerar el dataset crudo (determinista)
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.build_dataset
# Validar, deduplicar, normalizar, dividir y generar reportes
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.preprocessing
# Tests
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q -k educational
```

## Próximos pasos (Fase 3)

Elegir el vectorizador, entrenar `LogisticRegression` sobre `train.csv`, evaluar sobre `test.csv` (accuracy, F1 macro, matriz de confusión) y serializar en `../trained_models/` (nombre tentativo `educational_model.joblib`).
