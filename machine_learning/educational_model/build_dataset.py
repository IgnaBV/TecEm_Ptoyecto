"""Genera ``data/raw/commands.csv`` (dataset educativo v2, Fase 3.1) de forma determinista.

Procedencia (ver docs/CONTRACT_PHASE3_1.md §2.1)
------------------------------------------------
Todo el dataset está REDACTADO PARA EL PROYECTO por el desarrollador asistido por
IA. **No son instrucciones de estudiantes reales.**

* ``authored_base``: frases base independientes escritas a mano en
  ``data/source/base_phrases_v2.txt`` (una por línea, agrupadas por intent). No
  son producto combinatorio de plantillas.
* ``authored_variant``: como mucho UNA variante por base, derivada de forma
  determinista (semilla 42 + ``base_id``) y que comparte ``group_id`` y
  ``base_id`` con su base. Tipos:
  - ``typo``: sin tildes ni ``¿ ¡``, uno o dos errores ortográficos verosímiles
    de ``TYPO_MAP`` (b/v, ll/y, c/s/z, h omitida, letra omitida, "n" ante p/b...)
    o, si la frase no tiene ninguna palabra del mapa, una letra omitida;
  - ``colloquial``: registro de chat (sin tildes, "q", "pa", "porfa", "oye",
    "plis", "xfa", "profe,"...);
  - ``rename``: otro nombre de archivo de la misma familia de extensión (minoría:
    como mucho ``MAX_RENAME_SHARE`` de las variantes de cada intent).

Filtros (en este orden)
-----------------------
1. Bases duplicadas tras normalizar -> error (se corrige en el archivo fuente).
2. Fugas con la v1: se elimina cualquier fila (base o variante) igual tras
   normalizar o casi-duplicada (coseno TF-IDF de caracteres 3-5 >= 0,90) de
   alguna frase de ``data/v1/processed/test.csv``.
3. Variantes duplicadas o casi-duplicadas de una fila de OTRO grupo -> se
   descartan (protegen el split y los pliegues de CV por ``group_id``).
4. Selección de variantes para dejar cada intent en ``TARGET_ROWS_PER_INTENT``.

Las estadísticas del proceso se guardan en ``data/raw/commands_build_stats.json``
y las recoge el reporte del dataset.

Uso (desde la raíz del repo):
    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.build_dataset
"""

from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path

import numpy as np
import pandas as pd

from machine_learning.common.paths import EDUCATIONAL_DIR, EDUCATIONAL_RAW
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    NEAR_DUPLICATE_THRESHOLD,
    V1_TEST_FILE,
    char_similarity_matrix,
    normalize_text,
    strip_accents,
)

SEED = 42
SOURCE_FILE = EDUCATIONAL_DIR / "data" / "source" / "base_phrases_v2.txt"
BUILD_STATS_FILE = EDUCATIONAL_RAW.with_name("commands_build_stats.json")
COLUMNS = ["id", "text", "intent", "command", "source", "group_id", "base_id"]
TARGET_ROWS_PER_INTENT = 120
MIN_ROWS_PER_INTENT, MAX_ROWS_PER_INTENT = 110, 130
MAX_RENAME_SHARE = 0.2
VARIANT_KIND_WEIGHTS = (("typo", 0.5), ("colloquial", 0.3), ("rename", 0.2))

# ---------------------------------------------------------------------------
# Lectura del archivo fuente
# ---------------------------------------------------------------------------

_SECTION = re.compile(r"^\[(\w+)\]$")


def load_base_phrases(path: Path = SOURCE_FILE) -> dict[str, list[str]]:
    """Lee las frases base por intent. Lanza ``ValueError`` si el formato no es válido."""
    phrases: dict[str, list[str]] = {}
    current: str | None = None
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = _SECTION.match(line)
        if match:
            current = match.group(1)
            if current not in INTENT_TO_COMMAND:
                raise ValueError(f"{path.name}:{n}: intent desconocido {current!r}")
            phrases.setdefault(current, [])
            continue
        if current is None:
            raise ValueError(f"{path.name}:{n}: frase fuera de una sección [intent]")
        phrases[current].append(line)
    missing = set(INTENT_TO_COMMAND) - set(phrases)
    if missing:
        raise ValueError(f"Faltan secciones: {sorted(missing)}")
    return {intent: phrases[intent] for intent in INTENT_TO_COMMAND}


# ---------------------------------------------------------------------------
# Variantes
# ---------------------------------------------------------------------------

