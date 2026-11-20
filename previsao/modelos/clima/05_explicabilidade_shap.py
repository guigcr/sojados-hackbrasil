"""Módulo 5 — Explicabilidade com SHAP (TreeExplainer).

Racional: para mesa de commodities/agronomia, saber POR QUE o modelo prevê uma
anomalia (inércia térmica? acúmulo de calor? dias extremos recentes?) é tão
importante quanto a previsão em si.
"""

from __future__ import annotations

import argparse
import logging

import joblib
import matplotlib

matplotlib.use("Agg")  # backend sem display (servidor/CI)
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shap  # noqa: E402
from lightgbm import LGBMRegressor  # noqa: E402

import config as cfg  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("shap")

DPI: int = 300


def carregar_modelos(ds: pd.DataFrame) -> dict[str, LGBMRegressor]:
    """Carrega o dicionário {cidade: LGBMRegressor} (ou modelo único) salvo no Módulo 4."""
    obj = joblib.load(cfg.MODEL_PATH)
    if isinstance(obj, dict):
        return obj
    cidade_unica = str(ds[cfg.COL_CIDADE].iloc[0])
    return {cidade_unica: obj}


def salvar_plot(shap_values: np.ndarray, x: pd.DataFrame, caminho: str, tipo: str, titulo: str) -> None:
    """Gera e salva um summary_plot do SHAP em alta resolução."""
    plt.figure()
    shap.summary_plot(shap_values, x, plot_type=tipo, show=False, max_display=len(x.columns))
    plt.title(titulo, fontsize=11)
    plt.tight_layout()
    plt.savefig(caminho, dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close("all")
    log.info("Figura salva em %s", caminho)


def main() -> None:
    """Explica as previsões dos últimos N dias de cada cidade-polo e gera plots individuais e consolidados."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cidade", default="TODAS", choices=["TODAS", *cfg.CIDADES_NOMES])
    args = parser.parse_args()

    ds = cfg.carregar_features(args.cidade)
    horizonte = int(ds[cfg.COL_HORIZONTE].iloc[0]) if cfg.COL_HORIZONTE in ds.columns else 1
    modelos = carregar_modelos(ds)
    cidades = [c for c in cfg.CIDADES_NOMES if c in set(ds[cfg.COL_CIDADE]) and c in modelos]

    cfg.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    lista_shap: list[np.ndarray] = []
    lista_x: list[pd.DataFrame] = []
    periodo = ""

    for cid in cidades:
        janela = ds.loc[ds[cfg.COL_CIDADE] == cid].sort_values(cfg.COL_DATE).tail(cfg.SHAP_ULTIMOS_DIAS)
        x_cid = janela[list(cfg.FEATURES)]
        explainer = shap.TreeExplainer(modelos[cid])
        sv_cid = np.asarray(explainer.shap_values(x_cid))
        periodo = f"{janela[cfg.COL_DATE].min().date()} a {janela[cfg.COL_DATE].max().date()}"

        cid_dir = cfg.ARTIFACTS_DIR / cid
        cid_dir.mkdir(parents=True, exist_ok=True)
        salvar_plot(
            sv_cid, x_cid, str(cid_dir / f"shap_beeswarm_h{horizonte}.png"), "dot",
            f"SHAP — anomalia térmica (Z) | {cid} | {periodo}",
        )
        salvar_plot(
            sv_cid, x_cid, str(cid_dir / f"shap_bar_h{horizonte}.png"), "bar",
            f"Importância média |SHAP| | {cid} | {periodo}",
        )
        lista_shap.append(sv_cid)
        lista_x.append(x_cid)

    shap_total = np.vstack(lista_shap)
    x_total = pd.concat(lista_x, ignore_index=True)
    rotulo = cidades[0] if len(cidades) == 1 else f"{len(cidades)} Cidades-Polo"

    salvar_plot(
        shap_total, x_total, str(cfg.SHAP_PNG_PATH), "dot",
        f"SHAP — anomalia térmica (Z) | {rotulo} | {periodo}",
    )
    salvar_plot(
        shap_total, x_total, str(cfg.SHAP_BAR_PNG_PATH), "bar",
        f"Importância média |SHAP| | {rotulo} | {periodo}",
    )

    importancia = pd.Series(np.abs(shap_total).mean(axis=0), index=x_total.columns).sort_values(ascending=False)
    print(f"\n=== Importância média |SHAP| ({rotulo}) ===")
    print(importancia.round(4).to_string())


if __name__ == "__main__":
    main()

