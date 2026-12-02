"""Conjunto de evaluación independiente del motor educativo (Fase 3.1, §2.2): integridad y congelación."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

import pytest

from machine_learning.educational_model import evaluation_manifest as em
from machine_learning.educational_model.abstention import REASONS
from machine_learning.educational_model.catalog import CATALOG

IND_PATH = em.EVAL_DIR / em.IN_DOMAIN_FILE
OOD_PATH = em.EVAL_DIR / em.OOD_FILE


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    words = " ".join(text.split())
    # Además se ignoran los signos de puntuación salvo que la frase sea solo símbolos (categoría invalid).
    stripped = " ".join(re.sub(r"[^\w\s./~-]", " ", words).split())
    return stripped or words


@pytest.fixture(scope="module")
def ind() -> tuple[list[str], list[dict[str, str]]]:
    return em.read_rows(IND_PATH)


@pytest.fixture(scope="module")
def ood() -> tuple[list[str], list[dict[str, str]]]:
    return em.read_rows(OOD_PATH)


def test_files_are_utf8_without_bom() -> None:
    for path in (IND_PATH, OOD_PATH, em.EVAL_DIR / em.MANIFEST_FILE):
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), path
        raw.decode("utf-8")


def test_in_domain_schema(ind) -> None:
    columns, rows = ind
    assert columns == em.IN_DOMAIN_COLUMNS
    for r in rows:
        assert all(r[c] is not None and r[c].strip() for c in columns), r
        assert r["source"] == em.SOURCE


def test_thirty_per_intent_and_catalog_consistency(ind) -> None:
    _, rows = ind
    counts = Counter(r["intent"] for r in rows)
    assert set(counts) == set(CATALOG)
    assert all(n == em.PER_INTENT for n in counts.values()), counts
    assert len(rows) == em.PER_INTENT * len(CATALOG)
    for r in rows:
        assert r["command"] == CATALOG[r["intent"]]["command"], r


def test_in_domain_ids_and_groups_unique(ind) -> None:
    _, rows = ind
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({r["group_id"] for r in rows}) == len(rows)


def test_ood_schema_and_reasons(ood) -> None:
    columns, rows = ood
    assert columns == em.OOD_COLUMNS
    assert len(rows) >= em.OOD_MIN_ROWS
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["text"].strip() and r["source"] == em.SOURCE, r
        assert r["category"] in em.OOD_CATEGORY_MINIMUMS, r
        assert r["expected_reason"] in REASONS, r
        assert r["expected_reason"] == em.CATEGORY_REASONS[r["category"]]["expected"], r


def test_ood_category_minimums(ood) -> None:
    _, rows = ood
    counts = Counter(r["category"] for r in rows)
    for cat, minimum in em.OOD_CATEGORY_MINIMUMS.items():
        assert counts[cat] >= minimum, (cat, counts[cat])


def test_mapping_uses_valid_reasons() -> None:
    assert set(em.CATEGORY_REASONS) == set(em.OOD_CATEGORY_MINIMUMS)
    for spec in em.CATEGORY_REASONS.values():
        assert spec["expected"] in spec["accepted"]
        assert set(spec["accepted"]) <= set(REASONS)


def test_no_duplicate_texts_after_normalization(ind, ood) -> None:
    texts = [r["text"] for r in ind[1]] + [r["text"] for r in ood[1]]
    normalized = Counter(_norm(t) for t in texts)
    dups = [t for t, n in normalized.items() if n > 1]
    assert not dups, dups


def test_manifest_matches_files() -> None:
    assert em.check() == []
    manifest = em.load_manifest()
    assert manifest is not None
    assert manifest["real_student_data"] is False
    assert manifest["frozen"] is True
    assert manifest["category_reason_mapping"] == em.CATEGORY_REASONS
    for name in (em.IN_DOMAIN_FILE, em.OOD_FILE):
        assert manifest["files"][name]["sha256"] == em.sha256_file(em.EVAL_DIR / name)
