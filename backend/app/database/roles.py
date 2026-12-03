"""CLI de roles: ``python -m app.database.roles <usuario> <STUDENT|TEACHER|ADMIN>``.

Es la unica forma de crear el primer administrador (docs/CONTRACT_PHASE8_X.md §2). Despues,
un administrador aprueba las solicitudes docentes desde la aplicacion. Se ejecuta en el
servidor, con acceso directo a la base: no expone ninguna ruta HTTP.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import func, select

from app.database import migrations
from app.database.session import SessionLocal, engine
from app.models.user import User

ROLES = ("STUDENT", "TEACHER", "ADMIN")


def set_role(username: str, role: str) -> str:
    """Cambia el rol de ``username``; devuelve el rol anterior. Lanza LookupError si no existe."""
    role = role.upper()
    if role not in ROLES:
        raise ValueError(f"Rol no valido: {role}. Usa uno de {', '.join(ROLES)}.")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))
        if user is None:
            raise LookupError(f"No existe el usuario '{username}'.")
        previous = user.role
        user.role = role
        db.commit()
        return previous


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Asigna el rol de un usuario de RootQuest.")
    parser.add_argument("username")
    parser.add_argument("role", choices=[*ROLES, *(r.lower() for r in ROLES)])
    args = parser.parse_args(argv)
    migrations.assert_at_head(engine)
    try:
        previous = set_role(args.username, args.role)
    except (LookupError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"{args.username}: {previous} -> {args.role.upper()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
