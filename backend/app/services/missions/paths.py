"""Resolucion pura de rutas para evaluar objetivos (docs/CONTRACT_PHASE6.md §3.1).

Solo trabaja con cadenas y ``posixpath``: nunca toca el sistema de archivos del anfitrion
ni el VFS. Una ruta resuelta es siempre absoluta y normalizada; no puede subir por encima
de ``/``.
"""

from __future__ import annotations

import posixpath

HOME_DEFAULT = "/home/estudiante"


def _normalize(path: str) -> str:
    """Normaliza una ruta absoluta. ``posixpath`` conserva '//' inicial; aqui se quita."""
    normalized = posixpath.normpath(path)
    if normalized.startswith("//"):
        normalized = "/" + normalized.lstrip("/")
    return normalized


def resolve(cwd: str, operand: str, home: str = HOME_DEFAULT) -> str:
    """Ruta absoluta de ``operand`` tomando ``cwd`` como directorio de partida.

    - ``/x``: absoluta.
    - ``x``, ``./x``, ``../x``, ``.``, ``..``: relativas a ``cwd``.
    - ``~`` y ``~/x``: relativas al directorio personal ``home``.
    - Los ``..`` en ``/`` se quedan en ``/``.
    """
    if operand == "~" or operand.startswith("~/"):
        return _normalize(home + operand[1:])
    if operand.startswith("/"):
        return _normalize(operand)
    return _normalize(posixpath.join(cwd, operand))
