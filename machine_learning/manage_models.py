"""CLI de versiones de modelos (Fase 3.1).

Desde la raíz del repositorio:

    backend\\.venv\\Scripts\\python.exe -m machine_learning.manage_models list
    backend\\.venv\\Scripts\\python.exe -m machine_learning.manage_models promote --engine adaptive --version 1.0.0

Tras promover, reinicia el backend para que cargue la versión activa.
"""

from __future__ import annotations

import argparse
import sys

from machine_learning.common.artifacts import ArtifactError
from machine_learning.common.model_versions import ENGINES, active_version, list_versions, promote


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="manage_models", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="lista versiones archivadas y la activa")
    p = sub.add_parser("promote", help="activa una versión archivada")
    p.add_argument("--engine", required=True, choices=sorted(ENGINES))
    p.add_argument("--version", required=True)
    args = parser.parse_args(argv)

    if args.cmd == "list":
        for engine in sorted(ENGINES):
            active = active_version(engine)
            versions = list_versions(engine)
            marks = [f"{v}{' (activa)' if v == active else ''}" for v in versions]
            print(f"{engine}: {', '.join(marks) or 'sin versiones archivadas'}"
                  f"{'' if active in versions else f' | activa: {active}'}")
        return 0

    try:
        result = promote(args.engine, args.version)
    except (ArtifactError, ValueError) as exc:
        print(f"ERROR: no se pudo activar {args.engine} {args.version}: {exc}", file=sys.stderr)
        return 1
    print(f"Activado {result['engine']} {result['version']}; reportes copiados: {', '.join(result['reports']) or 'ninguno'}")
    print("Reinicia el backend para cargar la versión activa.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
