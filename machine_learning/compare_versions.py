"""Comparación v1 vs v2 de ambos motores (Fase 3.1, docs/CONTRACT_PHASE3_1.md §4).

Desde la raíz del repositorio:

    backend\\.venv\\Scripts\\python.exe -m machine_learning.compare_versions [--engine all|educational|adaptive]

Escribe reports/comparisons/<engine>_v1_vs_v2.{json,md}. Es determinista.
"""

from __future__ import annotations

import argparse
import importlib

MODULES = {
    "educational": "machine_learning.educational_model.compare",
    "adaptive": "machine_learning.adaptive_model.compare",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="compare_versions")
    parser.add_argument("--engine", choices=["all", *MODULES], default="all")
    args = parser.parse_args(argv)
    engines = list(MODULES) if args.engine == "all" else [args.engine]
    for engine in engines:
        print(f"==> {engine}")
        importlib.import_module(MODULES[engine]).compare()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
