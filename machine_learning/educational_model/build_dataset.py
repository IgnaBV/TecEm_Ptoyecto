"""Genera ``data/raw/commands.csv`` de forma determinista (semilla 42).

Procedencia honesta:
* ``manual``: frases base redactadas a mano por el equipo (lista ``BASE_PHRASES``).
* ``synthetic_variation``: una variante por frase base, derivada artificialmente:
  se quitan tildes y signos de apertura (¿ ¡), se introducen errores
  ortográficos moderados en palabras clave (``TYPO_MAP``) o, si no hay, un error
  de tecleo (letra omitida, transpuesta o duplicada) en una palabra que no sea
  un nombre de archivo, y a veces se cambia el registro ("porfa", "oye").

Ninguna frase procede de usuarios reales. Cada variante comparte ``group_id``
con su frase base para que el split por grupos no filtre plantillas.

Uso (desde la raíz del repo):
    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.build_dataset
"""

from __future__ import annotations

import csv
import random
import re
from pathlib import Path

from machine_learning.common.paths import EDUCATIONAL_RAW
from machine_learning.educational_model.preprocessing import INTENT_TO_COMMAND, normalize_text, strip_accents

SEED = 42

# 12 frases base por intent -> 12 grupos por intent, 24 filas por intent (base + variante).
BASE_PHRASES: dict[str, list[str]] = {
    "crear_directorio": [
        "Cree un directorio llamado proyectos.",
        "hazme una carpeta pa las fotos del viaje",
        "¿Cómo creo una carpeta nueva?",
        "Quiero crear un directorio que se llame backups",
        "Necesito una carpeta nueva para guardar los apuntes de redes",
        "crear directorio tareas_2024",
        "Genera una nueva carpeta dentro de ~/documentos llamada recibos",
        "¿Qué comando uso para hacer un directorio?",
        "Haz un directorio vacío con el nombre src",
        "Me gustaría tener una carpeta llamada música en mi carpeta personal",
        "Crea las carpetas logs y temp",
        "añade un nuevo directorio llamado config-servidor aquí",
    ],
    "crear_archivo": [
        "Cree un archivo vacío llamado notas.txt",
        "hazme un archivo nuevo que se llame lista.md",
        "¿Cómo creo un fichero sin contenido?",
        "Quiero crear un archivo en blanco llamado index.html",
        "Necesito generar un archivo vacío para mis apuntes",
        "crear archivo README",
        "Genera el fichero config.yaml dentro de ~/proyecto",
        "¿Qué comando sirve para crear un archivo vacío?",
        "Crea un documento de texto nuevo llamado diario.txt",
        "quiero un archivo nuevo, todavía sin nada escrito, llamado borrador.txt",
        "Crea dos archivos: a.txt y b.txt",
        "inicializa un archivo vacío .gitignore en este proyecto",
    ],
    "listar_archivos": [
        "Liste los archivos del directorio actual.",
        "enséñame qué hay en esta carpeta",
        "¿Cómo veo qué hay en esta carpeta?",
        "Quiero ver todos los archivos, incluidos los ocultos",
        "Necesito saber qué ficheros hay en ~/descargas",
        "listar contenido del directorio",
        "Muestra el contenido de la carpeta proyectos",
        "¿Qué archivos tengo aquí?",
        "dime los nombres de los archivos de /etc",
        "Ver el contenido de la carpeta con detalles de permisos y tamaño",
        "¿Qué comando lista los ficheros de un directorio?",
        "mira a ver qué carpetas hay dentro de src",
    ],
    "cambiar_directorio": [
        "Vaya al directorio documentos.",
        "llévame a la carpeta de descargas",
        "¿Cómo entro en una carpeta?",
        "Quiero moverme a la carpeta proyectos",
        "Necesito volver a la carpeta anterior",
        "cambiar de directorio a /var/log",
        "Entra en la carpeta src",
        "¿Cómo regreso a mi carpeta personal?",
        "sube un nivel en el árbol de directorios",
        "abre el directorio ~/apuntes para trabajar ahí",
        "¿Qué comando uso para navegar entre directorios?",
        "situarme dentro de la carpeta fotos",
    ],
    "consultar_ubicacion": [
        "Indique la ruta del directorio actual.",
        "¿Dónde estoy?",
        "¿En qué carpeta me encuentro ahora mismo?",
        "Quiero saber la ruta completa de donde estoy",
        "Necesito ver en qué directorio estoy trabajando",
        "mostrar directorio de trabajo actual",
        "Dime la ubicación actual en la terminal",
        "¿Cuál es mi ruta actual?",
        "imprime la ruta absoluta del directorio en el que estoy",
        "no sé en qué carpeta estoy, ¿cómo lo compruebo?",
        "¿Qué comando muestra la ubicación actual?",
        "me perdí entre tantas carpetas, ¿dónde ando?",
    ],
    "eliminar_archivo": [
        "Elimine el archivo temporal.txt.",
        "bórrame ese archivo viejo.log",
        "¿Cómo borro un archivo?",
        "Quiero quitar el fichero copia.bak de esta carpeta",
        "Necesito eliminar los archivos que ya no uso",
        "borrar archivo datos.csv",
        "Suprime el documento informe_final.pdf",
        "¿Qué comando sirve para eliminar ficheros?",
        "quita de en medio el archivo prueba.py",
        "manda a la basura el fichero ~/descargas/instalador.sh",
        "Elimina todos los archivos .tmp de este directorio",
        "no quiero el archivo notas_viejas.txt, deshazte de él",
    ],
    "copiar_archivo": [
        "Copie el archivo informe.pdf a la carpeta respaldo.",
        "hazme una copia de notas.txt",
        "¿Cómo duplico un archivo?",
        "Quiero copiar foto.jpg al escritorio",
        "Necesito una copia de seguridad de config.yaml",
        "copiar archivo a otro directorio",
        "Duplica el fichero main.py con el nombre main_backup.py",
        "¿Qué comando uso para copiar ficheros?",
        "pasa una copia de datos.csv a ~/compartido sin borrar el original",
        "Copia todo el contenido de la carpeta src a src_old",
        "clona el archivo plantilla.html como contacto.html",
        "quiero tener el mismo archivo en dos sitios",
    ],
    "mover_archivo": [
        "Mueva el archivo informe.pdf a la carpeta documentos.",
        "lleva el archivo foto.png a la carpeta imágenes",
        "¿Cómo cambio el nombre de un archivo?",
        "Quiero renombrar notas.txt a apuntes.txt",
        "Necesito trasladar los logs a otra carpeta",
        "mover archivo a otro directorio",
        "Cambia de sitio el fichero script.sh y ponlo en ~/bin",
        "¿Qué comando sirve para mover ficheros?",
        "renombra el archivo viejo.txt como nuevo.txt",
        "saca el archivo datos.csv de descargas y déjalo en proyectos",
        "mueve todas las fotos .jpg a la carpeta fotos",
        "quiero que el archivo ya no esté aquí sino en /tmp",
    ],
    "leer_archivo": [
        "Muestre el contenido del archivo notas.txt.",
        "enséñame lo que pone en config.yaml",
        "¿Cómo leo un archivo desde la terminal?",
        "Quiero ver el contenido del fichero README.md",
        "Necesito leer el archivo de registro error.log",
        "ver contenido de archivo",
        "Imprime en pantalla el texto de lista.txt",
        "¿Qué comando muestra lo que hay dentro de un archivo?",
        "dime qué hay escrito en ~/apuntes/tema1.txt",
        "abre el archivo hola.py para leerlo",
        "lee el fichero /etc/hostname",
        "quiero echar un vistazo a lo que contiene datos.csv",
    ],
    "limpiar_terminal": [
        "Limpie la pantalla de la terminal.",
        "bórrame todo lo que hay en la consola",
        "¿Cómo limpio la terminal?",
        "Quiero dejar la pantalla en blanco",
        "Necesito quitar todo el texto de la terminal",
        "limpiar consola",
        "Despeja la pantalla, que está llena de texto",
        "¿Qué comando borra la pantalla?",
        "hay demasiadas líneas en la terminal, déjala limpia",
        "deja la consola vacía para empezar de cero",
        "limpia todo lo que se ve en la ventana del terminal",
        "no veo nada con tanto texto, limpia la pantalla porfa",
    ],
}

