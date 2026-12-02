"""Tests del preprocesamiento NLP del motor educativo."""

from __future__ import annotations

import inspect
from pathlib import Path

import pandas as pd
import pytest
from sklearn.exceptions import NotFittedError
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion
from sklearn.utils.validation import check_is_fitted

from machine_learning.common.paths import EDUCATIONAL_RAW
from machine_learning.common.splitting import shared_groups
from machine_learning.educational_model import preprocessing as prep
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


def _toy_train() -> pd.DataFrame:
    """10 grupos × 2 clases; cada grupo = frase base + variante con errores."""
    pairs = {
        "crear_directorio": [
            ("crea una carpeta fotos", "crea una carpta fotos"),
            ("haz un directorio nuevo", "has un diretorio nuebo"),
            ("quiero una carpeta logs", "kiero una carpeta logs"),
            ("crear directorio tareas", "crar directorio tareas"),
            ("genera una carpeta src", "genera una carpera src"),
        ],
        "consultar_ubicacion": [
            ("donde estoy ahora", "dnd estoy ahora"),
            ("en que carpeta estoy", "en q carpeta estoi"),
            ("dime la ruta actual", "dime la ruta actul"),
            ("muestra mi ubicacion", "muesta mi ubicasion"),
            ("cual es el directorio actual", "cual es el diretorio actual"),
        ],
    }
    rows = []
    for intent, items in pairs.items():
        for g, (a, b) in enumerate(items):
            rows += [{"text": a, "intent": intent, "group_id": f"{intent}_{g}"}, {"text": b, "intent": intent, "group_id": f"{intent}_{g}"}]
    return pd.DataFrame(rows)


def test_evaluate_candidates_reports_stats_only() -> None:
    results = evaluate_vectorizer_candidates(_toy_train())
    assert [r["config"] for r in results] == list(VECTORIZER_CONFIGS)
    for r in results:
        assert r["vocabulary_size"] > 0
        assert 0 <= r["sparsity_pct"] <= 100
        assert 0 <= r["cv_oov_token_pct"] <= 100
        assert r["cv_n_splits"] == 5 and r["cv_docs_total"] == 20
        assert not any("accuracy" in k or "f1" in k or k.startswith("test") for k in r)
    by_name = {r["config"]: r for r in results}
    # Los n-gramas de caracteres reducen el OOV ante errores ortográficos.
    assert by_name["char_wb_2_5"]["cv_oov_token_pct"] < by_name["word_1_2"]["cv_oov_token_pct"]


def test_candidate_comparison_does_not_accept_test() -> None:
    params = inspect.signature(evaluate_vectorizer_candidates).parameters
    assert not any("test" in name for name in params)
    with pytest.raises(TypeError):
        evaluate_vectorizer_candidates(_toy_train(), test_df=_toy_train())  # type: ignore[call-arg]


