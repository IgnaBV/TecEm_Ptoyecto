"""Catálogo educativo: intent -> comando, explicación, sintaxis y ejemplo (Fase 3).

Cubre exactamente las 10 intenciones del modelo (``preprocessing.INTENT_TO_COMMAND``).
Las explicaciones son breves y están revisadas frente al comportamiento real de
GNU/Linux (coreutils + bash). El servicio NUNCA ejecuta ningún comando: solo lo
recomienda y explica.
"""

from __future__ import annotations

from typing import TypedDict

from machine_learning.educational_model.preprocessing import INTENT_TO_COMMAND


class CatalogEntry(TypedDict):
    command: str
    description: str
    explanation: str
    syntax: str
    example: str


CATALOG: dict[str, CatalogEntry] = {
    "crear_directorio": {
        "command": "mkdir",
        "description": "crear un directorio",
        "explanation": (
            "Crea uno o varios directorios (carpetas) nuevos. Falla si ya existe; con -p no da error "
            "si existe y además crea los directorios intermedios que falten."
        ),
        "syntax": "mkdir [-p] nombre_directorio",
        "example": "mkdir proyectos",
    },
    "crear_archivo": {
        "command": "touch",
        "description": "crear un archivo",
        "explanation": (
            "Si el archivo no existe, crea un archivo vacío; si ya existe, no cambia su contenido y solo "
            "actualiza su fecha de modificación y de acceso."
        ),
        "syntax": "touch nombre_archivo",
        "example": "touch notas.txt",
    },
    "listar_archivos": {
        "command": "ls",
        "description": "listar el contenido de un directorio",
        "explanation": (
            "Lista el contenido de un directorio (el actual si no se indica ninguno). -l muestra detalles "
            "(permisos, propietario, tamaño, fecha) y -a incluye los archivos ocultos, que empiezan por punto."
        ),
        "syntax": "ls [-l] [-a] [directorio]",
        "example": "ls -la",
    },
    "cambiar_directorio": {
        "command": "cd",
        "description": "cambiar de directorio",
        "explanation": (
            "Cambia el directorio de trabajo actual. Sin argumentos vuelve al directorio personal (HOME); "
            "'cd ..' sube un nivel y 'cd -' vuelve al directorio anterior. Es un comando interno del shell."
        ),
        "syntax": "cd [directorio]",
        "example": "cd documentos",
    },
    "consultar_ubicacion": {
        "command": "pwd",
        "description": "saber en qué directorio estás",
        "explanation": "Muestra la ruta absoluta del directorio de trabajo actual.",
        "syntax": "pwd",
        "example": "pwd",
    },
    "eliminar_archivo": {
        "command": "rm",
        "description": "eliminar un archivo",
        "explanation": (
            "Elimina archivos. No hay papelera: lo borrado no se puede recuperar de forma sencilla. "
            "Para borrar un directorio con su contenido hace falta -r (un directorio vacío se borra con "
            "rmdir); -i pide confirmación antes de cada borrado."
        ),
        "syntax": "rm [-i] archivo",
        "example": "rm prueba.py",
    },
    "copiar_archivo": {
        "command": "cp",
        "description": "copiar un archivo",
        "explanation": (
            "Copia un archivo a otro nombre o a otro directorio. Si el destino ya existe, lo sobrescribe sin "
            "avisar (con -i pregunta antes); para copiar directorios hace falta -r."
        ),
        "syntax": "cp origen destino",
        "example": "cp config.yaml config.yaml.bak",
    },
    "mover_archivo": {
        "command": "mv",
        "description": "mover o renombrar un archivo",
        "explanation": (
            "Mueve o renombra archivos y directorios. Si el destino ya existe, lo sobrescribe sin avisar "
            "(con -i pregunta antes)."
        ),
        "syntax": "mv origen destino",
        "example": "mv script.sh ~/bin/",
    },
    "leer_archivo": {
        "command": "cat",
        "description": "ver el contenido de un archivo",
        "explanation": (
            "Muestra en la terminal el contenido de uno o varios archivos (si son varios, los concatena). "
            "Para archivos largos es más cómodo less."
        ),
        "syntax": "cat archivo",
        "example": "cat notas.txt",
    },
    "limpiar_terminal": {
        "command": "clear",
        "description": "limpiar la pantalla de la terminal",
        "explanation": (
            "Limpia la pantalla de la terminal. No borra el historial de comandos ni afecta a ningún archivo "
            "(atajo habitual: Ctrl+L)."
        ),
        "syntax": "clear",
        "example": "clear",
    },
}

CATALOG_INTENTS: frozenset[str] = frozenset(CATALOG)


def check_catalog(classes: list[str] | tuple[str, ...] | None = None) -> None:
    """Lanza ``ValueError`` si el catálogo no cubre exactamente ``classes`` o es incoherente."""
    expected = set(classes) if classes is not None else set(INTENT_TO_COMMAND)
    if set(CATALOG) != expected:
        raise ValueError(f"Catálogo incompatible: {sorted(set(CATALOG) ^ expected)}")
    for intent, entry in CATALOG.items():
        if entry["command"] != INTENT_TO_COMMAND.get(intent):
            raise ValueError(f"Comando incoherente para {intent}")
        for key in ("explanation", "syntax", "example", "description"):
            if not entry[key].strip():
                raise ValueError(f"Campo vacío {key} en {intent}")
