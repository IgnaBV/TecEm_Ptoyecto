"""Tests de inferencia, catálogo y abstención del motor educativo (Fase 3).

Generan su propio artefacto en ``tmp_path`` con un grid mínimo: no dependen de
que exista el artefacto real en ``trained_models/``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from machine_learning.common.artifacts import ArtifactError, save_artifact
from machine_learning.educational_model import train as train_mod
from machine_learning.educational_model.abstention import (
    REASONS,
    coordinated_actions,
    has_explicit_negation,
    invalid_reason,
)
from machine_learning.educational_model.catalog import CATALOG, check_catalog
from machine_learning.educational_model.inference import EducationalPredictor
from machine_learning.educational_model.preprocessing import INTENT_TO_COMMAND, normalize_text

CONTRACT_KEYS = {
    "text", "accepted", "abstention_reason", "intent", "command", "confidence",
    "explanation", "syntax", "example", "message", "candidates",
}


@pytest.fixture(scope="module")
def trained(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out = tmp_path_factory.mktemp("edu_inference")
    result = train_mod.run_training(
        model_path=out / "educational_pipeline.joblib",
        metadata_path=out / "educational_metadata.json",
        report_base=None,
        vectorizers=["word_1_2"],
        c_values=[10.0],
    )
    result["dir"] = out
    return result


@pytest.fixture(scope="module")
def predictor(trained: dict) -> EducationalPredictor:
    return EducationalPredictor.from_files(trained["dir"] / "educational_pipeline.joblib", trained["dir"] / "educational_metadata.json")


# --------------------------------------------------------------------------- catálogo


def test_catalog_covers_exactly_the_ten_intents() -> None:
    assert set(CATALOG) == set(INTENT_TO_COMMAND)
    assert len(CATALOG) == 10
    check_catalog()
    for intent, entry in CATALOG.items():
        assert entry["command"] == INTENT_TO_COMMAND[intent]
        assert entry["syntax"].startswith(entry["command"])
        assert entry["example"].startswith(entry["command"])


def test_catalog_technical_notes() -> None:
    assert "HOME" in CATALOG["cambiar_directorio"]["explanation"]
    rm = CATALOG["eliminar_archivo"]["explanation"]
    assert "-r" in rm and "papelera" in rm
    assert "sobrescribe" in CATALOG["copiar_archivo"]["explanation"]
    assert "sobrescribe" in CATALOG["mover_archivo"]["explanation"]
    touch = CATALOG["crear_archivo"]["explanation"]
    assert "vacío" in touch and "fecha" in touch
    assert "historial" in CATALOG["limpiar_terminal"]["explanation"]


def test_catalog_matches_model_classes(predictor: EducationalPredictor) -> None:
    assert set(predictor.metadata["classes"]) == set(CATALOG)
    assert list(predictor.pipeline.classes_) == predictor.metadata["classes"]


# --------------------------------------------------------------------------- persistencia


def test_persistence_round_trip(trained: dict, predictor: EducationalPredictor) -> None:
    texts = pd.read_csv(train_mod.TEST_FILE, encoding="utf-8")["text"].tolist() + ["cómo hago una pizza"]
    np.testing.assert_array_equal(trained["pipeline"].predict(texts), predictor.pipeline.predict(texts))
    np.testing.assert_array_equal(trained["pipeline"].predict_proba(texts), predictor.pipeline.predict_proba(texts))
    assert predictor.version == "1.0.0"


def test_hash_mismatch_raises(trained: dict, tmp_path: Path) -> None:
    model = tmp_path / "m.joblib"
    meta = tmp_path / "m.json"
    shutil.copy(trained["dir"] / "educational_pipeline.joblib", model)
    shutil.copy(trained["dir"] / "educational_metadata.json", meta)
    with model.open("ab") as fh:
        fh.write(b"tampered")
    with pytest.raises(ArtifactError, match="model_hash_mismatch"):
        EducationalPredictor.from_files(model, meta)


def test_incompatible_classes_raise(trained: dict, tmp_path: Path) -> None:
    meta = json.loads((trained["dir"] / "educational_metadata.json").read_text(encoding="utf-8"))
    meta["classes"] = meta["classes"][:-1] + ["formatear_disco"]
    meta.pop("artifact")
    model_path, meta_path = tmp_path / "m.joblib", tmp_path / "m.json"
    save_artifact(trained["pipeline"], model_path, meta, meta_path)
    with pytest.raises(ArtifactError, match="model_incompatible"):
        EducationalPredictor.from_files(model_path, meta_path)


def test_missing_files_raise(tmp_path: Path) -> None:
    with pytest.raises(ArtifactError):
        EducationalPredictor.from_files(tmp_path / "nope.joblib", tmp_path / "nope.json")


# --------------------------------------------------------------------------- 10 intents


def test_every_intent_has_a_clear_train_phrase_classified_correctly(predictor: EducationalPredictor) -> None:
    train_df = pd.read_csv(train_mod.TRAIN_FILE, encoding="utf-8")
    manual = train_df[train_df["source"] == "manual"]
    preds = predictor.pipeline.predict(manual["text"].tolist())
    returned = set()
    for intent in INTENT_TO_COMMAND:
        mask = (manual["intent"] == intent).to_numpy()
        assert (preds[mask] == intent).any(), f"Ninguna frase de train de {intent} se clasifica bien"
        returned.add(intent)
        text = manual["text"].to_numpy()[mask][(preds[mask] == intent).argmax()]
        out = predictor.predict(text)
        assert out["candidates"][0]["intent"] == intent
        if out["accepted"]:
            assert out["intent"] == intent and out["command"] == INTENT_TO_COMMAND[intent]
    assert returned == set(INTENT_TO_COMMAND)


# --------------------------------------------------------------------------- contrato y abstención


def test_contract_shape(predictor: EducationalPredictor) -> None:
    for text in ("Quiero crear una carpeta", "", "¿Cómo hago una pizza?", "  Muestra el contenido de notas.txt  "):
        out = predictor.predict(text)
        assert set(out) == CONTRACT_KEYS
        assert out["text"] == text
        assert isinstance(out["accepted"], bool)
        assert out["abstention_reason"] is None or out["abstention_reason"] in REASONS
        probs = [c["probability"] for c in out["candidates"]]
        assert probs == sorted(probs, reverse=True)
        assert len(out["candidates"]) in (0, 3)
        if out["accepted"]:
            assert out["abstention_reason"] is None
            assert out["command"] == CATALOG[out["intent"]]["command"]
            assert out["explanation"] and out["syntax"] and out["example"]
        else:
            for key in ("intent", "command", "explanation", "syntax", "example"):
                assert out[key] is None
            assert out["message"]


def test_empty_input(predictor: EducationalPredictor) -> None:
    for text in ("", "   ", "\n\t"):
        out = predictor.predict(text)
        assert out["abstention_reason"] == "empty_input"
        assert out["accepted"] is False and out["command"] is None and out["confidence"] is None
        assert out["candidates"] == []


@pytest.mark.parametrize("text", ["asdkj!!@#", "????", "12345", "%%%$$$###", "x" * 400])
def test_garbage_is_invalid(predictor: EducationalPredictor, text: str) -> None:
    out = predictor.predict(text)
    assert out["abstention_reason"] == "invalid_input"
    assert out["command"] is None and out["confidence"] is None


def test_pizza_abstains(predictor: EducationalPredictor) -> None:
    out = predictor.predict("¿Cómo hago una pizza?")
    assert out["accepted"] is False and out["command"] is None
    assert out["confidence"] is not None  # probabilidad máxima real


@pytest.mark.parametrize(
    "text", ["No quiero borrar este archivo", "no borres notas.txt", "Nunca elimines el fichero config.yaml"]
)
def test_negation_never_recommends_rm(predictor: EducationalPredictor, text: str) -> None:
    out = predictor.predict(text)
    assert out["command"] != "rm"
    assert out["accepted"] is False
    assert out["abstention_reason"] in ("out_of_scope", "ambiguous")


def test_create_and_delete_abstains(predictor: EducationalPredictor) -> None:
    out = predictor.predict("Quiero crear y eliminar una carpeta")
    assert out["accepted"] is False
    assert out["abstention_reason"] == "ambiguous"
    assert out["command"] is None


def test_rules_unit() -> None:
    assert invalid_reason("") == "empty_input"
    assert invalid_reason("asdkj!!@#") == "invalid_input"
    assert invalid_reason("¿Dónde estoy?") is None
    assert invalid_reason("ls") is None
    assert has_explicit_negation(normalize_text("No quiero borrar este archivo").split())
    assert has_explicit_negation(normalize_text("no lo borres").split())
    # "ya no" no es una negación de la acción (frases de train de eliminar/mover)
    assert not has_explicit_negation(normalize_text("quiero borrar el fichero copia.bak ya no lo necesito").split())
    assert not has_explicit_negation(normalize_text("Necesito eliminar los archivos que ya no uso").split())
    assert set(coordinated_actions(normalize_text("Quiero crear y eliminar una carpeta").split())) == {"crear", "eliminar"}
    assert set(coordinated_actions(normalize_text("copia el archivo y después muévelo").split())) == {"copiar", "mover"}
    # "sin borrar" no coordina dos acciones
    assert coordinated_actions(normalize_text("pasa una copia de datos.csv a ~/compartido sin borrar el original").split()) == ()


def test_inference_does_not_refit(predictor: EducationalPredictor) -> None:
    vocab_before = dict(predictor.pipeline.named_steps["tfidf"].vocabulary_)
    coef_before = predictor.pipeline.named_steps["clf"].coef_.copy()
    for text in ("crea la carpeta palabranuevaxyz", "¿Cómo hago una pizza?"):
        predictor.predict(text)
    assert predictor.pipeline.named_steps["tfidf"].vocabulary_ == vocab_before
    np.testing.assert_array_equal(predictor.pipeline.named_steps["clf"].coef_, coef_before)
