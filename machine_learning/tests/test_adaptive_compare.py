"""Comparación v1 frente a v2 del motor adaptativo (contrato de la Fase 3.1, §4 y §5)."""

from __future__ import annotations

import pytest

from machine_learning.adaptive_model import compare as cmp
from machine_learning.common.model_versions import model_paths


def _require_versions() -> None:
    for v in (cmp.V1, cmp.V2):
        mp, md = model_paths("adaptive", v)
        if not (mp.is_file() and md.is_file()):
            pytest.skip(f"artefacto adaptativo {v} no disponible (ignorado por Git)")


def test_compare_is_reproducible_and_complete(tmp_path) -> None:
    _require_versions()
    a = cmp.compare(output_dir=tmp_path / "a")
    b = cmp.compare(output_dir=tmp_path / "b")
    for ext in (".json", ".md"):
        name = cmp.OUTPUT_NAME + ext
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert a == b
    assert set(a["sets"]) == {"test_v1", "test_v2"}
    for s in a["sets"].values():
        for v in ("v1", "v2"):
            assert set(s[v]["metrics"]) == {"rmse", "mae", "r2", "medae", "bias"}
            assert set(s[v]["segments"]) == {"1-2", "3-5", "6-10"}
            assert sum(seg["n"] for seg in s[v]["segments"].values()) == s["n_rows"]
    assert a["versions"]["v1"]["version"] == "1.0.0" and a["versions"]["v2"]["version"] == "2.0.0"
    md = (tmp_path / "a" / (cmp.OUTPUT_NAME + ".md")).read_text(encoding="utf-8")
    assert "distribución del generador v1" in md and "NO promueve" in md


def _set(rmse: float, bias_hi: float, under_hi: float, mae_lo: float) -> dict:
    seg = {"6-10": {"n": 10, "bias": bias_hi, "share_underestimated": under_hi}, "1-2": {"mae": mae_lo}}
    return {"metrics": {"rmse": rmse}, "segments": seg}


def test_promotion_check_logic() -> None:
    cv = {"available": True, "rmse": {"mean": 1.5}, "baselines": {"d": {"rmse": {"mean": 1.8}}}}
    good = {"t": {"v1": _set(2.0, -5.0, 1.0, 0.6), "v2": _set(1.9, -4.0, 0.9, 0.7)}}
    assert cmp.promotion_check(good, cv)["meets_all"] is True
    # 1-2 degradado > 25 %
    bad_lo = {"t": {"v1": _set(2.0, -5.0, 1.0, 0.6), "v2": _set(1.9, -4.0, 0.9, 0.8)}}
    assert cmp.promotion_check(bad_lo, cv)["criteria"]["seg_1_2_not_degraded_on_t"] is False
    # más subestimación en 6-10
    bad_hi = {"t": {"v1": _set(2.0, -4.0, 0.9, 0.6), "v2": _set(1.9, -5.0, 1.0, 0.6)}}
    assert cmp.promotion_check(bad_hi, cv)["meets_all"] is False
    # no supera a un baseline en CV
    cv_bad = dict(cv, baselines={"d": {"rmse": {"mean": 1.4}}})
    assert cmp.promotion_check(good, cv_bad)["criteria"]["cv_rmse_beats_all_baselines"] is False
