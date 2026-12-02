"""Tests del entrenamiento del motor educativo v2 (Fase 3.1).

Entrenan con una rejilla mínima en ``tmp_path`` (no dependen del artefacto real ni
lo modifican). Comprueban el protocolo, no cifras concretas.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from machine_learning.common.model_versions import model_paths, report_dir
from machine_learning.common.paths import EDUCATIONAL_EVALUATION_DIR, REPORTS_DIR, TRAINED_MODELS_DIR
from machine_learning.educational_model import train as train_mod

MIN_GRID = {
    "vectorizers": ["union_w1_2_c2_5"],
    "c_values": [30.0],
    "normalizers": ["v2_placeholders"],
    "class_weights": [None],
}
SENTINEL_WORD = "zzqcentinelaxq"


def _train(out: Path, test_path: Path | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    return train_mod.run_training(
        test_path=test_path or train_mod.TEST_FILE,
        model_path=out / "educational_pipeline.joblib",
        metadata_path=out / "educational_metadata.json",
        report_base=out / "educational_training_report",
        **MIN_GRID,
    )


@pytest.fixture(scope="module")
def sentinel_run(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Entrena con un test.csv que incluye una frase centinela exclusiva de test.

    Además registra TODAS las rutas que se leen con ``pandas.read_csv`` y
    ``Path.read_text``/``Path.open`` durante el entrenamiento.
    """
    base = tmp_path_factory.mktemp("edu_sentinel")
    test_df = pd.read_csv(train_mod.TEST_FILE, encoding="utf-8")
    sentinel = {c: "" for c in test_df.columns} | {
        "id": "edu_sentinel",
        "text": f"crea la carpeta {SENTINEL_WORD}",
        "text_normalized": f"crea la carpeta {SENTINEL_WORD}",
        "intent": "crear_directorio",
        "command": "mkdir",
        "source": "authored_base",
        "group_id": "sentinel_g01",
    }
    test_path = base / "test.csv"
    pd.concat([test_df, pd.DataFrame([sentinel])], ignore_index=True).to_csv(test_path, index=False, encoding="utf-8")

    read_paths: list[str] = []
    real_read_csv, real_read_text, real_open = pd.read_csv, Path.read_text, Path.open

    def spy_read_csv(path, *a, **k):
        read_paths.append(str(Path(path).resolve()))
        return real_read_csv(path, *a, **k)

    def spy_read_text(self, *a, **k):
        read_paths.append(str(self.resolve()))
        return real_read_text(self, *a, **k)

    def spy_open(self, *a, **k):
        read_paths.append(str(self.resolve()))
        return real_open(self, *a, **k)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(pd, "read_csv", spy_read_csv)
        mp.setattr(Path, "read_text", spy_read_text)
        mp.setattr(Path, "open", spy_open)
        result = _train(base / "out", test_path)
    result["read_paths"] = read_paths
    return result


# --------------------------------------------------------------------------- aislamiento de la evaluación


def test_training_never_reads_independent_evaluation(sentinel_run: dict) -> None:
    eval_dir = str(EDUCATIONAL_EVALUATION_DIR.resolve())
    assert sentinel_run["read_paths"], "el espía no registró lecturas"
    assert not [p for p in sentinel_run["read_paths"] if p.startswith(eval_dir)]
    names = {Path(p).name for p in sentinel_run["read_paths"]}
    assert "train.csv" in names and "ood_calibration_v2.csv" in names


def test_train_source_does_not_reference_evaluation_set() -> None:
    source = inspect.getsource(train_mod)
    for token in ("EDUCATIONAL_EVALUATION_DIR", "independent_eval", "ood_eval.csv", "default_sets", "load_manifest_mapping", "run_evaluation"):
        assert token not in source, token


# --------------------------------------------------------------------------- rutas de salida


def test_default_outputs_are_versioned_and_never_root() -> None:
    mp, md, rb = train_mod._resolve_outputs("2.0.0", None, None, None, True)
    assert (mp, md) == model_paths("educational", "2.0.0")
    assert rb == report_dir("educational", "2.0.0") / "educational_training_report"
    with pytest.raises(ValueError):
        train_mod._resolve_outputs("2.0.0", TRAINED_MODELS_DIR / "educational_pipeline.joblib", None, None, True)
    with pytest.raises(ValueError):
        train_mod._resolve_outputs("2.0.0", None, None, REPORTS_DIR / "educational_training_report", True)


# --------------------------------------------------------------------------- protocolo


def test_training_is_reproducible(tmp_path: Path, sentinel_run: dict) -> None:
    other = _train(tmp_path / "b")
    texts = pd.read_csv(train_mod.TEST_FILE, encoding="utf-8")["text"].tolist()
    np.testing.assert_array_equal(sentinel_run["pipeline"].predict(texts), other["pipeline"].predict(texts))
    np.testing.assert_array_equal(sentinel_run["pipeline"].predict_proba(texts), other["pipeline"].predict_proba(texts))
    a, b = sentinel_run["metadata"]["abstention"], other["metadata"]["abstention"]
    assert a["thresholds"] == b["thresholds"]
    assert a["min_confidence_by_class"] == b["min_confidence_by_class"]


def test_cv_folds_do_not_share_groups(sentinel_run: dict) -> None:
    train_df = pd.read_csv(train_mod.TRAIN_FILE, encoding="utf-8")
    groups = train_df["group_id"].to_numpy()
    folds = sentinel_run["folds"]
    assert len(folds) == 5
    seen_val = set()
    for fit_idx, val_idx in folds:
        assert not set(groups[fit_idx]) & set(groups[val_idx])
        seen_val.update(val_idx.tolist())
    assert seen_val == set(range(len(train_df)))
    assert all(f["shared_groups"] == 0 for f in sentinel_run["report"]["protocol"]["fold_group_check"])


