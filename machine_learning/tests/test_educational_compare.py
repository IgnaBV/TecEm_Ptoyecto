"""Comparación v1 frente a v2 del motor educativo (Fase 3.1, §4): determinismo y estructura."""

from __future__ import annotations

from pathlib import Path

import pytest

from machine_learning.common.model_versions import model_paths
from machine_learning.educational_model import compare as cmp

pytestmark = pytest.mark.skipif(
    not all(model_paths("educational", v)[0].is_file() for v in (cmp.V1, cmp.V2)),
    reason="artefactos v1/v2 no disponibles (ignorados por Git)",
)


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, dict]:
    a, b = tmp_path_factory.mktemp("cmp_a"), tmp_path_factory.mktemp("cmp_b")
    report = cmp.compare(output_dir=a)
    cmp.compare(output_dir=b)
    return a, b, report


def test_comparison_is_deterministic(runs) -> None:
    a, b, _ = runs
    for ext in ("json", "md"):
        name = f"{cmp.OUTPUT_NAME}.{ext}"
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_comparison_covers_both_versions_and_all_sets(runs) -> None:
    _, _, report = runs
    assert report["versions"] == [cmp.V1, cmp.V2]
    for v in (cmp.V1, cmp.V2):
        assert set(report["results"][v]) == set(cmp.SET_ORDER)
        ood = report["results"][v]["ood_eval"]
        assert set(ood["by_category"]) == {"out_of_domain", "unsupported", "negative", "ambiguous", "multi_intent", "invalid"}
        ind = report["results"][v]["independent_eval"]
        assert ind["classifier"]["n"] == 300
        assert 0.0 <= ind["with_abstention"]["wrong_acceptance_rate"] <= ind["with_abstention"]["acceptance_rate"] <= 1.0
    assert report["models"][cmp.V1]["rules_version"] == "v1"
    assert report["models"][cmp.V2]["rules_version"] == "v2"
    assert any("no existían para la v1" in w.lower() for w in report["warnings"])


def test_promotion_criteria_are_reported(runs) -> None:
    _, _, report = runs
    p = report["promotion"]
    assert set(p["checks"]) == {
        "independent_f1_macro_improves", "independent_accepted_accuracy_improves", "ood_eval_acceptance_not_increased"
    }
    assert p["v2_meets_criteria"] == all(c["met"] for c in p["checks"].values())