# Errores ortográficos verosímiles (clave sin tildes y en minúsculas). Ninguno
# introduce letras dobles nuevas ni se aplica a nombres de archivo o rutas.
TYPO_MAP: dict[str, list[str]] = {
    # letra omitida
    "directorio": ["diretorio", "directoro"],
    "directorios": ["diretorios"],
    "carpeta": ["carpta", "carpet"],
    "carpetas": ["carptas"],
    "fichero": ["fichro", "ficero"],
    "ficheros": ["fichros"],
    "crear": ["crar"],
    "eliminar": ["elimnar"],
    "elimina": ["elimna"],
    "contenido": ["contenio", "conteido"],
    "terminal": ["termnal"],
    "consola": ["consla"],
    "limpia": ["limpa"],
    "limpiar": ["limpar"],
    "actual": ["actul"],
    "comando": ["comado"],
    "muestra": ["muesta"],
    "mostrar": ["mostar"],
    "documento": ["documeto"],
    "documentos": ["docuentos"],
    "estoy": ["estoi"],
    "donde": ["dnd", "dode"],
    "renombra": ["renonbra"],
    "renombrar": ["renombar"],
    "escritorio": ["escritoro"],
    "descargas": ["descrgas"],
    "proyectos": ["proyetos"],
    "copia": ["kopia"],
    "copiar": ["copar"],
    "duplica": ["duplca"],
    "listado": ["listao"],
    "archivos": ["archivs"],
    "dentro": ["dentr"],
    "escrito": ["escrto"],
    # n antes de p/b
    "limpio": ["linpio"],
    "limpie": ["linpie"],
    "nombre": ["nonbre"],
    "cambio": ["canbio"],
    "cambiar": ["canbiar"],
    "cambia": ["canbia"],
    "imprime": ["inprime"],
    "empezar": ["enpezar"],
    "completo": ["conpleto"],
    "completa": ["conpleta"],
    "comprueba": ["conprueba"],
    # b/v
    "archivo": ["archibo", "archvo"],
    "nuevo": ["nuebo"],
    "nueva": ["nueba"],
    "nivel": ["nibel"],
    "navega": ["nabega"],
    "vuelve": ["buelve"],
    "vuelvo": ["buelvo"],
    "volver": ["bolver"],
    "mover": ["mober"],
    "mueve": ["muebe"],
    "muevo": ["muebo"],
    "borrar": ["vorrar", "borar"],
    "borra": ["vorra"],
    "borro": ["boro"],
    "ventana": ["bentana"],
    "basura": ["vasura"],
    "vistazo": ["bistaso"],
    "sirve": ["sirbe"],
    "veo": ["beo"],
    "ver": ["ber"],
    "vacio": ["bacio", "vasio"],
    "vacia": ["basia"],
    "vacios": ["bacios"],
    "trabajar": ["travajar"],
    "trabajo": ["travajo"],
    "trabajando": ["travajando"],
    "absoluta": ["avsoluta"],
    "ve": ["be"],
    "vete": ["bete"],
    "llevame": ["yevame"],
    "lleva": ["yeva"],
    "videos": ["bideos"],
    "favor": ["fabor"],
    # ll/y
    "llamado": ["yamado"],
    "llamada": ["yamada"],
    "llame": ["yame"],
    "llama": ["yama"],
    "llena": ["yena"],
    "lleno": ["yeno"],
    "pantalla": ["pantaya"],
    "allí": ["ayi"],
    # c/s/z
    "necesito": ["nesesito", "nesecito"],
    "ubicacion": ["ubicasion"],
    "hazme": ["hasme"],
    "haz": ["has"],
    "hacer": ["aser", "haser"],
    "dice": ["dise"],
    "dices": ["dises"],
    "texto": ["testo"],
    "imagenes": ["imajenes"],
    "posicion": ["posision"],
    "configuracion": ["configurasion"],
    "practica": ["practika"],
    # h omitida / añadida
    "hay": ["ai"],
    "ahora": ["aora"],
    "ahi": ["ai"],
    "hecho": ["echo"],
    "hace": ["ace"],
    "home": ["ome"],
    # q/k
    "quiero": ["kiero"],
    "quitar": ["kitar"],
    "que": ["ke"],
    "aqui": ["aki"],
    "quita": ["kita"],
}
# Defensivo: descarta entradas cuya sustitución no cambie la palabra.
TYPO_MAP = {k: [v for v in vs if v != k] for k, vs in TYPO_MAP.items()}
TYPO_MAP = {k: vs for k, vs in TYPO_MAP.items() if vs}

