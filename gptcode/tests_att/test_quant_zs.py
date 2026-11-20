from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from modelos.mercado.quant_zs import avaliar, walk_forward


def test_walk_forward_respects_min_train_and_predicts_chronologically():
    rng = np.random.default_rng(42)
    index = pd.RangeIndex(180)
    X = pd.DataFrame({"x1": rng.normal(size=180), "x2": rng.normal(size=180)}, index=index)
    y = pd.Series((X["x1"] > 0).astype(float), index=index)
    pred = walk_forward(X, y, min_train=50, step=20)
    assert pred.iloc[:50].isna().all()
    assert pred.iloc[50:].notna().sum() > 100
    assert pred.dropna().between(0, 1).all()


def test_walk_forward_rejects_window_smaller_than_minimum_training():
    X = pd.DataFrame({"x": np.arange(100, dtype=float)})
    y = pd.Series((np.arange(100) % 2).astype(float))
    with pytest.raises(ValueError, match="janela"):
        walk_forward(X, y, min_train=50, janela=30)


def test_evaluate_does_not_report_invalid_binomial_p_value_against_test_set_baseline():
    y = pd.Series([0.0, 1.0, 0.0, 1.0])
    p = pd.Series([0.2, 0.8, 0.4, 0.6])
    result = avaliar(y, p)
    assert result["acerto"] == 1.0
    assert result["p_valor_vs_baseline"] is None
    assert "descritivos" in result["nota_inferencia"]


def test_evaluate_handles_empty_predictions():
    result = avaliar(pd.Series([0.0]), pd.Series([np.nan]))
    assert result["n_previsoes"] == 0
    assert result["p_valor_vs_baseline"] is None