# Errores ortográficos moderados y realistas (clave sin tildes, en minúsculas).
TYPO_MAP: dict[str, list[str]] = {
    "directorio": ["directoro", "diretorio", "directrio"],
    "directorios": ["directoros", "diretorios"],
    "carpeta": ["carpta", "capeta", "carepta"],
    "carpetas": ["carptas", "capetas"],
    "archivo": ["archvo", "arhivo", "archibo"],
    "archivos": ["archvos", "arhivos"],
    "fichero": ["fichro", "fixero"],
    "ficheros": ["fichros", "fixeros"],
    "crear": ["crar", "craer"],
    "creo": ["kreo"],
    "eliminar": ["elimnar", "eliminra"],
    "elimina": ["elimna"],
    "borrar": ["borar", "vorrar"],
    "borro": ["boro"],
    "borra": ["bora"],
    "copiar": ["copar", "cpiar"],
    "copia": ["copai", "kopia"],
    "mover": ["mvoer", "mober"],
    "mueve": ["muve", "mueb"],
    "renombrar": ["renonbrar", "renombar"],
    "contenido": ["contendio", "contenio"],
    "pantalla": ["pantaya", "pantala"],
    "terminal": ["termnal", "terminla"],
    "consola": ["consla", "cosola"],
    "limpiar": ["limpar", "linpiar"],
    "limpia": ["lipia", "limpa"],
    "limpio": ["limpo"],
    "ubicacion": ["ubicasion", "ubicacon"],
    "estoy": ["etoy", "esoy"],
    "quiero": ["kiero", "qiero"],
    "necesito": ["nesesito", "necesto"],
    "nuevo": ["nuebo"],
    "nueva": ["nueba"],
    "vacio": ["vasio", "bacio"],
    "muestra": ["muesta"],
    "mostrar": ["mostar"],
    "ruta": ["ruat"],
    "actual": ["actaul", "actul"],
    "comando": ["comado", "cmando"],
    "quitar": ["qitar"],
    "quita": ["kita"],
    "listar": ["lsitar"],
    "leer": ["lerr"],
    "hazme": ["hasme"],
    "haz": ["has"],
    "donde": ["dnde"],
}

