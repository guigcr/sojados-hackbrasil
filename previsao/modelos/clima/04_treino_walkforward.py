"""Módulo 4 — LightGBM com validação walk-forward (TimeSeriesSplit).

Treina e avalia:
1. Modelo Global Unificado Nacional (dados em painel cross-sectional das 9 praças)
2. Reporta desempenho detalhado por praça agrícola

Racional: árvores de gradiente capturam interações não-lineares e transfer learning
entre bacias agrícolas a partir do momento em que o alvo Z-Score já está normalizado.
"""

from __future__ import annotations

import argparse
import json
import logging

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import TimeSeriesSplit

import config as cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("walkforward")

FEATURES: list[str] = list(cfg.FEATURES)
GLOBAL_FEATURES: list[str] = list(cfg.GLOBAL_FEATURES)

LGBM_PARAMS: dict[str, float | int | str] = {
    "objective": "regression",
    "n_estimators": 600,
    "learning_rate": 0.02,
    "num_leaves": 31,
    "max_depth": 6,
    "min_child_samples": 80,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "random_state": cfg.RANDOM_STATE,
    "n_jobs": -1,
    "verbose": -1,
}


def novo_modelo() -> LGBMRegressor:
    """Instancia o regressor com hiperparâmetros conservadores (anti-overfitting)."""
    return LGBMRegressor(**LGBM_PARAMS)


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Raiz do erro quadrático médio (sensível a anomalias extremas)."""
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def preparar_painel_global(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona colunas categóricas nativas para o modelo nacional em painel."""
    df_out = df.copy()
    df_out[cfg.FEAT_CIDADE_CAT] = df_out[cfg.COL_CIDADE].astype("category")
    df_out[cfg.FEAT_REGIAO_CAT] = df_out[cfg.COL_CIDADE].map(cfg.REGIAO_POR_CIDADE).astype("category")
    return df_out