def test_pipeline_selection_only_sees_train(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """run_pipeline pasa a la comparación de candidatos exactamente las filas de train."""
    seen: list[pd.DataFrame] = []
    original = prep.evaluate_vectorizer_candidates

    def spy(*args: object, **kwargs: object) -> list[dict[str, object]]:
        frames = [a for a in (*args, *kwargs.values()) if isinstance(a, pd.DataFrame)]
        seen.extend(frames)
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(prep, "evaluate_vectorizer_candidates", spy)
    report = prep.run_pipeline(EDUCATIONAL_RAW, tmp_path / "processed", tmp_path / "reports")
    train = pd.read_csv(tmp_path / "processed" / "train.csv", encoding="utf-8")
    test = pd.read_csv(tmp_path / "processed" / "test.csv", encoding="utf-8")
    assert len(seen) == 1
    assert set(seen[0]["id"]) == set(train["id"])
    assert not set(seen[0]["id"]) & set(test["id"])
    assert report["test_oov_descriptive"]["used_for_selection"] is False


def test_group_kfold_on_train_has_all_classes_and_no_shared_groups(raw: pd.DataFrame) -> None:
    train, _ = split_dataset(raw)
    assert (train.groupby("intent")["group_id"].nunique() >= 5).all()
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    folds = list(splitter.split(train, y=train["intent"], groups=train["group_id"]))
    assert len(folds) == 5
    val_seen: list[int] = []
    for fit_idx, val_idx in folds:
        fit, val = train.iloc[fit_idx], train.iloc[val_idx]
        assert set(val["intent"]) == set(INTENT_TO_COMMAND)
        assert not set(fit["group_id"]) & set(val["group_id"])
        val_seen += list(val_idx)
    assert sorted(val_seen) == list(range(len(train)))
    # La función del módulo usa exactamente la misma partición.
    ours = prep.group_kfold_splits(train)
    assert all((a == c).all() and (b == d).all() for (a, b), (c, d) in zip(folds, ours))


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


# --------------------------------------------------------------------------- Fase 3.1: casi-duplicados y v2


def test_near_duplicate_pairs_detects_equal_and_similar() -> None:
    a = ["¿Dónde estoy?", "borra el archivo notas.txt", "limpia la pantalla"]
    b = ["donde estoy", "borra el archivo notas.txt por favor", "crea una carpeta"]
    pairs = prep.near_duplicate_pairs(a, b, threshold=0.9)
    assert (0, 0) in {(i, j) for i, j, _ in pairs}  # igualdad tras normalizar
    assert all(s >= 0.9 for _, _, s in pairs)
    assert not any(i == 2 for i, _, _ in pairs)
    # Sin texts_b compara consigo mismo y solo devuelve i < j.
    self_pairs = prep.near_duplicate_pairs(["lista los archivos", "Lista los archivos.", "ls"])
    assert [(i, j) for i, j, _ in self_pairs] == [(0, 1)]


def test_remove_evaluation_near_duplicates_only_counts(tmp_path: Path) -> None:
    train = pd.DataFrame(
        {
            "text": ["crea la carpeta fotos", "borra notas.txt", "¿dónde estoy?"],
            "intent": ["crear_directorio", "eliminar_archivo", "consultar_ubicacion"],
        }
    )
    # Sin archivos: no hace nada.
    kept, info = prep.remove_evaluation_near_duplicates(train, [tmp_path / "independent_eval.csv"])
    assert not info["applied"] and len(kept) == 3
    # Con archivos (sintéticos, en tmp_path): elimina de train y solo informa conteos.
    pd.DataFrame({"id": ["e1"], "text": ["Crea la carpeta fotos."], "intent": ["crear_directorio"]}).to_csv(
        tmp_path / "independent_eval.csv", index=False
    )
    pd.DataFrame({"id": ["o1"], "text": ["cuéntame un chiste"]}).to_csv(tmp_path / "ood_eval.csv", index=False)
    kept, info = prep.remove_evaluation_near_duplicates(
        train, [tmp_path / "independent_eval.csv", tmp_path / "ood_eval.csv"]
    )
    assert info["applied"] and info["eval_rows"] == 2 and info["removed"] == 1
    assert info["removed_by_intent"] == {"crear_directorio": 1}
    assert kept["text"].tolist() == ["borra notas.txt", "¿dónde estoy?"]
    assert "Crea la carpeta fotos." not in str(info)


def test_pipeline_does_not_read_evaluation_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("run_pipeline no debe leer la evaluación por defecto")

    monkeypatch.setattr(prep, "remove_evaluation_near_duplicates", boom)
    report = prep.run_pipeline(EDUCATIONAL_RAW, tmp_path / "processed", tmp_path / "reports")
    assert report["evaluation_exclusion"]["applied"] is False


def test_default_report_dir_is_versioned() -> None:
    params = inspect.signature(run_pipeline).parameters
    default = params["reports_dir"].default
    assert default.parts[-3:] == ("versions", "educational", "2.0.0")
    assert params["exclude_eval"].default is False


def test_v2_report_sections(tmp_path: Path) -> None:
    report = run_pipeline(EDUCATIONAL_RAW, tmp_path / "processed", tmp_path / "reports")
    assert report["dataset_version"] == "2.0.0"
    assert report["base_phrases"]["total"] >= 600
    assert report["v1_test_near_duplicates_final"] == 0
    assert 0 < report["diversity"]["distinct_bigram_ratio"] <= 1
    assert "No son instrucciones de estudiantes reales".lower() in report["provenance"].lower()
    train = pd.read_csv(tmp_path / "processed" / "train.csv", encoding="utf-8")
    assert "base_id" in train.columns


def test_normalize_text_v1_behaviour_unchanged() -> None:
    """Compatibilidad con los pickles v1 (contrato §1): misma firma y salida."""
    params = list(inspect.signature(normalize_text).parameters)
    assert params == ["text", "fold_accents", "keep_enye"]
    assert normalize_text("¿Dónde está notas.txt?") == "donde esta notas.txt"
