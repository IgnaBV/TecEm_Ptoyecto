# Reporte del dataset educativo (commands.csv)

> Fase 3.1: dataset v2.0.0 listo; entrenamiento v2 en un trabajo posterior. Variable objetivo: `intent`. Este reporte solo contiene datos medidos sobre el dataset; no hay métricas de modelo.

## Procedencia

Dataset v2 (Fase 3.1). Todas las frases están REDACTADAS PARA EL PROYECTO RootQuest por el desarrollador asistido por IA; NO son instrucciones de estudiantes reales. source='authored_base': frases base independientes escritas a mano en data/source/base_phrases_v2.txt (no son producto combinatorio de plantillas). source='authored_variant': variante derivada de forma determinista (build_dataset.py, semilla 42) de UNA base, con la que comparte group_id y base_id: errores ortográficos verosímiles (sin tildes, b/v, ll/y, c/s/z, h omitida, letra omitida), registro coloquial ("porfa", "q", "pa", "oye") o, en una minoría, otro nombre de archivo. Se excluyeron las frases iguales o casi-duplicadas (coseno TF-IDF de caracteres 3-5 >= 0,90) del test v1.

## Registros

| Raw | Tras deduplicar | Duplicados eliminados | Train | Test | % test |
|---|---|---|---|---|---|
| 1200 | 1200 | 0 | 946 | 240 | 20.0 % |

## Distribución por intent

| Intent | Comando | Total | Train | Test | Grupos (train/test) |
|---|---|---|---|---|---|
| cambiar_directorio | `cd` | 120 | 94 | 24 | 67 (52/14) |
| consultar_ubicacion | `pwd` | 120 | 93 | 24 | 67 (53/13) |
| copiar_archivo | `cp` | 120 | 95 | 24 | 67 (53/13) |
| crear_archivo | `touch` | 120 | 95 | 24 | 66 (53/13) |
| crear_directorio | `mkdir` | 120 | 96 | 24 | 66 (53/13) |
| eliminar_archivo | `rm` | 120 | 94 | 24 | 65 (52/13) |
| leer_archivo | `cat` | 120 | 96 | 24 | 67 (53/14) |
| limpiar_terminal | `clear` | 120 | 94 | 24 | 67 (53/13) |
| listar_archivos | `ls` | 120 | 95 | 24 | 67 (54/13) |
| mover_archivo | `mv` | 120 | 94 | 24 | 67 (53/14) |

## Distribución por source

| Source | Total | Train | Test |
|---|---|---|---|
| authored_base | 666 | 521 | 133 |
| authored_variant | 534 | 425 | 107 |

## Valores ausentes y duplicados (raw)

| Columna | Ausentes |
|---|---|
| id | 0 |
| text | 0 |
| intent | 0 |
| command | 0 |
| source | 0 |
| group_id | 0 |
| base_id | 0 |

- Duplicados exactos de `text`: 0
- Duplicados tras normalizar: 0

## Longitud del texto (tras deduplicar)

| Medida | Media | Mín | Máx |
|---|---|---|---|
| chars | 40.28 | 11 | 73 |
| words | 6.82 | 2 | 14 |

## Grupos y contaminación

- `group_id` distintos: 666 (train 529, test 133)
- Grupos compartidos entre train y test: **0**
- Verificación sin contaminación: OK
- Método: common.splitting.stratified_group_split (StratifiedGroupKFold), test_size=0.2, semilla=42

## Validación

- Válido: sí
- Errores: ninguno
- Advertencias: ninguna

## Normalización

- function: preprocessing.normalize_text
- unicode: NFKC
- lowercase: True
- fold_accents: True
- keep_enye: True
- stopwords_removed: False
- decorative_punctuation_removed: ¿?¡!,;: comillas paréntesis corchetes llaves …
- kept_in_tokens: . / ~ - _

## Candidatos TF-IDF (preparación Fase 3)

Comparación de candidatos calculada SOLO con train: vocabulario y sparsity sobre todo train; OOV por validación cruzada por grupos dentro de train (StratifiedGroupKFold, 5 pliegues, shuffle=True, semilla 42). El vectorizador no se guarda. Sin clasificador ni métricas de clasificación.