# Abreviaturas y muletillas de chat (registro coloquial).
ABBREVIATIONS: dict[str, str] = {"que": "q", "para": "pa", "porque": "xq", "tambien": "tb", "por favor": "porfa"}
COLLOQUIAL_PREFIXES = ["oye ", "a ver, ", "porfa ", "profe, ", "una pregunta, ", "buenas, "]
COLLOQUIAL_SUFFIXES = [" porfa", " plis", " xfa", " gracias", " please"]

# Familias de nombres de archivo para las variantes "rename" (misma extensión).
RENAME_POOL: dict[str, list[str]] = {
    "txt": ["apuntes.txt", "resumen.txt", "tarea.txt", "datos.txt", "lista.txt", "pendientes.txt"],
    "md": ["guia.md", "notas.md", "temario.md", "cambios.md"],
    "pdf": ["temario.pdf", "boletin.pdf", "factura.pdf", "manual.pdf"],
    "csv": ["ventas.csv", "alumnos.csv", "gastos.csv"],
    "py": ["calculadora.py", "juego.py", "utils.py"],
    "log": ["sistema.log", "acceso.log", "debug.log"],
    "jpg": ["playa.jpg", "selfie.jpg", "paisaje.jpg"],
    "png": ["captura.png", "logo.png", "grafica.png"],
    "docx": ["memoria.docx", "trabajo.docx"],
    "sh": ["backup.sh", "arranque.sh"],
    "html": ["contacto.html", "inicio.html"],
    "json": ["datos.json", "ajustes.json"],
}
_FILENAME = re.compile(r"^(.*?)([\w\-]+)\.([a-z0-9]+)([,.:;?!]*)$", re.IGNORECASE)
_WORD = re.compile(r"^([A-Za-zñÑáéíóúÁÉÍÓÚüÜ]+)([^\w]*)$")


def _plain(text: str) -> str:
    return strip_accents(text).replace("¿", "").replace("¡", "")


def _match_case(original: str, replacement: str) -> str:
    return replacement[:1].upper() + replacement[1:] if original[:1].isupper() else replacement


def _split_word(token: str) -> tuple[str, str] | None:
    match = _WORD.match(token)
    return (match.group(1), match.group(2)) if match else None


def _typo_variant(base: str, rng: random.Random) -> str:
    text = _plain(base)
    if rng.random() < 0.5:
        text = text.lower()
    tokens = text.split(" ")
    candidates = [i for i, t in enumerate(tokens) if (sp := _split_word(t)) and sp[0].lower() in TYPO_MAP]
    if candidates:
        k = 2 if len(candidates) > 2 and rng.random() < 0.35 else 1
        for i in sorted(rng.sample(candidates, k=k)):
            word, tail = _split_word(tokens[i])  # type: ignore[misc]
            tokens[i] = _match_case(word, rng.choice(TYPO_MAP[word.lower()])) + tail
    else:
        plain = [i for i, t in enumerate(tokens) if (sp := _split_word(t)) and len(sp[0]) >= 5]
        if plain:
            i = rng.choice(plain)
            word, tail = _split_word(tokens[i])  # type: ignore[misc]
            j = rng.randrange(1, len(word) - 1)
            if word[j - 1].lower() != word[j + 1].lower():  # no crear letras dobles
                word = word[:j] + word[j + 1 :]
            tokens[i] = word + tail
    return " ".join(tokens)


def _colloquial_variant(base: str, rng: random.Random) -> str:
    text = _plain(base).lower()
    text = text.rstrip(".")
    for long, short in ABBREVIATIONS.items():
        if rng.random() < 0.8:
            text = re.sub(rf"\b{long}\b", short, text)
    roll = rng.random()
    has_porfa = "porfa" in text or "plis" in text
    if roll < 0.45 or has_porfa:
        text = rng.choice(COLLOQUIAL_PREFIXES) + text
    else:
        suffix = rng.choice(COLLOQUIAL_SUFFIXES)
        # Conserva la interrogación: "...proyectos plis?" sigue siendo una pregunta.
        text = text[:-1] + suffix + "?" if text.endswith("?") else text + suffix
    return text


def _rename_variant(base: str, rng: random.Random) -> str | None:
    tokens = base.split(" ")
    idx = []
    for i, tok in enumerate(tokens):
        m = _FILENAME.match(tok)
        if m and m.group(3).lower() in RENAME_POOL:
            idx.append(i)
    if not idx:
        return None
    i = rng.choice(idx)
    m = _FILENAME.match(tokens[i])
    prefix, stem, ext, tail = m.groups()  # type: ignore[union-attr]
    options = [f for f in RENAME_POOL[ext.lower()] if f != f"{stem}.{ext}".lower()]
    tokens[i] = prefix + rng.choice(options) + tail
    return " ".join(tokens)


