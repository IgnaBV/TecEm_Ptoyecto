"""Analizador de la terminal simulada (docs/CONTRACT_PHASE4.md §4).

Solo tokeniza y valida: no expande variables, comodines ni sustituciones, y
nunca ejecuta nada. Las construcciones de shell fuera de comillas se rechazan
con un mensaje educativo. ``shlex`` se usa unicamente para tokenizar.
"""

from __future__ import annotations

import shlex
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Literal

ParseStatus = Literal["ok", "empty", "syntax_error", "unsupported", "unknown_command"]

_SIMULATOR = "el simulador de RootQuest"

# Mensajes educativos para las construcciones de shell no soportadas.
SHELL_CONSTRUCT_MESSAGES: dict[str, str] = {
    "|": f"Las tuberías (|) todavía no están disponibles en {_SIMULATOR}.",
    "||": f"El operador lógico (||) todavía no está disponible en {_SIMULATOR}.",
    "&&": f"El encadenamiento de comandos (&&) todavía no está disponible en {_SIMULATOR}.",
    "&": f"La ejecución en segundo plano (&) todavía no está disponible en {_SIMULATOR}.",
    ";": f"La separación de comandos con punto y coma (;) todavía no está disponible en {_SIMULATOR}.",
    ">": f"Las redirecciones de salida (>) todavía no están disponibles en {_SIMULATOR}.",
    ">>": f"Las redirecciones de salida (>>) todavía no están disponibles en {_SIMULATOR}.",
    "<": f"Las redirecciones de entrada (<) todavía no están disponibles en {_SIMULATOR}.",
    "$(": f"La sustitución de comandos ($(...)) todavía no está disponible en {_SIMULATOR}.",
    "`": f"La sustitución de comandos con comillas invertidas (`...`) todavía no está disponible en {_SIMULATOR}.",
    "$VAR": f"Las variables de entorno ($VAR, ${{...}}) todavía no están disponibles en {_SIMULATOR}.",
    "*": f"Los comodines (*) todavía no están disponibles en {_SIMULATOR}. Escribe el nombre completo.",
    "?": f"Los comodines (?) todavía no están disponibles en {_SIMULATOR}. Escribe el nombre completo.",
    "[…]": f"Los comodines ([...]) todavía no están disponibles en {_SIMULATOR}. Escribe el nombre completo.",
    "()": f"Los paréntesis ( ) del shell (subshells) todavía no están disponibles en {_SIMULATOR}.",
}



@dataclass(frozen=True)
class ParseResult:
    status: ParseStatus
    raw: str
    name: str | None = None
    args: list[str] = field(default_factory=list)  # tokens tras el comando (incluye "--")
    operands: list[str] = field(default_factory=list)  # args sin "--" (ya sin opciones)
    options: list[str] = field(default_factory=list)
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    @property
    def identified(self) -> bool:
        """El comando esta en el registro (``parsed`` no es null)."""
        return self.name is not None


def is_control_char(char: str) -> bool:
    """C0 (salvo tabulacion), DEL y C1."""
    code = ord(char)
    if char == "\t":
        return False
    return code < 0x20 or code == 0x7F or 0x80 <= code <= 0x9F


def has_control_chars(text: str) -> bool:
    return any(is_control_char(c) for c in text)


def find_shell_construct(text: str) -> tuple[str | None, bool]:
    """Busca construcciones de shell fuera de comillas.

    Devuelve ``(clave, comillas_sin_cerrar)``. La clave es la primera
    construccion encontrada (indice de ``SHELL_CONSTRUCT_MESSAGES``) o None.
    """
    quote: str | None = None
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif quote == '"':
            if c == "\\" and i + 1 < n:
                i += 2
                continue
            if c == '"':
                quote = None
        else:
            nxt = text[i + 1] if i + 1 < n else ""
            if c == "\\":
                i += 2  # el caracter escapado es literal
                continue
            if c in ("'", '"'):
                quote = c
            elif c == "|":
                return ("||" if nxt == "|" else "|"), False
            elif c == "&":
                return ("&&" if nxt == "&" else "&"), False
            elif c == ">":
                return (">>" if nxt == ">" else ">"), False
            elif c == "<":
                return "<", False
            elif c == ";":
                return ";", False
            elif c in "()":
                return "()", False
            elif c == "`":
                return "`", False
            elif c == "$":
                if nxt == "(":
                    return "$(", False
                if nxt and (nxt.isalnum() or nxt in "_{$!@#*?-"):
                    return "$VAR", False
            elif c == "*":
                return "*", False
            elif c == "?":
                return "?", False
            elif c == "[" and "]" in text[i + 1 :]:
                return "[…]", False
        i += 1
    return None, quote is not None


def tokenize(text: str) -> list[str]:
    """Tokeniza con shlex (posix, punctuation_chars, whitespace_split).

    ``#`` se trata como caracter normal (no hay comentarios). Lanza ValueError
    si hay comillas o escapes sin cerrar.
    """
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def parse_command(
    raw: str,
    *,
    known_commands: Collection[str],
    max_length: int,
    max_args: int,
) -> ParseResult:
    text = raw.strip(" \t")  # solo espacios y tabuladores: el resto de controles se rechaza
    if not text:
        return ParseResult(status="empty", raw=text)
    if len(text) > max_length:
        return ParseResult(
            status="syntax_error",
            raw=text,
            message=f"error de sintaxis: la orden supera el máximo de {max_length} caracteres",
        )
    if has_control_chars(text):
        return ParseResult(
            status="syntax_error",
            raw=text,
            message="error de sintaxis: la orden contiene caracteres de control no permitidos",
        )
    construct, unclosed = find_shell_construct(text)
    if construct is not None:
        return ParseResult(
            status="syntax_error", raw=text, message=SHELL_CONSTRUCT_MESSAGES[construct]
        )
    if unclosed:
        return ParseResult(status="syntax_error", raw=text, message="error de sintaxis: comillas sin cerrar")
    try:
        tokens = tokenize(text)
    except ValueError:
        return ParseResult(status="syntax_error", raw=text, message="error de sintaxis: comillas sin cerrar")
    if not tokens:
        return ParseResult(status="empty", raw=text)

    name, args = tokens[0], tokens[1:]
    if name not in known_commands:
        shown = name if name else "''"
        return ParseResult(
            status="unknown_command",
            raw=text,
            message=f"{shown}: orden no encontrada. Escribe help para ver los comandos disponibles.",
        )
    if len(args) > max_args:
        return ParseResult(
            status="syntax_error",
            raw=text,
            name=name,
            args=args,
            message=f"{name}: demasiados argumentos (máximo {max_args})",
        )
    operands: list[str] = []
    options: list[str] = []
    options_ended = False
    for token in args:
        if not options_ended and token == "--":
            options_ended = True
            continue
        if not options_ended and token.startswith("-") and token != "-":
            if name == "rm" and token in ("-r", "-R"):
                options.append(token)
                continue
            return ParseResult(
                status="unsupported",
                raw=text,
                name=name,
                args=args,
                message=f"{name}: la opción «{token}» todavía no está disponible en el simulador",
            )
        operands.append(token)
    return ParseResult(status="ok", raw=text, name=name, args=args, operands=operands, options=options)