| Config | Vocabulario (train) | No-ceros/doc | Sparsity % | OOV CV % (ocurrencias) | OOV CV % (tipos, media) | Docs validación 100 % OOV |
|---|---|---|---|---|---|---|
| word_1_2 | 2931 | 12.48 | 99.5742 | 28.66 | 50.64 | 0/946 |
| char_wb_2_5 | 7433 | 114.03 | 98.466 | 5.63 | 20.53 | 0/946 |
| word_char_union | 10364 | 126.51 | 98.7794 | 7.79 | 26.62 | 0/946 |

### OOV sobre test (solo descriptivo)

DESCRIPTIVO: % de términos de test fuera del vocabulario de un vectorizador ajustado en todo train. No se usa para elegir configuración; test solo se usa en la evaluación final de la Fase 3.

| Config | OOV test % (ocurrencias) | OOV test % (tipos) | Docs test 100 % OOV |
|---|---|---|---|
| word_1_2 | 25.99 | 49.81 | 0 |
| char_wb_2_5 | 4.61 | 19.5 | 0 |
| word_char_union | 6.6 | 25.8 | 0 |

## Frases base y variantes (v2)

- Frases base independientes (`authored_base`): **666**; variantes (`authored_variant`): 534.
- Tipos de variante: {'colloquial': 152, 'rename': 34, 'typo': 348}

| Intent | Bases | Variantes | Filas |
|---|---|---|---|
| cambiar_directorio | 67 | 53 | 120 |
| consultar_ubicacion | 67 | 53 | 120 |
| copiar_archivo | 67 | 53 | 120 |
| crear_archivo | 66 | 54 | 120 |
| crear_directorio | 66 | 54 | 120 |
| eliminar_archivo | 65 | 55 | 120 |
| leer_archivo | 67 | 53 | 120 |
| limpiar_terminal | 67 | 53 | 120 |
| listar_archivos | 67 | 53 | 120 |
| mover_archivo | 67 | 53 | 120 |

## Prevención de fugas con el test v1

- Referencia: `data/v1/processed/test.csv` (48 frases). Criterio: igualdad tras normalizar o coseno TF-IDF de caracteres 3-5 ≥ 0.9.
- Filas candidatas eliminadas por ser casi-duplicadas del test v1: **0** (bases 0, variantes 0).
- Variantes candidatas descartadas por ser casi-duplicadas de otro grupo del mismo dataset: 0; por duplicado normalizado: 1.
- Comprobación final sobre el dataset: 0 casi-duplicados con el test v1.

## Diversidad

Coseno TF-IDF de caracteres 3-5 sobre el texto normalizado. Menor similitud media intra-intent = más diversidad.

- Proporción de unigramas distintos: 0.1105; de bigramas distintos: 0.3677; vocabulario (palabras): 904.
- Similitud media intra-intent (todas las filas): 0.0768; inter-intent: 0.0272.
- Solo bases: unigramas distintos 0.1781, bigramas distintos 0.5035, similitud media intra-intent 0.0816.

| Intent | Coseno medio intra-intent | Máx. coseno entre grupos distintos |
|---|---|---|
| cambiar_directorio | 0.0649 | 0.5438 |
| consultar_ubicacion | 0.0881 | 0.7616 |
| copiar_archivo | 0.0688 | 0.6028 |
| crear_archivo | 0.0782 | 0.5545 |
| crear_directorio | 0.077 | 0.5504 |
| eliminar_archivo | 0.0574 | 0.4163 |
| leer_archivo | 0.0644 | 0.5667 |
| limpiar_terminal | 0.1247 | 0.7321 |
| listar_archivos | 0.0855 | 0.6443 |
| mover_archivo | 0.0587 | 0.6049 |

## Exclusión de casi-duplicados de la evaluación independiente

- Aplicada: sí (paso reservado: `--exclude-eval`; solo conteos, nunca textos).
- Archivos: ['independent_eval.csv', 'ood_eval.csv']; filas de evaluación: 434; filas de train eliminadas: 14 {'cambiar_directorio': 2, 'consultar_ubicacion': 3, 'copiar_archivo': 1, 'crear_archivo': 1, 'eliminar_archivo': 2, 'limpiar_terminal': 2, 'listar_archivos': 1, 'mover_archivo': 2}
