"""¿Permiten las features distinguir los casos difíciles? Techo de Bayes del generador v2.

Análisis DESCRIPTIVO del dataset SINTÉTICO. Usa el estado latente que devuelve
``generate_dataset.generate_with_latent`` (habilidad, forma, dispersión y la esperanza
exacta ``E[y | estado latente]``). Ese estado no existe en producción, no se guarda en
el CSV y no interviene en el entrenamiento ni en la selección de modelos.

Qué mide
--------
1. **Techo de Bayes con información latente completa** ("oráculo"): el predictor
   ``E[y | latente]`` es el mejor posible en error cuadrático para CUALQUIER modelo,
   porque ninguna feature observable contiene más información que el estado latente.
   Su RMSE es el error irreducible del proceso generador (ruido NegBin + censura).
2. **Techo estimado con las 7 features observables**: un GBR ajustado (GroupKFold 5
   por ``student_id``, solo train) a la esperanza latente ``E`` (objetivo sin ruido) y
   evaluado contra ``y``. Aproxima ``E[y | x]``; es una estimación, no una cota exacta.
3. **Separabilidad de 6–10**: correlaciones de cada feature con ``y`` y con
   ``1[y ≥ 6]``, AUC de cada feature y de ambos techos para detectar ``y ≥ 6``, y
   medias de las features por segmento.
4. **Ausencia de relación determinista**: varianza condicional media ``Var[y | latente]``
   frente a ``Var[y]``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score, roc_auc_score, root_mean_squared_error
from sklearn.model_selection import GroupKFold

SEGMENTS: list[tuple[str, int, int]] = [("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10)]
FEATURES_7: list[str] = [
    "missions_completed", "accuracy", "average_attempts", "average_time_seconds",
    "current_streak", "difficulty", "progress_rate",
]
TARGET = "next_mission_attempts"
CEILING_GBR_PARAMS = {"n_estimators": 300, "learning_rate": 0.05, "max_depth": 3, "min_samples_leaf": 20}
SEED = 42


def _metrics(y: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    return {
        "rmse": float(root_mean_squared_error(y, pred)),
        "mae": float(mean_absolute_error(y, pred)),
        "r2": float(r2_score(y, pred)),
    }


def _segments(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    out = {}
    for name, lo, hi in SEGMENTS:
        m = (y >= lo) & (y <= hi)
        n = int(m.sum())
        out[name] = {
            "n": n,
            "mean_true": float(y[m].mean()) if n else None,
            "mean_pred": float(pred[m].mean()) if n else None,
            "bias": float((pred[m] - y[m]).mean()) if n else None,
        } if n else {"n": 0}
    return out


def _auc(label: np.ndarray, score: np.ndarray) -> float | None:
    if label.min() == label.max():
        return None
    return float(roc_auc_score(label, score))


def oracle_ceiling(df: pd.DataFrame, latent: pd.DataFrame) -> dict[str, Any]:
    """Métricas del predictor oráculo ``E[y | latente]`` (techo absoluto)."""
    y = df[TARGET].to_numpy(dtype=float)
    e = latent["expected_attempts"].to_numpy(dtype=float)
    var_y = float(np.var(y))
    mean_cond_var = float(latent["conditional_variance"].mean())
    return {
        "n": len(y),
        **_metrics(y, e),
        "auc_ge6": _auc((y >= 6).astype(int), e),
        "segments": _segments(y, e),
        "var_y": var_y,
        "mean_conditional_variance": mean_cond_var,
        "irreducible_share_of_variance": mean_cond_var / var_y if var_y else None,
    }


def feature_ceiling(train: pd.DataFrame, latent_train: pd.DataFrame, n_splits: int = 5) -> dict[str, Any]:
    """GBR (GroupKFold por estudiante) ajustado a E[y|latente] con las 7 features; evaluado contra y."""
    X = train[FEATURES_7]
    y = train[TARGET].to_numpy(dtype=float)
    e = latent_train["expected_attempts"].to_numpy(dtype=float)
    pred = np.full(len(y), np.nan)
    for tr, va in GroupKFold(n_splits=n_splits).split(X, y, groups=train["student_id"]):
        m = GradientBoostingRegressor(random_state=SEED, **CEILING_GBR_PARAMS).fit(X.iloc[tr], e[tr])
        pred[va] = m.predict(X.iloc[va])
    pred = np.clip(pred, 1, 10)
    return {
        "method": (f"GBR {CEILING_GBR_PARAMS} ajustado a E[y|latente] (objetivo sin ruido) con GroupKFold("
                   f"{n_splits}) por student_id sobre TRAIN; predicción fuera de fold, recortada a [1, 10]."),
        "n": len(y),
        **_metrics(y, pred),
        "r2_vs_latent_expectation": float(r2_score(e, pred)),
        "auc_ge6": _auc((y >= 6).astype(int), pred),
        "segments": _segments(y, pred),
    }


def feature_separability(df: pd.DataFrame) -> dict[str, Any]:
    y = df[TARGET].astype(float)
    hard = (y >= 6).astype(int)
    out: dict[str, Any] = {"per_feature": {}, "means_by_segment": {}}
    for f in FEATURES_7:
        x = df[f].astype(float)
        auc = _auc(hard.to_numpy(), x.to_numpy())
        out["per_feature"][f] = {
            "pearson_y": float(x.corr(y)),
            "spearman_y": float(x.rank().corr(y.rank())),
            "pearson_ge6": float(x.corr(hard.astype(float))),
            "auc_ge6": auc,
            "auc_ge6_oriented": None if auc is None else max(auc, 1 - auc),
        }
    for name, lo, hi in SEGMENTS:
        m = (y >= lo) & (y <= hi)
        out["means_by_segment"][name] = {"n": int(m.sum()), **{f: float(df.loc[m, f].mean()) for f in FEATURES_7}}
    return out


def latent_composition(df: pd.DataFrame, latent: pd.DataFrame) -> dict[str, Any]:
    y = df[TARGET]
    out = {}
    for name, lo, hi in SEGMENTS:
        m = ((y >= lo) & (y <= hi)).to_numpy()
        n = int(m.sum())
        out[name] = {
            "n": n,
            "share_needs_support": float(latent.loc[m, "needs_support"].mean()) if n else None,
            "share_erratic": float(latent.loc[m, "erratic"].mean()) if n else None,
            "by_profile": {str(k): int(v) for k, v in df.loc[m, "profile"].value_counts().sort_index().items()},
        }
    stu = latent.assign(student_id=df["student_id"].to_numpy()).drop_duplicates("student_id")
    out["students"] = {
        "total": len(stu),
        "needs_support": int(stu["needs_support"].sum()),
        "erratic": int(stu["erratic"].sum()),
    }
    return out


def near_duplicate_variability(df: pd.DataFrame) -> dict[str, Any]:
    """Grupos de filas con features observables casi idénticas: ¿tienen el mismo y?

    Discretiza las features (difficulty exacta; accuracy y average_attempts en pasos de
    0,1 y 0,5; tiempo en pasos de 30 s; missions_completed en tramos de 5). Si la relación
    fuese determinista, dentro de cada grupo y sería constante.
    """
    key = pd.DataFrame({
        "d": df["difficulty"],
        "acc": (df["accuracy"] / 0.1).round().astype(int),
        "avg": (df["average_attempts"] / 0.5).round().astype(int),
        "t": (df["average_time_seconds"] / 30).round().astype(int),
        "m": (df["missions_completed"] // 5).astype(int),
    })
    g = df.groupby([key[c] for c in key.columns])[TARGET]
    sizes = g.transform("size")
    multi = sizes >= 2
    groups = g.agg(["size", "nunique", "std"])
    groups = groups[groups["size"] >= 2]
    return {
        "binning": "difficulty exacta; accuracy/0.1; average_attempts/0.5; average_time_seconds/30; missions_completed//5",
        "rows_in_groups_ge2": int(multi.sum()),
        "groups_ge2": len(groups),
        "share_groups_with_varying_y": float((groups["nunique"] > 1).mean()) if len(groups) else None,
        "mean_within_group_std": float(groups["std"].mean()) if len(groups) else None,
    }


def analyze(df: pd.DataFrame, latent: pd.DataFrame, train_ids: set[str], test_ids: set[str]) -> dict[str, Any]:
    """Análisis completo. ``df`` y ``latent`` alineados por fila (mismo ``session_id``)."""
    if not (df["session_id"].to_numpy() == latent["session_id"].to_numpy()).all():
        raise ValueError("df y latente no están alineados")
    in_train = df["student_id"].isin(train_ids).to_numpy()
    in_test = df["student_id"].isin(test_ids).to_numpy()
    train, lat_train = df[in_train].reset_index(drop=True), latent[in_train].reset_index(drop=True)
    return {
        "note": ("Análisis descriptivo con el estado LATENTE del generador (no existe en producción, no está en el "
                 "CSV y no interviene en el entrenamiento). El techo con features se estima solo con TRAIN."),
        "oracle_bayes_ceiling": {
            "definition": "Predictor E[y | estado latente completo]: el mínimo error cuadrático alcanzable por "
                          "cualquier modelo con los datos de este generador.",
            "all": oracle_ceiling(df, latent),
            "train": oracle_ceiling(train, lat_train),
            "test": oracle_ceiling(df[in_test].reset_index(drop=True), latent[in_test].reset_index(drop=True)),
        },
        "feature_ceiling_train_cv": feature_ceiling(train, lat_train),
        "feature_separability": feature_separability(df),
        "latent_composition": latent_composition(df, latent),
        "near_duplicate_variability": near_duplicate_variability(df),
    }
