"""Argon2id, rehash y reglas de normalizacion de contrasenas (docs/CONTRACT_PHASE5_1.md §4)."""

from __future__ import annotations

import pytest
from argon2 import PasswordHasher

from app.services.auth.normalization import (
    normalize_display_name,
    normalize_email,
    normalize_username,
    validate_password,
)
from app.services.auth.passwords import (
    hash_password,
    needs_rehash,
    verify_against_dummy,
    verify_password,
)

PASSWORD = "frase de paso segura"


def test_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, PASSWORD) is True


def test_wrong_password_and_broken_hash_are_rejected() -> None:
    hashed = hash_password(PASSWORD)
    assert verify_password(hashed, "otra contraseña distinta") is False
    assert verify_password("no-es-un-hash", PASSWORD) is False


def test_hashes_are_salted() -> None:
    assert hash_password(PASSWORD) != hash_password(PASSWORD)


def test_current_parameters_do_not_need_rehash() -> None:
    assert needs_rehash(hash_password(PASSWORD)) is False


def test_weaker_parameters_need_rehash() -> None:
    weak = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(PASSWORD)
    assert needs_rehash(weak) is True
    assert verify_password(weak, PASSWORD) is True


def test_dummy_verification_never_raises() -> None:
    verify_against_dummy("cualquier cosa")
    verify_against_dummy("")


@pytest.mark.parametrize("length", [11, 129])
def test_password_length_outside_range_is_rejected(length: int) -> None:
    with pytest.raises(ValueError, match="entre 12 y 128"):
        validate_password("a" * length, "alumno", "alumno@example.com")


@pytest.mark.parametrize("length", [12, 128])
def test_password_length_limits_are_accepted(length: int) -> None:
    password = "a" * length
    assert validate_password(password, "alumno", "alumno@example.com") == password


def test_password_length_counts_code_points_and_allows_spaces_and_unicode() -> None:
    phrase = "Mi contraseña é 日本語 🔒"  # 20 puntos de codigo
    assert validate_password(phrase, "alumno", "alumno@example.com") == phrase


def test_password_equal_to_username_or_email_is_rejected_case_insensitively() -> None:
    with pytest.raises(ValueError, match="no puede ser igual"):
        validate_password("ALUMNO.de.pruebas", "alumno.de.pruebas", "x@example.com")
    with pytest.raises(ValueError, match="no puede ser igual"):
        validate_password("ALUMNO@EXAMPLE.COM", "alumno", "alumno@example.com")


def test_username_is_normalized_and_validated() -> None:
    assert normalize_username("  Ana.Lopez  ") == "ana.lopez"
    assert normalize_username("abc") == "abc"
    for invalid in ["ab", "a" * 31, ".ana", "ana-", "ana lopez", "ana@x"]:
        with pytest.raises(ValueError):
            normalize_username(invalid)


def test_email_is_normalized_and_validated() -> None:
    assert normalize_email("  Ana@Example.COM ") == "ana@example.com"
    for invalid in ["ana", "ana@example", "ana @example.com", "a" * 250 + "@x.com"]:
        with pytest.raises(ValueError):
            normalize_email(invalid)


def test_display_name_is_trimmed_collapsed_and_limited() -> None:
    assert normalize_display_name("  Ana    María \t López ") == "Ana María López"
    assert normalize_display_name("A" * 60) == "A" * 60
    with pytest.raises(ValueError):
        normalize_display_name("   ")
    with pytest.raises(ValueError):
        normalize_display_name("A" * 61)
    with pytest.raises(ValueError):
        normalize_display_name("Ana\x00Lopez")
