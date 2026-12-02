"""Tests de inferencia, catálogo y abstención del motor educativo (Fase 3.1).

Usan los artefactos archivados ``trained_models/versions/educational/{1.0.0,2.0.0}``
(se omiten si no existen: están ignorados por Git y se regeneran con ``train``). Las
frases de prueba están inventadas aquí; un test comprueba que no son casi-duplicadas
de los datasets de entrenamiento/test (v1 y v2).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from machine_learning.common.artifacts import ArtifactError, save_artifact, sha256_file
from machine_learning.common.model_versions import model_paths
from machine_learning.common.paths import EDUCATIONAL_PROCESSED_DIR, EDUCATIONAL_V1_DATA_DIR
from machine_learning.educational_model.abstention import (
    MESSAGES,
    REASONS,
    VocabularyView,
    coordinated_actions,
    coordinated_actions_v2,
    has_explicit_negation,
    has_explicit_negation_v2,
    invalid_reason,
    text_signals,
    unsupported_terms_v2,
)
from machine_learning.educational_model.catalog import CATALOG, check_catalog
from machine_learning.educational_model.inference import EducationalPredictor
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    near_duplicate_pairs,
    normalize_text,
    normalize_text_v2,
)

CONTRACT_KEYS = {
    "text", "accepted", "abstention_reason", "intent", "command", "confidence",
    "explanation", "syntax", "example", "message", "candidates",
}
V1_FILES = model_paths("educational", "1.0.0")
V2_FILES = model_paths("educational", "2.0.0")
needs_v1 = pytest.mark.skipif(not V1_FILES[0].is_file(), reason="artefacto v1 no disponible")
needs_v2 = pytest.mark.skipif(not V2_FILES[0].is_file(), reason="artefacto v2 no disponible (ejecuta train --version 2.0.0)")

# Frases claras inventadas para estos tests (una por intent).
CLEAR_PHRASES: dict[str, str] = {
    "crear_directorio": "hazme un directorio nuevo que se llame vacaciones_2027",
    "crear_archivo": "quiero generar un fichero en blanco con nombre tareas_pendientes.txt",
    "listar_archivos": "enséñame la lista de ficheros que contiene esta carpeta",
    "cambiar_directorio": "métete en el directorio recetas_de_cocina",
    "consultar_ubicacion": "dime la ruta de la carpeta en la que me encuentro",
    "eliminar_archivo": "elimina por completo el fichero presupuesto_viejo.ods",
    "copiar_archivo": "haz una copia del fichero horario.pdf en la carpeta escritorio",
    "mover_archivo": "traslada el fichero entrada.jpg a la carpeta galeria",
    "leer_archivo": "enséñame qué pone dentro del fichero leeme_primero.txt",
    "limpiar_terminal": "deja la consola vacía, sin nada escrito",
}
OOD_PHRASES = {
    "pizza": "¿Cómo hago una pizza?",
    "negations": [
        "No quiero borrar este archivo",
        "no hace falta que crees la carpeta",
        "no renombres el fichero",
        "tampoco copies nada",
        "nunca elimines config.yaml",
    ],
    "multi": [
        "Quiero crear y eliminar una carpeta",
        "crea la carpeta tmp y luego bórrala",
        "copia el archivo, después muévelo",
    ],
}


@pytest.fixture(scope="module")
def v2() -> EducationalPredictor:
    if not V2_FILES[0].is_file():
        pytest.skip("artefacto v2 no disponible")
    return EducationalPredictor.from_files(*V2_FILES)


@pytest.fixture(scope="module")
def v1() -> EducationalPredictor:
    if not V1_FILES[0].is_file():
        pytest.skip("artefacto v1 no disponible")
    return EducationalPredictor.from_files(*V1_FILES)


# --------------------------------------------------------------------------- catálogo


def test_catalog_covers_exactly_the_ten_intents() -> None:
    assert set(CATALOG) == set(INTENT_TO_COMMAND) and len(CATALOG) == 10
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


# --------------------------------------------------------------------------- artefacto v2


@needs_v2
def test_v2_artifact_loads_with_hash(v2: EducationalPredictor) -> None:
    meta = json.loads(V2_FILES[1].read_text(encoding="utf-8"))
    assert meta["artifact"]["sha256"] == sha256_file(V2_FILES[0])
    assert v2.version == "2.0.0" and meta["version"] == "2.0.0"
    assert list(v2.pipeline.classes_) == v2.metadata["classes"] and set(v2.classes) == set(CATALOG)
    assert v2.rules_version == "v2" and v2.messages_version == "v2"


@needs_v2
def test_hash_mismatch_raises(tmp_path: Path) -> None:
    model, meta = tmp_path / "m.joblib", tmp_path / "m.json"
    shutil.copy(V2_FILES[0], model)
    shutil.copy(V2_FILES[1], meta)
    with model.open("ab") as fh:
        fh.write(b"tampered")
    with pytest.raises(ArtifactError, match="model_hash_mismatch"):
        EducationalPredictor.from_files(model, meta)


@needs_v2
def test_incompatible_classes_or_rules_raise(v2: EducationalPredictor, tmp_path: Path) -> None:
    for mutate in (
        lambda m: m.__setitem__("classes", m["classes"][:-1] + ["formatear_disco"]),
        lambda m: m["abstention"].__setitem__("rules_version", "v99"),
    ):
        meta = json.loads(V2_FILES[1].read_text(encoding="utf-8"))
        mutate(meta)
        meta.pop("artifact")
        mp, mdp = tmp_path / "m.joblib", tmp_path / "m.json"
        save_artifact(v2.pipeline, mp, meta, mdp)
        with pytest.raises(ArtifactError):
            EducationalPredictor.from_files(mp, mdp)


def test_missing_files_raise(tmp_path: Path) -> None:
    with pytest.raises(ArtifactError):
        EducationalPredictor.from_files(tmp_path / "nope.joblib", tmp_path / "nope.json")


@needs_v2
def test_missing_v2_parameters_fall_back_to_v1_behaviour(v2: EducationalPredictor, tmp_path: Path) -> None:
    """Sin rules_version / messages_version / min_confidence_by_class se usa el comportamiento v1."""
    meta = json.loads(V2_FILES[1].read_text(encoding="utf-8"))
    for key in ("rules_version", "messages_version", "min_confidence_by_class"):
        meta["abstention"].pop(key, None)
    meta.pop("artifact")
    mp, mdp = tmp_path / "m.joblib", tmp_path / "m.json"
    save_artifact(v2.pipeline, mp, meta, mdp)
    legacy = EducationalPredictor.from_files(mp, mdp)
    assert legacy.rules_version == "v1" and legacy.messages_version == "v1" and legacy.min_confidence_by_class is None
    out = legacy.predict("Quiero crear y eliminar una carpeta")
    assert out["message"] == MESSAGES[out["abstention_reason"]]


# --------------------------------------------------------------------------- compatibilidad v1


@needs_v1
def test_v1_artifact_keeps_v1_behaviour(v1: EducationalPredictor) -> None:
    assert v1.version == "1.0.0"
    assert v1.rules_version == "v1" and v1.messages_version == "v1" and v1.min_confidence_by_class is None
    out = v1.predict("No quiero borrar este archivo")
    assert out["abstention_reason"] == "out_of_scope" and out["message"] == MESSAGES["out_of_scope"]


@needs_v1
def test_v1_known_error_is_documented(v1: EducationalPredictor) -> None:
    """Error de la v1 que motivó la v2 (si cambia, el artefacto v1 no es el archivado)."""
    out = v1.predict("borra el archivo notas.txt")
    assert out["accepted"] and out["command"] == "mv"


# --------------------------------------------------------------------------- 10 intents (v2)


def test_clear_phrases_are_not_near_duplicates_of_datasets() -> None:
    texts: list[str] = []
    for path in (
        EDUCATIONAL_PROCESSED_DIR / "train.csv",
        EDUCATIONAL_PROCESSED_DIR / "test.csv",
        EDUCATIONAL_V1_DATA_DIR / "processed" / "train.csv",
        EDUCATIONAL_V1_DATA_DIR / "processed" / "test.csv",
    ):
        if path.is_file():
            texts += pd.read_csv(path, encoding="utf-8")["text"].astype(str).tolist()
    assert texts
    assert near_duplicate_pairs(list(CLEAR_PHRASES.values()), texts) == []


@needs_v2
@pytest.mark.parametrize("intent", sorted(CLEAR_PHRASES))
def test_v2_classifies_each_intent(v2: EducationalPredictor, intent: str) -> None:
    out = v2.predict(CLEAR_PHRASES[intent])
    assert out["candidates"][0]["intent"] == intent
    assert out["accepted"] is True
    assert out["intent"] == intent and out["command"] == INTENT_TO_COMMAND[intent]


# --------------------------------------------------------------------------- regresión de errores v1


@needs_v2
@pytest.mark.parametrize("name", ["notas.txt", "informe_final.docx", "copia_vieja.bak"])
def test_delete_file_is_never_accepted_as_mv(v2: EducationalPredictor, name: str) -> None:
    out = v2.predict(f"borra el archivo {name}")
    assert out["command"] in ("rm", None)
    assert not (out["accepted"] and out["command"] == "mv")


@needs_v2
@pytest.mark.parametrize("folder", ["proyectos", "musica", "apuntes_2026"])
def test_enter_folder_is_not_accepted_as_mkdir(v2: EducationalPredictor, folder: str) -> None:
    out = v2.predict(f"entra en la carpeta {folder}")
    assert not (out["accepted"] and out["command"] == "mkdir")
    assert out["command"] in ("cd", None)


@needs_v2
@pytest.mark.parametrize("name", ["apuntes.txt", "receta.md", "resultados.csv"])
def test_show_file_contents_is_not_accepted_as_ls(v2: EducationalPredictor, name: str) -> None:
    out = v2.predict(f"muestra el contenido de {name}")
    assert not (out["accepted"] and out["command"] == "ls")
    assert out["command"] in ("cat", None)


@needs_v2
@pytest.mark.parametrize("src,dst", [("datos.csv", "respaldo.csv"), ("foto.png", "foto_copia.png"), ("tesis.pdf", "~/backup/")])
def test_copy_is_not_accepted_as_mv(v2: EducationalPredictor, src: str, dst: str) -> None:
    out = v2.predict(f"copia {src} a {dst}")
    assert not (out["accepted"] and out["command"] == "mv")
    assert out["command"] in ("cp", None)


# --------------------------------------------------------------------------- contrato y abstención (v2)


@needs_v2
def test_contract_shape(v2: EducationalPredictor) -> None:
    for text in ("Quiero crear una carpeta", "", "¿Cómo hago una pizza?", "  Muestra el contenido de notas.txt  ",
                 "copia el archivo, después muévelo"):
        out = v2.predict(text)
        assert set(out) == CONTRACT_KEYS
        assert out["text"] == text
        assert isinstance(out["accepted"], bool)
        assert out["abstention_reason"] is None or out["abstention_reason"] in REASONS
        probs = [c["probability"] for c in out["candidates"]]
        assert probs == sorted(probs, reverse=True) and len(out["candidates"]) in (0, 3)
        if out["accepted"]:
            assert out["abstention_reason"] is None
            assert out["command"] == CATALOG[out["intent"]]["command"]
            assert out["explanation"] and out["syntax"] and out["example"]
        else:
            for key in ("intent", "command", "explanation", "syntax", "example"):
                assert out[key] is None
            assert out["message"]


@needs_v2
def test_empty_input(v2: EducationalPredictor) -> None:
    for text in ("", "   ", "\n\t"):
        out = v2.predict(text)
        assert out["abstention_reason"] == "empty_input"
        assert out["accepted"] is False and out["command"] is None and out["confidence"] is None
        assert out["candidates"] == []


@needs_v2
@pytest.mark.parametrize("text", ["asdkj!!@#", "????", "12345", "%%%$$$###", "x" * 400, "qwrtzxcvbnm"])
def test_garbage_is_invalid(v2: EducationalPredictor, text: str) -> None:
    out = v2.predict(text)
    assert out["abstention_reason"] == "invalid_input"
    assert out["command"] is None and out["confidence"] is None


@needs_v2
def test_pizza_abstains(v2: EducationalPredictor) -> None:
    out = v2.predict(OOD_PHRASES["pizza"])
    assert out["accepted"] is False and out["command"] is None
    assert out["confidence"] is not None  # probabilidad máxima real
    assert "No puedo recomendarte" in out["message"]


@needs_v2
@pytest.mark.parametrize("text", OOD_PHRASES["negations"])
def test_negations_abstain_without_command(v2: EducationalPredictor, text: str) -> None:
    out = v2.predict(text)
    assert out["accepted"] is False and out["command"] is None
    assert out["abstention_reason"] == "out_of_scope"
    assert "no quieres" in out["message"].lower()


@needs_v2
@pytest.mark.parametrize("text", OOD_PHRASES["multi"])
def test_multi_action_is_ambiguous_and_asks_for_clarification(v2: EducationalPredictor, text: str) -> None:
    out = v2.predict(text)
    assert out["accepted"] is False and out["abstention_reason"] == "ambiguous"
    assert "?" in out["message"]


@needs_v2
def test_unsupported_terminal_task_abstains(v2: EducationalPredictor) -> None:
    out = v2.predict("instala el paquete htop desde la terminal")
    assert out["accepted"] is False and out["abstention_reason"] == "out_of_scope"


@needs_v2
def test_inference_does_not_refit(v2: EducationalPredictor) -> None:
    clf = v2.pipeline.named_steps["clf"]
    coef_before = clf.coef_.copy()
    parts = dict(v2.pipeline.named_steps["tfidf"].transformer_list)
    vocab_before = {k: dict(p.vocabulary_) for k, p in parts.items()}
    for text in ("crea la carpeta palabranuevaxyz", "¿Cómo hago una pizza?"):
        v2.predict(text)
    assert {k: p.vocabulary_ for k, p in parts.items()} == vocab_before
    np.testing.assert_array_equal(clf.coef_, coef_before)


# --------------------------------------------------------------------------- reglas (unidad)


def test_rules_v1_unchanged() -> None:
    assert invalid_reason("") == "empty_input"
    assert invalid_reason("asdkj!!@#") == "invalid_input"
    assert invalid_reason("¿Dónde estoy?") is None
    assert invalid_reason("ls") is None
    assert has_explicit_negation(normalize_text("No quiero borrar este archivo").split())
    assert has_explicit_negation(normalize_text("no lo borres").split())
    assert not has_explicit_negation(normalize_text("quiero borrar el fichero copia.bak ya no lo necesito").split())
    assert set(coordinated_actions(normalize_text("Quiero crear y eliminar una carpeta").split())) == {"crear", "eliminar"}
    assert coordinated_actions(normalize_text("pasa una copia de datos.csv a ~/compartido sin borrar el original").split()) == ()
    # la v1 no detecta estas formas (por eso la v2 amplía las listas)
    assert not has_explicit_negation(normalize_text("no renombres el fichero").split())


def test_rules_v2() -> None:
    neg = lambda t: has_explicit_negation_v2(normalize_text(t).split())  # noqa: E731
    for text in ("no hace falta que crees el archivo", "no renombres el fichero", "tampoco dupliques la foto",
                 "no es necesario borrar nada", "ni se te ocurra borrar eso", "No quiero borrar este archivo"):
        assert neg(text), text
    for text in ("no sé cómo borrar un archivo", "no sé borrar un archivo", "elimina el archivo que no necesito",
                 "quiero borrar el fichero copia.bak ya no lo necesito", "no puedo entrar en la carpeta fotos"):
        assert not neg(text), text
    multi = lambda t: coordinated_actions_v2(normalize_text(t.replace(",", " y ")).split())  # noqa: E731
    assert set(multi("crea la carpeta, entra en ella")) == {"crear", "navegar"}
    assert set(multi("copia el archivo y luego renómbralo")) == {"copiar", "mover"}
    assert multi("pasa una copia de datos.csv a ~/compartido sin borrar el original") == ()
    assert unsupported_terms_v2(normalize_text("instala el paquete git").split())
    assert not unsupported_terms_v2(normalize_text("vuelve a mi directorio de usuario").split())
    assert not unsupported_terms_v2(normalize_text("mueve el pdf de descargas a documentos").split())
    empty_vocab = VocabularyView(word_vocab=[], char_parts=[])
    assert text_signals("no renombres el fichero", empty_vocab, "v2").negation
    assert not text_signals("no renombres el fichero", empty_vocab, "v1").negation
    with pytest.raises(ValueError):
        text_signals("hola", empty_vocab, "v3")


def test_normalize_text_v2_placeholders() -> None:
    assert normalize_text_v2("Copia notas.txt a ~/docs/backup") == "copia __f__ a __r__"
    assert normalize_text_v2("cd .. y luego ~") == "cd .. y luego ~"
    assert normalize_text_v2("abre .bashrc") == "abre __f__"
    # normalize_text (referenciada por los pickles v1) no cambia
    assert normalize_text("Copia notas.txt a ~/docs/backup.") == "copia notas.txt a ~/docs/backup"
