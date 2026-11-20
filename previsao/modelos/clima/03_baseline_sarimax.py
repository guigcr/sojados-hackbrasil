"""Módulo 3 — Baseline estatístico SARIMAX(1,0,1) com exógenas de Fourier.

Racional: a anomalia térmica tem forte persistência (memória sinótica de 2-5 dias).
Um ARMA captura essa inércia; Fourier absorve qualquer sazonalidade residual.
Qualquer modelo de ML precisa superar este baseline (e a persistência) para ter valor.
"""

from __future__ import annotations

import argparse
import logging
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.statespace.sarimax import SARIMAX

import config as cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("sarimax")

EXOG: list[str] = list(cfg.CALENDAR_FEATURES)


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Raiz do erro quadrático médio (penaliza erros grandes = eventos extremos)."""
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def checar_continuidade(df: pd.DataFrame) -> None:
    """ARMA assume passo diário regular; avisa se houver lacunas de calendário."""
    lacunas = int((df[cfg.COL_DATE].diff().dt.days > 1).sum())
    if lacunas:
        log.warning("%d lacunas de calendário na série: dinâmica ARMA fica aproximada.", lacunas)


def prever_h_passos(
    res: object, y_tr: np.ndarray, x_tr: np.ndarray, y_te: np.ndarray, x_te: np.ndarray, h: int
) -> np.ndarray:
    """Previsão h-passos-à-frente no teste com parâmetros fixos no treino (mesma info t-h do ML).

    Para ARMA(1,0,1) com exógenas (mu_t = c + x_t @ beta), a previsão filtrada de 1 passo
    em s+1 dado y_{<=s} incorpora o estado completo de Kalman; para h > 1 passos,
    E[y_{s+h} - mu_{s+h} | y_{<=s}] = phi^(h-1) * (y_hat_{s+1|s} - mu_{s+1}).
    """
    y_all = np.concatenate([y_tr, y_te])
    x_all = np.vstack([x_tr, x_te])
    res_full = res.append(y_te, exog=x_te, refit=False)
    pred_1step_all = np.asarray(res_full.predict(start=0, end=len(y_all) - 1, dynamic=False))
    if h == 1:
        return pred_1step_all[len(y_tr) :]

    params = pd.Series(res.params, index=res.param_names)
    c = float(params.get("intercept", 0.0))
    beta = np.array([ float(params[f"x{i}"]) for i in range(1, x_all.shape[1] + 1) ])
    phi = float(params["ar.L1"])
    mu = c + x_all @ beta

    idx_te = np.arange(len(y_tr), len(y_all))
    idx_origem = idx_te - h + 1  # passo s+1 onde a previsão 1-step usou observações até s = t-h
    return mu[idx_te] + (phi ** (h - 1)) * (pred_1step_all[idx_origem] - mu[idx_origem])


def avaliar_cidade(ds_cid: pd.DataFrame, cidade: str, horizonte: int) -> dict[str, object]:
    """Ajusta SARIMAX(1,0,1) em 2010-2020 e avalia no holdout 2021-2026 de uma cidade."""
    treino, teste = cfg.split_treino_teste(ds_cid)
    checar_continuidade(ds_cid)

    y_tr, y_te = treino[cfg.TARGET].to_numpy(), teste[cfg.TARGET].to_numpy()
    x_tr, x_te = treino[EXOG].to_numpy(), teste[EXOG].to_numpy()

    modelo = SARIMAX(y_tr, exog=x_tr, order=(1, 0, 1), trend="c")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        res = modelo.fit(disp=False, maxiter=200)

    pred_hstep = prever_h_passos(res, y_tr, x_tr, y_te, x_te, horizonte)
    pred_multi = res.forecast(steps=len(y_te), exog=x_te)
    pred_persist = teste[cfg.FEAT_LAGS[0]].to_numpy()
    pred_clim = np.zeros_like(y_te)

    return {
        "regiao": cfg.REGIAO_POR_CIDADE.get(cidade, ""),
        "cidade": cidade,
        f"RMSE_SARIMAX_{horizonte}step": rmse(y_te, pred_hstep),
        f"MAE_SARIMAX_{horizonte}step": float(mean_absolute_error(y_te, pred_hstep)),
        f"RMSE_Persistencia_t-{horizonte}": rmse(y_te, pred_persist),
        "RMSE_SARIMAX_multistep": rmse(y_te, pred_multi),
        "RMSE_Climatologia": rmse(y_te, pred_clim),
    }


def main() -> None:
    """Treina em 2010-2020 e avalia em 2021-2026 para todas as cidades-polo (ou uma específica)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cidade", default="TODAS", choices=["TODAS", *cfg.CIDADES_NOMES])
    args = parser.parse_args()

    ds = cfg.carregar_features(args.cidade)
    horizonte = int(ds[cfg.COL_HORIZONTE].iloc[0]) if cfg.COL_HORIZONTE in ds.columns else 1
    cidades = [c for c in cfg.CIDADES_NOMES if c in set(ds[cfg.COL_CIDADE])]

    linhas: list[dict[str, object]] = []
    for cid in cidades:
        ds_cid = ds.loc[ds[cfg.COL_CIDADE] == cid].sort_values(cfg.COL_DATE).reset_index(drop=True)
        res_cid = avaliar_cidade(ds_cid, cid, horizonte)
        linhas.append(res_cid)
        log.info(
            "%s | SARIMAX %d-step RMSE=%.4f | Persistência RMSE=%.4f",
            cid,
            horizonte,
            res_cid[f"RMSE_SARIMAX_{horizonte}step"],
            res_cid[f"RMSE_Persistencia_t-{horizonte}"],
        )

    tabela = pd.DataFrame(linhas)
    col_rmse = f"RMSE_SARIMAX_{horizonte}step"
    print(f"\n=== Baseline SARIMAX(1,0,1) — Teste 2021-2026 (h={horizonte}) ===")
    print(tabela.round(4).to_string(index=False))
    print(f"\nMédia RMSE SARIMAX(1,0,1) [{horizonte}-step] nas {len(tabela)} cidades: {tabela[col_rmse].mean():.4f}")


if __name__ == "__main__":
    main()

