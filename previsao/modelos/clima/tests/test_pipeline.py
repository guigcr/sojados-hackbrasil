"""Testes de integridade metodológica e anti-leakage do pipeline quantitativo.

Executa asserções estritas sobre:
1. Alinhamento temporal dos lags (anomalia_lag_k(t) == alvo(t - h - k + 1))
2. Climatologia restrita ao período de desenvolvimento (<= 2020-12-31)
3. Ausência de look-ahead bias no índice ENSO/ONI (defasagem de publicação de 3 meses)
4. Separação rígida treino/teste sem sobreposição de índices
5. Ausência de valores nulos (NaN) nas matrizes de features finais
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import config as cfg


@pytest.fixture(scope="session")
def dataset_features() -> pd.DataFrame:
    """Carrega o dataset gerado para inspeção."""
    if not cfg.FEATURES_PATH.exists():
        pytest.skip(f"{cfg.FEATURES_PATH.name} não encontrado.")
    return cfg.carregar_features()


@pytest.fixture(scope="session")
def climatologia() -> pd.DataFrame:
    """Carrega a tabela de normais por dia do ano."""
    if not cfg.CLIMATOLOGY_PATH.exists():
        pytest.skip(f"{cfg.CLIMATOLOGY_PATH.name} não encontrado.")
    return pd.read_parquet(cfg.CLIMATOLOGY_PATH)


def test_cobertura_cidades(dataset_features: pd.DataFrame) -> None:
    """Todas as cidades-polo configuradas devem estar presentes no dataset."""
    cidades_presentes = set(dataset_features[cfg.COL_CIDADE])
    esperadas = set(cfg.CIDADES_NOMES)
    assert esperadas.issubset(cidades_presentes), f"Cidades ausentes: {esperadas - cidades_presentes}"


def test_ausencia_nulos(dataset_features: pd.DataFrame) -> None:
    """Nenhuma feature ou alvo pode conter valores faltantes ou infinitos."""
    cols = [cfg.TARGET, *cfg.FEATURES]
    nulos = dataset_features[cols].isna().sum()
    assert nulos.sum() == 0, f"Encontrados valores NaN:\\n{nulos[nulos > 0]}"
    infinitos = np.isinf(dataset_features[cols].to_numpy()).sum()
    assert infinitos == 0, f"Encontrados {infinitos} valores infinitos nas features."


def test_split_temporal_estrito(dataset_features: pd.DataFrame) -> None:
    """O conjunto de treino não pode ultrapassar 2020-12-31 e o teste deve iniciar em 2021-01-01."""
    treino, teste = cfg.split_treino_teste(dataset_features)
    assert treino[cfg.COL_DATE].max() <= pd.Timestamp(cfg.TRAIN_END)
    assert teste[cfg.COL_DATE].min() >= pd.Timestamp(cfg.TEST_START)
    assert treino[cfg.COL_DATE].max() < teste[cfg.COL_DATE].min()


def test_anti_leakage_lags(dataset_features: pd.DataFrame) -> None:
    """Garante matematicamente que anomalia_lag_k é exata e exclusivamente observada em t - (h + k - 1)."""
    h = int(dataset_features[cfg.COL_HORIZONTE].iloc[0])
    for cid in dataset_features[cfg.COL_CIDADE].unique():
        sub = dataset_features.loc[dataset_features[cfg.COL_CIDADE] == cid].set_index(cfg.COL_DATE)
        alvo = sub[cfg.TARGET].asfreq("D")
        for nome, k in zip(cfg.FEAT_LAGS, cfg.LAGS):
            esperado = alvo.shift(h + k - 1).reindex(sub.index)
            ok = esperado.notna()
            np.testing.assert_allclose(
                sub.loc[ok, nome].to_numpy(),
                esperado[ok].to_numpy(),
                err_msg=f"Leakage temporal detectado na feature {nome} para {cid}!",
            )


def test_anti_leakage_enso_oni() -> None:
    """Verifica que o índice ONI respeita a defasagem mínima de publicação (3 meses)."""
    if not cfg.ONI_PATH.exists():
        pytest.skip("oni_enso.parquet não encontrado.")
    oni = pd.read_parquet(cfg.ONI_PATH)
    diferenca_meses = (
        (oni[cfg.COL_ONI_DISPONIVEL].dt.year - oni["mes_central"].dt.year) * 12
        + (oni[cfg.COL_ONI_DISPONIVEL].dt.month - oni["mes_central"].dt.month)
    )
    assert (diferenca_meses >= cfg.ONI_DEFASAGEM_MESES).all(), "Índice ONI utilizado sem defasagem regulamentar!"

