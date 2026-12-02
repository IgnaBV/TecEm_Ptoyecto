"""CLI de migraciones: ``python -m app.database.migrate {status|upgrade|verify|backup}``."""

from __future__ import annotations

import argparse
import sys

from app.database import migrations
from app.database.session import engine


def _status() -> int:
    state = migrations.detect_state(engine)
    current = migrations.current_revision(engine)
    print(f"Estado de la base: {state}")
    print(f"Revision actual:   {current or '(ninguna)'}")
    print(f"Revision head:     {migrations.head_revision()}")
    return 0


def _upgrade() -> int:
    migrations.ensure_schema(engine)
    print(f"Base en la revision {migrations.current_revision(engine)}")
    return 0


def _verify() -> int:
    state = migrations.detect_state(engine)
    if state == "legacy":
        migrations.verify_baseline(engine)
        print("Verificacion correcta: la estructura coincide con la linea base 0001_baseline")
        return 0
    migrations.assert_at_head(engine)
    print(f"Verificacion correcta: la base esta en head ({migrations.head_revision()})")
    return 0


def _backup() -> int:
    path = migrations.backup_database(engine, "manual")
    if path is None:
        print("La base no es un fichero SQLite; no hay nada que copiar")
        return 1
    print(f"Copia de seguridad: {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.database.migrate")
    parser.add_argument("command", choices=["status", "upgrade", "verify", "backup"])
    args = parser.parse_args(argv)
    handlers = {"status": _status, "upgrade": _upgrade, "verify": _verify, "backup": _backup}
    try:
        return handlers[args.command]()
    except migrations.SchemaMismatchError as error:
        print("ERROR: el esquema no es el esperado:", file=sys.stderr)
        for difference in error.differences:
            print(f"  - {difference}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
