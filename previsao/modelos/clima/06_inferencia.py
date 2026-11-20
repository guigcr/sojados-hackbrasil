"""Módulo de inferência / scoring para ambiente de produção.

Lê os dados mais recentes de uma praça, reconstrói as features respeitando o horizonte h
e emite a previsão da anomalia com probabilidade de evento extremo (|Z| > 1.5 e |Z| > 2.0).
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import date
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

import config as cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("inferencia")


def carregar_modelo_producao() -> tuple[LGBMRegressor, dict[str, Any]]:
    """Carrega o modelo de produção (2010-2026) se existir, senão o modelo padrão."""
    caminho = cfg.MODEL_FULL_PATH if cfg.MODEL_FULL_PATH.exists() else cfg.MODEL_PATH
    if not caminho.exists():
        raise FileNotFoundError(f"Nenhum modelo encontrado em {caminho}.")
    modelo: LGBMRegressor = joblib.load(caminho)
    meta: dict[str, Any] = {}
    if cfg.MODEL_META_PATH.exists():
        meta = json.loads(cfg.MODEL_META_PATH.read_text())
    return modelo, meta


def classificar_risco(z_pred: float, cv_rmse: float) -> dict[str, Any]:
    """Estima a probabilidade analítica (normal) de anomalias extremas baseada no RMSE do modelo."""
    from scipy.stats import norm

    # E[Z] = z_pred, Std[Z - z_pred] = cv_rmse
    prob_calor_extremo = float(1.0 - norm.cdf(1.5, loc=z_pred, scale=cv_rmse))
    prob_frio_extremo = float(norm.cdf(-1.5, loc=z_pred, scale=cv_rmse))
    prob_critica = float(
        (1.0 - norm.cdf(2.0, loc=z_pred, scale=cv_rmse)) + norm.cdf(-2.0, loc=z_pred, scale=cv_rmse)
    )

    if z_pred >= 1.5:
        categoria = "CALOR_EXTREMO"
    elif z_pred <= -1.5:
        categoria = "FRIO_EXTREMO"
    elif z_pred >= 0.8:
        categoria = "MODERADAMENTE_QUENTE"
    elif z_pred <= -0.8:
        categoria = "MODERADAMENTE_FRIO"
    else:
        categoria = "NEUTRO"

    return {
        "categoria": categoria,
        "prob_z_maior_1.5": round(prob_calor_extremo, 3),
        "prob_z_menor_-1.5": round(prob_frio_extremo, 3),
        "prob_evento_extremo_2sigma": round(prob_critica, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cidade", default="TODAS", choices=["TODAS", *cfg.CIDADES_NOMES])
    args = parser.parse_args()

    modelos_obj, meta = carregar_modelo_producao()
    ds = cfg.carregar_features(args.cidade)
    clim_all = pd.read_parquet(cfg.CLIMATOLOGY_PATH)
    cidades = [c for c in cfg.CIDADES_NOMES if c in set(ds[cfg.COL_CIDADE])]

    boletim: list[dict[str, Any]] = []
    for cid in cidades:
        ds_cidade = ds.loc[ds[cfg.COL_CIDADE] == cid].sort_values(cfg.COL_DATE)
        ultima_linha = ds_cidade.iloc[[-1]]
        data_alvo = ultima_linha[cfg.COL_DATE].iloc[0]
        horizonte = int(ultima_linha[cfg.COL_HORIZONTE].iloc[0]) if cfg.COL_HORIZONTE in ultima_linha.columns else 1

        modelo = modelos_obj[cid] if isinstance(modelos_obj, dict) else modelos_obj
        
        # Prepara features para o modelo (suporta tanto modelo unificado com categorias quanto local)
        x = ultima_linha.copy()
        if cfg.FEAT_CIDADE_CAT in modelo.feature_name_:
            x[cfg.FEAT_CIDADE_CAT] = pd.Categorical([cid], categories=list(cfg.CIDADES_NOMES))
        if cfg.FEAT_REGIAO_CAT in modelo.feature_name_:
            x[cfg.FEAT_REGIAO_CAT] = pd.Categorical([cfg.REGIAO_POR_CIDADE.get(cid, "")], categories=list(set(cfg.REGIAO_POR_CIDADE.values())))
        
        x_features = x[modelo.feature_name_]
        z_pred = float(modelo.predict(x_features)[0])
        cv_rmse = float(meta.get("cidades", {}).get(cid, {}).get("cv", {}).get("rmse_medio", 0.65))
        risco = classificar_risco(z_pred, cv_rmse)

        doy_clim = min(int(data_alvo.day_of_year), 365)
        if cfg.COL_CIDADE in clim_all.columns:
            linha_clim = clim_all.loc[(clim_all[cfg.COL_CIDADE] == cid) & (clim_all["doy"] == doy_clim)].iloc[0]
        else:
            linha_clim = clim_all.loc[doy_clim]
        t_media_doy = float(linha_clim["clim_media"])
        t_std_doy = float(linha_clim["clim_std"])
        t_absoluta_pred = t_media_doy + z_pred * t_std_doy

        boletim.append(
            {
                "regiao": cfg.REGIAO_POR_CIDADE.get(cid, ""),
                "cidade": cid,
                "data_alvo": str(data_alvo.date()),
                "h": horizonte,
                "previsao_z": round(z_pred, 3),
                "temp_est_c": round(t_absoluta_pred, 1),
                "normal_c": round(t_media_doy, 1),
                **risco,
            }
        )

    print("\n=== Boletim Quantitativo de Anomalia Térmica (9 Cidades-Polo) ===")
    print(pd.DataFrame(boletim).to_string(index=False))


if __name__ == "__main__":
    main()

