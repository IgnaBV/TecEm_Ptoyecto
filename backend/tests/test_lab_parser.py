"""Analizador de la terminal simulada (contrato §4)."""

from __future__ import annotations

import pytest

from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.parser import SHELL_CONSTRUCT_MESSAGES, parse_command


def parse(raw: str, *, max_length: int = 500, max_args: int = 32):  # type: ignore[no-untyped-def]
    return parse_command(
        raw, known_commands=COMMAND_REGISTRY.keys(), max_length=max_length, max_args=max_args
    )


@pytest.mark.parametrize("raw", ["", "   ", "\t \t"])
def test_empty_input_is_noop(raw: str) -> None:
    assert parse(raw).status == "empty"


def test_trims_and_tokenizes() -> None:
    result = parse("   mkdir  a   b  ")
    assert result.status == "ok"
    assert (result.raw, result.name, result.args, result.operands) == ("mkdir  a   b", "mkdir", ["a", "b"], ["a", "b"])


def test_quoted_names_with_spaces() -> None:
    assert parse('touch "mi archivo.txt"').operands == ["mi archivo.txt"]
    assert parse("touch 'otro archivo.txt' x").operands == ["otro archivo.txt", "x"]
    assert parse(r"touch mi\ nota.txt").operands == ["mi nota.txt"]


def test_quoted_shell_characters_are_literal() -> None:
    result = parse('touch "a|b" \'c;d\' "e*f" "g?h" "$HOME" "x > y" "`z`"')
    assert result.status == "ok"
    assert result.operands == ["a|b", "c;d", "e*f", "g?h", "$HOME", "x > y", "`z`"]


def test_hash_is_not_a_comment() -> None:
    assert parse("touch nota#1 #2").operands == ["nota#1", "#2"]


@pytest.mark.parametrize("raw", ['touch "abc', "touch 'abc", 'cat "a" "b', "touch abc\\"])
def test_unclosed_quotes(raw: str) -> None:
    result = parse(raw)
    assert result.status == "syntax_error"
    assert "comillas sin cerrar" in result.message
    assert result.name is None


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("ls | wc", "|"),
        ("ls || pwd", "||"),
        ("ls > a.txt", ">"),
        ("ls >> a.txt", ">>"),
        ("cat < a.txt", "<"),
        ("ls; pwd", ";"),
        ("mkdir a && cd a", "&&"),
        ("ls &", "&"),
        ("cat $(ls)", "$("),
        ("cat `ls`", "`"),
        ("cd $HOME", "$VAR"),
        ("cd ${HOME}", "$VAR"),
        ("rm *", "*"),
        ("rm *.txt", "*"),
        ("cat nota?.txt", "?"),
        ("rm [ab].txt", "[…]"),
        ("(ls)", "()"),
    ],
)
def test_shell_constructs_rejected_with_educational_message(raw: str, key: str) -> None:
    result = parse(raw)
    assert result.status == "syntax_error"
    assert result.message == SHELL_CONSTRUCT_MESSAGES[key]
    assert "simulador de RootQuest" in result.message
    assert result.name is None


def test_pipe_message_matches_contract() -> None:
    assert parse("ls | wc").message == "Las tuberías (|) todavía no están disponibles en el simulador de RootQuest."


@pytest.mark.parametrize(
    "raw", ["ls\x1b[31m", "ls\x00", "pwd\nls", "ls\r", "ls\x7f", "ls\x85", "ls\x9b"]
)
def test_control_characters_rejected(raw: str) -> None:
    result = parse(raw)
    assert result.status == "syntax_error"
    assert "caracteres de control" in result.message


def test_tab_is_allowed_as_separator() -> None:
    assert parse("mkdir\ta").operands == ["a"]


def test_max_length() -> None:
    assert parse("ls " + "a" * 497).status == "ok"
    result = parse("ls " + "a" * 498)
    assert result.status == "syntax_error"
    assert "500" in result.message


def test_max_args() -> None:
    assert parse("touch " + " ".join(f"a{i}" for i in range(32))).status == "ok"
    result = parse("touch " + " ".join(f"a{i}" for i in range(33)))
    assert result.status == "syntax_error"
    assert result.name == "touch"


def test_unknown_command() -> None:
    result = parse("sudo rm x")
    assert result.status == "unknown_command"
    assert result.message == "sudo: orden no encontrada. Escribe help para ver los comandos disponibles."
    assert result.name is None


def test_commands_are_case_sensitive() -> None:
    assert parse("LS").status == "unknown_command"


@pytest.mark.parametrize(
    ("raw", "option"), [("ls -l", "-l"), ("rm -r a", "-r"), ("mkdir -p a/b", "-p"), ("ls --all", "--all")]
)
def test_options_unsupported(raw: str, option: str) -> None:
    result = parse(raw)
    assert result.status == "unsupported"
    name = raw.split()[0]
    assert result.message == f"{name}: la opción «{option}» todavía no está disponible en el simulador"
    assert result.name == name


def test_double_dash_ends_options_and_single_dash_is_a_name() -> None:
    result = parse("touch -- -l -")
    assert result.status == "ok"
    assert result.args == ["--", "-l", "-"]
    assert result.operands == ["-l", "-"]
    assert parse("touch -").operands == ["-"]


def test_tilde_and_dollar_alone_are_literal() -> None:
    assert parse("cd ~").operands == ["~"]
    assert parse("touch precio$").operands == ["precio$"]