REGISTER_PREFIXES = ["oye ", "a ver, ", "porfa "]
REGISTER_SUFFIXES = [" porfa", " plis", " xfa"]

# Token = núcleo alfabético + puntuación final opcional ("archivos:", "estoy?").
_TOKEN = re.compile(r"^([A-Za-zñÑ]+)([^\w]*)$")


def _split_token(token: str) -> tuple[str, str] | None:
    """(palabra, puntuación final) si el token es una palabra; None si es nombre/ruta."""
    match = _TOKEN.match(token)
    return (match.group(1), match.group(2)) if match else None


def _char_typo(word: str, rng: random.Random) -> str:
    i = rng.randrange(1, len(word) - 1)
    op = rng.choice(["drop", "swap", "double"])
    if op == "drop":
        return word[:i] + word[i + 1 :]
    if op == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2 :]
    return word[:i] + word[i] + word[i:]


def _typo_on_random_word(tokens: list[str], rng: random.Random) -> bool:
    """Aplica un error de tecleo a una palabra de ≥5 letras (nunca a nombres de archivo)."""
    plain = [i for i, tok in enumerate(tokens) if (sp := _split_token(tok)) and len(sp[0]) >= 5]
    if not plain:
        return False
    i = rng.choice(plain)
    word, tail = _split_token(tokens[i])  # type: ignore[misc]
    tokens[i] = _char_typo(word, rng) + tail
    return True


def make_variant(base: str, rng: random.Random) -> str:
    """Deriva una variante sintética de ``base`` (sin tildes + errores + registro)."""
    text = strip_accents(base).replace("¿", "").replace("¡", "")
    if rng.random() < 0.5:
        text = text.lower()
    tokens = text.split(" ")
    candidates = [i for i, tok in enumerate(tokens) if (sp := _split_token(tok)) and sp[0].lower() in TYPO_MAP]
    if candidates:
        for i in rng.sample(candidates, k=min(len(candidates), rng.choice([1, 2]))):
            word, tail = _split_token(tokens[i])  # type: ignore[misc]
            tokens[i] = rng.choice(TYPO_MAP[word.lower()]) + tail
    else:
        _typo_on_random_word(tokens, rng)
    text = " ".join(tokens)
    roll = rng.random()
    if roll < 0.15:
        text = rng.choice(REGISTER_PREFIXES) + text
    elif roll < 0.3:
        text = text.rstrip(".?!") + rng.choice(REGISTER_SUFFIXES)
    return text


def build_rows(seed: int = SEED) -> list[dict[str, str]]:
    rng = random.Random(seed)
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    counter = 1
    for intent, phrases in BASE_PHRASES.items():
        command = INTENT_TO_COMMAND[intent]
        for g, base in enumerate(phrases, start=1):
            group_id = f"{intent}_g{g:02d}"
            norm_base = normalize_text(base)
            if norm_base in seen:
                raise ValueError(f"Frase base duplicada tras normalizar: {base!r}")
            seen.add(norm_base)
            variant = make_variant(base, rng)
            attempts = 0
            while normalize_text(variant) in seen:
                # Garantiza que la variante no sea un duplicado normalizado.
                tokens = variant.split(" ")
                if attempts > 10 or not _typo_on_random_word(tokens, rng):
                    raise ValueError(f"No se pudo derivar una variante distinta de {base!r}")
                variant = " ".join(tokens)
                attempts += 1
            seen.add(normalize_text(variant))
            for text, source in ((base, "manual"), (variant, "synthetic_variation")):
                rows.append(
                    {
                        "id": f"edu_{counter:04d}",
                        "text": text,
                        "intent": intent,
                        "command": command,
                        "source": source,
                        "group_id": group_id,
                    }
                )
                counter += 1
    return rows


def write_csv(rows: list[dict[str, str]], path: Path = EDUCATIONAL_RAW) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "text", "intent", "command", "source", "group_id"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> None:
    rows = build_rows()
    path = write_csv(rows)
    print(f"{len(rows)} filas escritas en {path}")


if __name__ == "__main__":
    main()
