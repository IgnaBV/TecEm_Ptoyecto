"""Tests del entrenamiento del motor educativo (Fase 3).

Entrenan con un grid mínimo en ``tmp_path``: no dependen del artefacto real.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from machine_learning.common.paths import EDUCATIONAL_PROCESSED_DIR
from machine_learning.educational_model import train as train_mod

MIN_GRID = {"vectorizers": ["union_w1_2_c2_5"], "c_values": [10.0]}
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
    """Entrena con un test.csv que incluye una frase centinela exclusiva de test."""
    base = tmp_path_factory.mktemp("edu_sentinel")
    test_df = pd.read_csv(EDUCATIONAL_PROCESSED_DIR / "test.csv", encoding="utf-8")
    sentinel = {
        "id": "edu_sentinel",
        "text": f"crea la carpeta {SENTINEL_WORD}",
        "text_normalized": f"crea la carpeta {SENTINEL_WORD}",
        "intent": "crear_directorio",
        "command": "mkdir",
        "source": "manual",
        "group_id": "sentinel_g01",
    }
    test_path = base / "test.csv"
    pd.concat([test_df, pd.DataFrame([sentinel])], ignore_index=True).to_csv(test_path, index=False, encoding="utf-8")
    return _train(base / "out", test_path)


def test_training_is_reproducible(tmp_path: Path, sentinel_run: dict) -> None:
    first = _train(tmp_path / "a")
    second = _train(tmp_path / "b")
    texts = pd.read_csv(EDUCATIONAL_PROCESSED_DIR / "test.csv", encoding="utf-8")["text"].tolist()
    np.testing.assert_array_equal(first["pipeline"].predict(texts), second["pipeline"].predict(texts))
    np.testing.assert_array_equal(first["pipeline"].predict_proba(texts), second["pipeline"].predict_proba(texts))
    assert first["metadata"]["abstention"]["thresholds"] == second["metadata"]["abstention"]["thresholds"]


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
    union = sentinel_run["pipeline"].named_steps["tfidf"]
    parts = dict(union.transformer_list)
    assert SENTINEL_WORD not in parts["word"].vocabulary_
    assert not any(SENTINEL_WORD in term for term in parts["word"].vocabulary_)
    # n-gramas de caracteres exclusivos de la centinela
    for gram in ("zzq", "zqc", "xq "):
        assert gram not in parts["char"].vocabulary_


def test_report_has_real_numeric_metrics(sentinel_run: dict) -> None:
    report = sentinel_run["report"]
    summary = report["summary"]
    for key in ("cv_f1_macro_mean", "cv_f1_macro_std", "cv_accuracy_mean"):
        assert isinstance(summary[key], float) and 0.0 <= summary[key] <= 1.0
    for key, value in summary["test_metrics"].items():
        if key != "n":
            assert isinstance(value, float) and 0.0 <= value <= 1.0, key
    assert summary["test_metrics"]["n"] == 49  # 48 + centinela
    for baseline in summary["baselines"]["test"].values():
        assert 0.0 <= baseline["f1_macro"] <= 1.0
    assert summary["n_configurations"] == 1
    assert len(report["cv_results"]) == 1
    per_fold = report["best_model_per_fold"]["f1_macro"]
    assert len(per_fold) == 5 and all(0.0 <= x <= 1.0 for x in per_fold)
    assert np.isclose(np.mean(per_fold), summary["cv_f1_macro_mean"], atol=1e-6)
    cm = np.array(report["test_evaluation"]["confusion_matrix"]["matrix"])
    assert cm.shape == (10, 10) and cm.sum() == 49
    thr = summary["abstention_thresholds"]
    assert set(thr) == {"min_coverage", "min_margin", "min_confidence"}


def test_report_files_written(tmp_path: Path) -> None:
    result = _train(tmp_path)
    data = json.loads((tmp_path / "educational_training_report.json").read_text(encoding="utf-8"))
    assert "summary" in data and data["summary"]["selected_config"] == "union_w1_2_c2_5__C10"
    md = (tmp_path / "educational_training_report.md").read_text(encoding="utf-8")
    assert "F1 macro en CV" in md
    meta = json.loads((tmp_path / "educational_metadata.json").read_text(encoding="utf-8"))
    for key in (
        "name", "version", "algorithm", "algorithm_id", "hyperparameters", "features", "target", "trained_at",
        "seed", "dependencies", "datasets", "metrics", "data_provenance", "limitations", "artifact",
        "classes", "commands", "abstention",
    ):
        assert key in meta, key
    assert meta["version"] == "1.0.0"
    assert meta["seed"] == 42
    assert len(meta["classes"]) == 10
    assert result["metadata"]["artifact"]["sha256"] == meta["artifact"]["sha256"]


def test_threshold_selection_uses_only_given_signals() -> None:
    """select_thresholds solo recibe señales de train (OOF) y de calibración OOD."""
    ind = pd.DataFrame(
        {"pre": [False] * 4, "negation": [False] * 4, "multi": [False] * 4, "coverage": [1.0] * 4,
         "p1": [0.9, 0.8, 0.3, 0.2], "margin": [0.8, 0.6, 0.1, 0.05], "correct": [True, True, False, False]}
    )
    ood = pd.DataFrame(
        {"pre": [False, True], "negation": [False, False], "multi": [False, False], "coverage": [0.0, 0.0],
         "p1": [0.25, 0.0], "margin": [0.05, 0.0]}
    )
    sel = train_mod.select_thresholds(ind, ood, target=1.0)
    assert sel["target_met"]
    assert sel["selected"]["ood_rejection"] == 1.0
    assert sel["selected"]["in_domain_correct_acceptance"] == 0.5
