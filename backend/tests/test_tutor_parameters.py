"""Extraccion determinista de operandos del tutor (docs/CONTRACT_PHASE5.md §5). Sin base de datos."""

from __future__ import annotations

import pytest

from app.services.tutor.parameters import build_command, cd_special, extract_operands, quote_arg


def ops(intent: str, text: str, **kwargs: object) -> tuple[str, ...]:
    result = extract_operands(intent, text, **kwargs)  # type: ignore[arg-type]
    assert result.complete, (text, result)
    return result.operands


@pytest.mark.parametrize(
    ("intent", "text", "expected"),
    [
        ("crear_directorio", "Quiero crear una carpeta llamada proyectos", ("proyectos",)),
        ("crear_archivo", "Crea un archivo llamado notas.txt", ("notas.txt",)),
        ("crear_archivo", "Crea un archivo llamado Notas.TXT", ("Notas.TXT",)),
        ("crear_directorio", 'Crea una carpeta llamada "Mis Fotos"', ("Mis Fotos",)),
        ("crear_archivo", "Crea el archivo «mi nota.txt»", ("mi nota.txt",)),
        ("crear_directorio", "Crea una carpeta llamada Mis Fotos", ("Mis Fotos",)),
        ("cambiar_directorio", "Entra a la carpeta documentos", ("documentos",)),
        ("cambiar_directorio", "Entra a la carpeta Documentos", ("Documentos",)),
        ("cambiar_directorio", "Entra en docs/2026", ("docs/2026",)),
        ("leer_archivo", "Lee el archivo readme.txt", ("readme.txt",)),
        ("eliminar_archivo", "Quiero borrar el archivo notas.txt", ("notas.txt",)),
        ("copiar_archivo", "Copia notas.txt como respaldo.txt", ("notas.txt", "respaldo.txt")),
        ("mover_archivo", "Renombra notas.txt a tareas.txt", ("notas.txt", "tareas.txt")),
        ("copiar_archivo", "Copia notas.txt a documentos", ("notas.txt", "documentos")),
    ],
)
def test_names_are_extracted_with_original_case_and_extension(
    intent: str, text: str, expected: tuple[str, ...]
) -> None:
    assert ops(intent, text) == expected


def test_listar_uses_known_names_from_the_current_directory() -> None:
    assert ops("listar_archivos", "Lista los archivos de descargas", known_names=["descargas"]) == ("descargas",)


def test_listar_without_directory_lists_current_directory() -> None:
    assert ops("listar_archivos", "Muestra los archivos que hay") == ()


def test_listar_location_is_kept_to_be_validated_against_the_vfs() -> None:
    # "documento" no existe: se extrae para que la validacion lo diga, no se lista el cwd en silencio.
    assert ops("listar_archivos", "Lista lo que hay en documento") == ("documento",)


def test_ambiguous_multiword_name_without_quotes_is_flagged() -> None:
    result = extract_operands("crear_directorio", "Crea una carpeta llamada Mis Fotos y Videos en la casa de mi amigo")
    assert result.ambiguous_name
    assert not result.complete


def test_missing_operands_are_listed_with_concrete_labels() -> None:
    copy = extract_operands("copiar_archivo", "Quiero copiar un archivo")
    assert copy.missing == ("archivo de origen", "nombre de la copia")
    assert not copy.complete
    partial = extract_operands("copiar_archivo", "Copia notas.txt")
    assert partial.operands == ("notas.txt",)
    assert partial.missing == ("nombre de la copia",)
    move = extract_operands("mover_archivo", "Mueve notas.txt")
    assert move.missing == ("destino",)
    create = extract_operands("crear_directorio", "Quiero crear una carpeta")
    assert create.missing == ("nombre del directorio",)


def test_two_candidates_for_a_single_name_intent_are_multiple() -> None:
    result = extract_operands("leer_archivo", "Lee a.txt y b.txt")
    assert result.multiple == ("a.txt", "b.txt")
    assert not result.complete


def test_location_is_extracted_for_creation() -> None:
    result = extract_operands(
        "crear_directorio", "Quiero crear una carpeta llamada proyectos dentro de documentos",
        known_dirs=["documentos"],
    )
    assert result.operands == ("proyectos",)
    assert result.location == "documentos"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Sube un nivel", ".."),
        ("Vuelve atrás", ".."),
        ("Ve al directorio padre", ".."),
        ("Ve al directorio personal", "~"),
        ("Vuelve a casa", "~"),
        ("Entra a la carpeta documentos", None),
    ],
)
def test_cd_special_words(text: str, expected: str | None) -> None:
    assert cd_special(text) == expected


def test_cd_up_and_home_produce_the_expected_operands() -> None:
    assert ops("cambiar_directorio", "Sube un nivel") == ("..",)
    assert ops("cambiar_directorio", "Ve al directorio personal") == ()


def test_consultar_and_limpiar_take_no_operands() -> None:
    assert ops("consultar_ubicacion", "En qué carpeta estoy") == ()
    assert ops("limpiar_terminal", "Limpia la pantalla") == ()


@pytest.mark.parametrize(
    ("arg", "quoted"),
    [
        ("proyectos", "proyectos"),
        ("Mis Fotos", "'Mis Fotos'"),
        ("a'b", '"a\'b"'),
        ("-p", "'-p'"),
    ],
)
def test_quote_arg(arg: str, quoted: str) -> None:
    assert quote_arg(arg) == quoted


def test_build_command_round_trips_through_the_tokenizer() -> None:
    assert build_command("mkdir", ["proyectos"]) == "mkdir proyectos"
    assert build_command("mkdir", ["Mis Fotos"]) == "mkdir 'Mis Fotos'"
    assert build_command("touch", ['mi "nota".txt']) is not None
    assert build_command("cp", ["a.txt", "b c.txt"]) == "cp a.txt 'b c.txt'"