def walk_forward_global(treino: pd.DataFrame) -> pd.DataFrame:
    """Validação temporal em painel: divide por blocos de datas (todos os polos juntos)."""
    datas_unicas = np.sort(treino[cfg.COL_DATE].unique())
    n_splits = cfg.N_SPLITS
    tam_fold = len(datas_unicas) // (n_splits + 1)
    linhas = []

    for fold in range(1, n_splits + 1):
        idx_corte_tr = tam_fold * fold
        idx_inicio_va = idx_corte_tr + cfg.CV_GAP
        idx_fim_va = tam_fold * (fold + 1)
        if idx_inicio_va >= len(datas_unicas):
            break

        datas_tr = datas_unicas[:idx_corte_tr]
        datas_va = datas_unicas[idx_inicio_va:idx_fim_va]

        sub_tr = treino[treino[cfg.COL_DATE].isin(datas_tr)]
        sub_va = treino[treino[cfg.COL_DATE].isin(datas_va)]

        mod = novo_modelo().fit(sub_tr[GLOBAL_FEATURES], sub_tr[cfg.TARGET])
        pred = mod.predict(sub_va[GLOBAL_FEATURES])
        y_va = sub_va[cfg.TARGET].to_numpy()

        linhas.append({
            "fold": fold,
            "treino_ate": str(pd.Timestamp(datas_tr[-1]).date()),
            "valid": f"{pd.Timestamp(datas_va[0]).date()} -> {pd.Timestamp(datas_va[-1]).date()}",
            "amostras_treino": len(sub_tr),
            "amostras_val": len(sub_va),
            "RMSE": rmse(y_va, pred),
            "MAE": float(mean_absolute_error(y_va, pred)),
        })
    return pd.DataFrame(linhas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refit-full", action="store_true", help="Salva também modelo treinado em 2010-2026.")
    args = parser.parse_args()

    ds = cfg.carregar_features()
    ds = preparar_painel_global(ds)
    horizonte = int(ds[cfg.COL_HORIZONTE].iloc[0]) if cfg.COL_HORIZONTE in ds.columns else 1
    treino, holdout = cfg.split_treino_teste(ds)

    log.info("=== Walk-Forward CV (Modelo Global Unificado Nacional: 9 Polos) ===")
    cv_global = walk_forward_global(treino)
    print("\n=== Walk-forward CV Global (2010-2020) ===")
    print(cv_global.round(4).to_string(index=False))
    print(f"\nMédia Global CV: RMSE={cv_global['RMSE'].mean():.4f} | MAE={cv_global['MAE'].mean():.4f}")

    # Treina o modelo unificado na base de desenvolvimento (2010-2020)
    log.info("Ajustando Modelo Global Unificado em 2010-2020 (%d amostras)...", len(treino))
    mod_global = novo_modelo().fit(treino[GLOBAL_FEATURES], treino[cfg.TARGET])
    pred_global = mod_global.predict(holdout[GLOBAL_FEATURES])
    holdout = holdout.copy()
    holdout["pred_global"] = pred_global

    # Avaliação do Modelo Unificado por Praça e Global
    resumo_cidades = []
    meta_cidades = {}
    for cid in cfg.CIDADES_NOMES:
        sub = holdout[holdout[cfg.COL_CIDADE] == cid]
        y_cid = sub[cfg.TARGET].to_numpy()
        pred_cid = sub["pred_global"].to_numpy()
        rmse_cid = rmse(y_cid, pred_cid)
        mae_cid = float(mean_absolute_error(y_cid, pred_cid))
        rmse_pers = rmse(y_cid, sub[cfg.FEAT_LAGS[0]].to_numpy())

        resumo_cidades.append({
            "regiao": cfg.REGIAO_POR_CIDADE.get(cid, ""),
            "cidade": cid,
            "Holdout_RMSE_Global_LGBM": rmse_cid,
            "Holdout_MAE_Global_LGBM": mae_cid,
            f"Holdout_RMSE_Persist_t-{horizonte}": rmse_pers,
            "Ganho_vs_Persist_pct": round((1.0 - (rmse_cid / rmse_pers)) * 100, 2),
        })
        meta_cidades[cid] = {
            "regiao": cfg.REGIAO_POR_CIDADE.get(cid, ""),
            "holdout": {"rmse": rmse_cid, "mae": mae_cid, "rmse_persistencia": rmse_pers},
        }

    df_resumo = pd.DataFrame(resumo_cidades)
    print(f"\n=== Holdout 2021-2026: Desempenho do Modelo Unificado nas 9 Praças (h={horizonte}) ===")
    print(df_resumo.to_string(index=False))
    print(
        f"\nMédia Nacional Holdout -> RMSE LGBM Global={df_resumo['Holdout_RMSE_Global_LGBM'].mean():.4f} "
        f"vs Persistência={df_resumo[f'Holdout_RMSE_Persist_t-{horizonte}'].mean():.4f} "
        f"(Ganho Médio: {df_resumo['Ganho_vs_Persist_pct'].mean():.2f}%)"
    )

    cfg.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(mod_global, cfg.MODEL_PATH)

    meta = {
        "tipo_modelo": "Global_Unificado_Painel",
        "horizonte": horizonte,
        "features": GLOBAL_FEATURES,
        "target": cfg.TARGET,
        "params": LGBM_PARAMS,
        "cv_global": {
            "rmse_medio": float(cv_global["RMSE"].mean()),
            "mae_medio": float(cv_global["MAE"].mean()),
        },
        "holdout_nacional": {
            "rmse_medio": float(df_resumo["Holdout_RMSE_Global_LGBM"].mean()),
            "mae_medio": float(df_resumo["Holdout_MAE_Global_LGBM"].mean()),
        },
        "cidades": meta_cidades,
    }

    if args.refit_full:
        mod_full = novo_modelo().fit(ds[GLOBAL_FEATURES], ds[cfg.TARGET])
        joblib.dump(mod_full, cfg.MODEL_FULL_PATH)
        meta["modelo_producao"] = str(cfg.MODEL_FULL_PATH.name)
        log.info("Modelo Unificado de produção (2010-2026, %d amostras) salvo em %s", len(ds), cfg.MODEL_FULL_PATH)

    cfg.MODEL_META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    log.info("Modelo Unificado (treino 2010-2020) salvo em %s", cfg.MODEL_PATH)


if __name__ == "__main__":
    main()