def make_variant(base: str, base_id: str, seed: int = SEED) -> tuple[str, str]:
    """Variante determinista de ``base``: devuelve ``(texto, tipo)``.

    La semilla depende de ``seed`` y de ``base_id``, así que añadir o quitar
    frases no cambia las variantes de las demás.
    """
    rng = random.Random(f"{seed}:{base_id}")
    roll, acc, kind = rng.random(), 0.0, "typo"
    for name, weight in VARIANT_KIND_WEIGHTS:
        acc += weight
        if roll < acc:
            kind = name
            break
    if kind == "rename":
        renamed = _rename_variant(base, rng)
        if renamed is not None:
            # Un cambio de nombre suele ir acompañado de escritura descuidada.
            return (_plain(renamed).lower() if rng.random() < 0.5 else renamed), "rename"
        kind = "typo"
    if kind == "colloquial":
        return _colloquial_variant(base, rng), "colloquial"
    return _typo_variant(base, rng), "typo"


# ---------------------------------------------------------------------------
# Construcción
# ---------------------------------------------------------------------------


def _load_v1_test(path: Path = V1_TEST_FILE) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(f"No existe el test v1 de referencia: {path}")
    return pd.read_csv(path, encoding="utf-8")["text"].astype(str).tolist()


def build_dataset(
    seed: int = SEED,
    source: Path = SOURCE_FILE,
    v1_test_path: Path = V1_TEST_FILE,
    threshold: float = NEAR_DUPLICATE_THRESHOLD,
) -> tuple[list[dict[str, str]], dict]:
    """Construye las filas v2 y devuelve ``(filas, estadísticas)``."""
    phrases = load_base_phrases(source)

    # 1. Bases y una variante candidata por base.
    cands: list[dict[str, str]] = []
    seen_bases: dict[str, str] = {}
    for intent, items in phrases.items():
        for n, base in enumerate(items, start=1):
            norm = normalize_text(base)
            if norm in seen_bases:
                raise ValueError(f"Frase base duplicada tras normalizar: {base!r} ({seen_bases[norm]})")
            base_id = f"{intent}_b{n:03d}"
            seen_bases[norm] = base_id
            group_id = f"{intent}_g{n:03d}"
            common = {"intent": intent, "command": INTENT_TO_COMMAND[intent], "group_id": group_id, "base_id": base_id}
            cands.append({"text": base, "source": "authored_base", "kind": "base", **common})
            text, kind = make_variant(base, base_id, seed)
            cands.append({"text": text, "source": "authored_variant", "kind": kind, **common})

    frame = pd.DataFrame(cands)
    frame["norm"] = frame["text"].map(normalize_text)

    # 2. Fugas con el test v1 (igualdad normalizada o coseno >= umbral).
    v1_texts = _load_v1_test(v1_test_path)
    sim_v1 = char_similarity_matrix(frame["text"].tolist(), v1_texts)
    leak = sim_v1.max(axis=1) >= threshold - 1e-12
    removed_v1 = frame[leak]
    frame = frame[~leak].reset_index(drop=True)
    # Una variante cuya base se eliminó por fuga se elimina también (el grupo desaparece).
    removed_base_ids = set(removed_v1.loc[removed_v1["source"] == "authored_base", "base_id"])
    orphan = frame["base_id"].isin(removed_base_ids)
    frame = frame[~orphan].reset_index(drop=True)

    # 3. Variantes duplicadas o casi-duplicadas de otro grupo.
    is_variant = (frame["source"] == "authored_variant").to_numpy()
    # Duplicado exacto (tras normalizar) de cualquier otra fila, incluida su propia base.
    dup_variant =is_variant & frame["norm"].duplicated(keep="first").to_numpy()
    dup_variant |= is_variant & frame["norm"].isin(frame.loc[~is_variant, "norm"]).to_numpy()
    n_dup = int(dup_variant.sum())
    frame = frame[~dup_variant].reset_index(drop=True)
    sim = char_similarity_matrix(frame["norm"].tolist(), None, normalizer=lambda x: x)
    groups = frame["group_id"].to_numpy()
    other_group = groups[:, None] != groups[None, :]
    cross = ((sim >= threshold - 1e-12) & other_group).any(axis=1)
    cross_variant = cross & (frame["source"] == "authored_variant").to_numpy()
    n_cross = int(cross_variant.sum())
    frame = frame[~cross_variant].reset_index(drop=True)

    # 4. Selección de variantes por intent hasta TARGET_ROWS_PER_INTENT.
    keep_idx: list[int] = []
    for intent in INTENT_TO_COMMAND:
        sub = frame[frame["intent"] == intent]
        bases = sub[sub["source"] == "authored_base"]
        variants = sub[sub["source"] == "authored_variant"]
        need = max(0, min(TARGET_ROWS_PER_INTENT, MAX_ROWS_PER_INTENT) - len(bases))
        rng = random.Random(f"{seed}:select:{intent}")
        order = list(variants.index)
        rng.shuffle(order)
        max_rename = int(MAX_RENAME_SHARE * need)
        chosen, n_rename = [], 0
        for i in order:
            if len(chosen) >= need:
                break
            if frame.at[i, "kind"] == "rename":
                if n_rename >= max_rename:
                    continue
                n_rename += 1
            chosen.append(i)
        keep_idx += list(bases.index) + chosen
    frame = frame.loc[sorted(keep_idx)].reset_index(drop=True)

    rows: list[dict[str, str]] = []
    for k, r in enumerate(frame.itertuples(index=False), start=1):
        rows.append(
            {
                "id": f"edu2_{k:04d}",
                "text": r.text,
                "intent": r.intent,
                "command": r.command,
                "source": r.source,
                "group_id": r.group_id,
                "base_id": r.base_id,
            }
        )

    counts = frame["intent"].value_counts()
    bad = {i: int(counts.get(i, 0)) for i in INTENT_TO_COMMAND if not MIN_ROWS_PER_INTENT <= counts.get(i, 0) <= MAX_ROWS_PER_INTENT}
    if bad:
        raise ValueError(f"Intents fuera de [{MIN_ROWS_PER_INTENT}, {MAX_ROWS_PER_INTENT}] filas: {bad}")

    variants_final = frame[frame["source"] == "authored_variant"]
    stats = {
        "seed": seed,
        "source_file": f"data/source/{source.name}",
        "base_phrases_in_source": int(sum(len(v) for v in phrases.values())),
        "base_phrases_in_source_by_intent": {i: len(v) for i, v in phrases.items()},
        "rows": len(rows),
        "rows_by_source": {k: int(v) for k, v in frame["source"].value_counts().sort_index().items()},
        "variant_kinds": {k: int(v) for k, v in variants_final["kind"].value_counts().sort_index().items()},
        "v1_test_leakage": {
            "reference": "data/v1/processed/test.csv",
            "reference_rows": len(v1_texts),
            "threshold": threshold,
            "criterion": "igualdad tras normalize_text o coseno TF-IDF de caracteres 3-5 >= umbral",
            "removed_total": int(len(removed_v1)),
            "removed_bases": int((removed_v1["source"] == "authored_base").sum()),
            "removed_variants": int((removed_v1["source"] == "authored_variant").sum()),
            "removed_by_intent": {k: int(v) for k, v in removed_v1["intent"].value_counts().sort_index().items()},
            "orphan_variants_removed": int(orphan.sum()),
        },
        "variants_dropped_duplicate": n_dup,
        "variants_dropped_cross_group": n_cross,
        "max_rename_share": MAX_RENAME_SHARE,
        "target_rows_per_intent": TARGET_ROWS_PER_INTENT,
    }
    return rows, stats


def build_rows(seed: int = SEED) -> list[dict[str, str]]:
    """Filas del dataset v2 (sin estadísticas)."""
    return build_dataset(seed)[0]


def write_csv(rows: list[dict[str, str]], path: Path = EDUCATIONAL_RAW) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> None:
    rows, stats = build_dataset()
    path = write_csv(rows)
    BUILD_STATS_FILE.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    leak = stats["v1_test_leakage"]
    print(f"{len(rows)} filas escritas en {path}")
    print(f"  por source: {stats['rows_by_source']}  tipos de variante: {stats['variant_kinds']}")
    print(
        f"  casi-duplicados del test v1 eliminados: {leak['removed_total']} "
        f"(bases {leak['removed_bases']}, variantes {leak['removed_variants']}); "
        f"variantes descartadas: duplicadas {stats['variants_dropped_duplicate']}, "
        f"casi-duplicadas de otro grupo {stats['variants_dropped_cross_group']}"
    )


if __name__ == "__main__":
    main()
