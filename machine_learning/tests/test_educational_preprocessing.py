"""Tests del preprocesamiento NLP del motor educativo."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from sklearn.exceptions import NotFittedError
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.utils.validation import check_is_fitted

from machine_learning.common.paths import EDUCATIONAL_RAW
from machine_learning.common.splitting import shared_groups
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    VECTORIZER_CONFIGS,
    build_vectorizer,
    evaluate_vectorizer_candidates,
    normalize_text,
    remove_duplicates,
    run_pipeline,
    split_dataset,
    validate_dataset,
)

# --------------------------------------------------------------------------- normalize_text


def test_normalize_lowercase_and_spaces() -> None:
    assert normalize_text("  Crea   UN\tDirectorio \n") == "crea un directorio"


def test_normalize_folds_accents_but_keeps_enye() -> None:
    assert normalize_text("¿Dónde está la ubicación?") == "donde esta la ubicacion"
    assert normalize_text("añade") == "añade"
    assert normalize_text("ubicación", fold_accents=False) == "ubicación"


def test_normalize_removes_decorative_punctuation() -> None:
    assert normalize_text("¡Hola! ¿qué hay, aquí; ahora?") == "hola que hay aqui ahora"


def test_normalize_keeps_filenames_and_paths() -> None:
    assert normalize_text("Lee notas.txt.") == "lee notas.txt"
    assert normalize_text("ve a ~/docs") == "ve a ~/docs"
    assert normalize_text("crea config-servidor y tareas_2024") == "crea config-servidor y tareas_2024"
    assert normalize_text("sube a .. por favor") == "sube a .. por favor"
    assert normalize_text("abre /etc/hostname, porfa") == "abre /etc/hostname porfa"


def test_normalize_keeps_negations_and_function_words() -> None:
    out = normalize_text("No sé en qué carpeta estoy")
    assert out.split() == ["no", "se", "en", "que", "carpeta", "estoy"]


def test_normalize_handles_none_and_nfkc() -> None:
    assert normalize_text(None) == ""
    assert normalize_text("ｃａｒｐｅｔａ") == "carpeta"  # ancho completo -> NFKC


# --------------------------------------------------------------------------- validate_dataset


def _df(rows: list[tuple[str, str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"id": i, "text": t, "intent": it, "command": c, "source": "manual", "group_id": g}
            for i, (t, it, c, g) in enumerate(rows)
        ]
    )


def test_validate_ok() -> None:
    df = _df([("crea una carpeta", "crear_directorio", "mkdir", "g1"), ("donde estoy", "consultar_ubicacion", "pwd", "g2")])
    result = validate_dataset(df)
    assert result.is_valid and not result.warnings


def test_validate_detects_exact_and_normalized_duplicates() -> None:
    df = _df(
        [
            ("¿Dónde estoy?", "consultar_ubicacion", "pwd", "g1"),
            ("¿Dónde estoy?", "consultar_ubicacion", "pwd", "g1"),
            ("donde estoy", "consultar_ubicacion", "pwd", "g2"),
        ]
    )
    result = validate_dataset(df)
    assert result.stats["exact_duplicates"] == 1
    assert result.stats["normalized_duplicates"] == 2
    assert any("duplicados" in w for w in result.warnings)


def test_validate_detects_invalid_intent_and_command_mismatch() -> None:
    df = _df([("borra todo", "formatear_disco", "mkfs", "g1"), ("crea carpeta", "crear_directorio", "touch", "g2")])
    result = validate_dataset(df)
    assert not result.is_valid
    assert result.stats["invalid_intents"] == ["formatear_disco"]
    assert result.stats["intent_command_mismatches"] == 1


def test_validate_detects_empty_text_missing_columns_and_dup_ids() -> None:
    df = _df([("   ", "crear_directorio", "mkdir", "g1"), ("ls", "listar_archivos", "ls", "g2")])
    df.loc[1, "id"] = 0
    result = validate_dataset(df)
    assert result.stats["empty_texts"] == 1
    assert result.stats["duplicate_ids"] == 1
    missing = validate_dataset(df.drop(columns=["group_id"]))
    assert any("group_id" in e for e in missing.errors)


def test_validate_strict_raises() -> None:
    df = _df([("x", "inventado", "x", "g1")])
    with pytest.raises(ValueError):
        validate_dataset(df, strict=True)


def test_remove_duplicates_keeps_first() -> None:
    df = _df(
        [
            ("¿Dónde estoy?", "consultar_ubicacion", "pwd", "g1"),
            ("donde  estoy", "consultar_ubicacion", "pwd", "g2"),
            ("limpia la pantalla", "limpiar_terminal", "clear", "g3"),
        ]
    )
    out, removed = remove_duplicates(df)
    assert removed == 1
    assert out["text"].tolist() == ["¿Dónde estoy?", "limpia la pantalla"]


# --------------------------------------------------------------------------- vectorizadores


@pytest.mark.parametrize("name", list(VECTORIZER_CONFIGS))
def test_build_vectorizer_returns_unfitted(name: str) -> None:
    vec = build_vectorizer(name)
    assert isinstance(vec, (TfidfVectorizer, FeatureUnion))
    parts = [t for _, t in vec.transformer_list] if isinstance(vec, FeatureUnion) else [vec]
    for part in parts:
        assert part.preprocessor is normalize_text
        assert part.stop_words is None
        with pytest.raises(NotFittedError):
            check_is_fitted(part)


def test_word_vectorizer_keeps_short_words_and_filenames() -> None:
    analyzer = build_vectorizer("word_1_2").build_analyzer()
    terms = analyzer("No borres notas.txt en ~/docs")
    assert {"no", "en", "notas.txt", "~/docs", "no borres"} <= set(terms)


def test_evaluate_candidates_reports_stats_only() -> None:
    train = pd.DataFrame({"text": ["crea una carpeta", "donde estoy", "lista los archivos"]})
    test = pd.DataFrame({"text": ["crea un directoro"]})
    results = evaluate_vectorizer_candidates(train, test)
    assert [r["config"] for r in results] == list(VECTORIZER_CONFIGS)
    for r in results:
        assert r["vocabulary_size"] > 0
        assert 0 <= r["sparsity_pct"] <= 100
        assert 0 <= r["oov_token_pct"] <= 100
        assert not any("accuracy" in k or "f1" in k for k in r)
    by_name = {r["config"]: r for r in results}
    # Los n-gramas de caracteres reducen el OOV ante errores ortográficos.
    assert by_name["char_wb_2_5"]["oov_token_pct"] < by_name["word_1_2"]["oov_token_pct"]


# --------------------------------------------------------------------------- split y pipeline


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    return pd.read_csv(EDUCATIONAL_RAW, encoding="utf-8")


def test_split_proportion_classes_and_no_leakage(raw: pd.DataFrame) -> None:
    train, test = split_dataset(raw)
    assert len(train) + len(test) == len(raw)
    assert abs(len(test) / len(raw) - 0.20) <= 0.05
    assert set(test["intent"]) == set(INTENT_TO_COMMAND)
    assert set(train["intent"]) == set(INTENT_TO_COMMAND)
    assert shared_groups(train, test, "group_id") == set()


def test_split_is_deterministic(raw: pd.DataFrame) -> None:
    a, _ = split_dataset(raw)
    b, _ = split_dataset(raw)
    assert a["id"].tolist() == b["id"].tolist()


def test_pipeline_writes_train_test_without_overlap(tmp_path: Path) -> None:
    processed, reports = tmp_path / "processed", tmp_path / "reports"
    report = run_pipeline(EDUCATIONAL_RAW, processed, reports)
    train = pd.read_csv(processed / "train.csv", encoding="utf-8")
    test = pd.read_csv(processed / "test.csv", encoding="utf-8")
    assert not set(train["id"]) & set(test["id"])
    assert not set(train["group_id"]) & set(test["group_id"])
    assert {"text", "text_normalized", "intent"} <= set(train.columns)
    assert (train["text_normalized"] == train["text"].map(normalize_text)).all()
    assert len(train) == report["records"]["train"] and len(test) == report["records"]["test"]
    assert report["groups"]["shared_train_test"] == 0
    assert (reports / "educational_dataset_report.json").exists()
    assert (reports / "educational_dataset_report.md").exists()
