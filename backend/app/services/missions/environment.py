"""Sistema de archivos inicial de un intento de mision (docs/CONTRACT_PHASE6.md §3).

``build_mission_filesystem(spec)`` devuelve un constructor compatible con
``session_service.create_environment`` y ``reset_session``: crea la raiz, ``/home`` y
``/home/estudiante`` y, a continuacion, los nodos de ``spec.initial_fs`` en orden (los
padres antes que los hijos, como exige el catalogo).
"""

from __future__ import annotations

import posixpath

from sqlalchemy.orm import Session

from app.services.lab.limits import LabLimits
from app.services.lab.session_service import EnvironmentBuilder
from app.services.lab.vfs import VirtualFileSystem
from app.services.missions.catalog import HOME, MissionSpec

_BASE_PATHS = frozenset({"/home", HOME})


def build_mission_filesystem(spec: MissionSpec) -> EnvironmentBuilder:
    """Constructor del entorno inicial de ``spec``. Los contenidos son del catalogo (sin limite de tamano)."""

    def builder(db: Session, session_id: str, limits: LabLimits) -> VirtualFileSystem:
        vfs = VirtualFileSystem.create_root(db, session_id, limits)
        home = vfs.create_directory(vfs.root, "home")
        vfs.create_directory(home, "estudiante")
        for entry in spec.initial_fs:
            if entry.path in _BASE_PATHS:
                continue
            parent_path, name = posixpath.split(entry.path)
            parent = vfs.resolve(parent_path, vfs.root)
            if entry.type == "directory":
                vfs.create_directory(parent, name)
            else:
                vfs.create_file(parent, name, entry.content or "", enforce_size=False)
        return vfs

    return builder