def test_vectorizer_fitted_only_on_train(sentinel_run: dict) -> None:
    train_text = " ".join(pd.read_csv(train_mod.TRAIN_FILE, encoding="utf-8")["text_normalized"])
    assert SENTINEL_WORD not in train_text
    parts = dict(sentinel_run["pipeline"].named_steps["tfidf"].transformer_list)
    assert not any(SENTINEL_WORD in term for term in parts["word"].vocabulary_)
    for gram in ("zzq", "zqc", "xq "):
        assert gram not in parts["char"].vocabulary_


def test_report_has_real_numeric_metrics(sentinel_run: dict) -> None:
    report = sentinel_run["report"]
    s = report["summary"]
    for key in ("cv_f1_macro_mean", "cv_f1_macro_std", "cv_accuracy_mean"):
        assert isinstance(s[key], float) and 0.0 <= s[key] <= 1.0
    n_test = len(pd.read_csv(train_mod.TEST_FILE, encoding="utf-8")) + 1
    assert s["test_metrics"]["n"] == n_test
    for key, value in s["test_metrics"].items():
        if key != "n":
            assert 0.0 <= value <= 1.0, key
    tw = s["test_with_abstention"]
    assert tw["n"] == n_test
    assert np.isclose(tw["acceptance_rate"] + tw["abstention_rate"], 1.0)
    assert 0.0 <= tw["wrong_acceptance_rate"] <= tw["acceptance_rate"]
    assert s["n_configurations"] == 1 and len(report["cv_results"]) == 1
    per_fold = report["best_model_per_fold"]["f1_macro"]
    assert len(per_fold) == 5 and np.isclose(np.mean(per_fold), s["cv_f1_macro_mean"], atol=1e-6)
    # el modelo supera a los Dummy en CV
    assert all(s["cv_f1_macro_mean"] > b["f1_macro_mean"] for b in s["baselines"]["cv"].values())
    cm = np.array(report["test_evaluation"]["classifier"]["confusion_matrix"]["matrix"])
    assert cm.shape == (10, 10) and cm.sum() == n_test
    assert {p["pair"] for p in report["oof_confusion"]["critical_pairs_classifier"]} == {
        f"{a} / {b}" for a, b in train_mod.CRITICAL_PAIRS
    }
    point = s["calibration_operating_point"]
    assert point["in_domain_acceptance"] >= train_mod.MIN_IN_DOMAIN_ACCEPTANCE - 1e-9


def test_report_and_metadata_files(sentinel_run: dict) -> None:
    out = Path(sentinel_run["model_path"]).parent
    data = json.loads((out / "educational_training_report.json").read_text(encoding="utf-8"))
    assert data["summary"]["selected_config"] == "union_w1_2_c2_5__v2_placeholders__C30__cw-none"
    assert "F1 macro en CV" in (out / "educational_training_report.md").read_text(encoding="utf-8")
    meta = json.loads((out / "educational_metadata.json").read_text(encoding="utf-8"))
    for key in (
        "name", "version", "algorithm", "algorithm_id", "hyperparameters", "features", "target", "trained_at",
        "seed", "dependencies", "datasets", "metrics", "data_provenance", "limitations", "artifact",
        "classes", "commands", "abstention",
    ):
        assert key in meta, key
    assert meta["version"] == "2.0.0" and meta["seed"] == 42 and len(meta["classes"]) == 10
    ab = meta["abstention"]
    assert ab["rules_version"] == "v2" and ab["messages_version"] == "v2"
    assert set(ab["thresholds"]) == {"min_coverage", "min_margin", "min_confidence"}
    assert "min_confidence_by_class" in ab
    assert meta["hyperparameters"]["normalizer"] == "v2_placeholders"
    assert "ood_calibration_v2.csv" in meta["abstention_datasets"]
    assert "no son instrucciones de estudiantes reales" in meta["data_provenance"].lower()


def test_threshold_selection_minimises_wrong_acceptance() -> None:
    """select_thresholds solo recibe señales OOF de train y de calibración OOD."""
    n = 10
    ind = pd.DataFrame(
        {"pre": [False] * n, "negation": [False] * n, "multi": [False] * n, "unsupported": [False] * n,
         "coverage": [1.0] * n, "p1": [0.95, 0.9, 0.9, 0.85, 0.8, 0.8, 0.7, 0.3, 0.25, 0.2],
         "margin": [0.9, 0.8, 0.8, 0.7, 0.6, 0.6, 0.5, 0.1, 0.05, 0.02],
         "top": ["a"] * n, "correct": [True] * 7 + [False] * 3}
    )
    ood = pd.DataFrame(
        {"pre": [False, True], "negation": [False, False], "multi": [False, False], "unsupported": [False, False],
         "coverage": [1.0, 0.0], "p1": [0.28, 0.0], "margin": [0.05, 0.0], "top": ["a", None]}
    )
    sel = train_mod.select_thresholds(ind, ood, min_acceptance=0.7)
    best = sel["selected"]
    assert sel["constraint_met"]
    assert best["in_domain_acceptance"] >= 0.7
    assert best["in_domain_wrong_acceptance"] == 0.0
    assert best["ood_acceptance"] == 0.0
