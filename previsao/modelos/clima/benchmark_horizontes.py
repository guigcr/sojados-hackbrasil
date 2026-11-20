"""Benchmark Multi-Horizonte (h=1, h=3, h=7 dias).

Avalia a perda de sinal preditivo do SARIMAX, LightGBM e Persistência
ao longo do aumento do lead-time (horizonte de antecedência) em praças contrastantes:
- Sorriso_MT (Cerrado - dominado por veranicos e inércia de calor)
- Cascavel_PR (Sul - dominado por frentes polares e risco de geada)
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd

import config as cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("benchmark_horizontes")

HORIZONTES: tuple[int, ...] = (1, 3, 7)
CIDADES_TESTE: tuple[str, ...] = ("Sorriso_MT", "Cascavel_PR")


def executar(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        log.error("Erro:\\n%s", res.stderr)
        raise RuntimeError(f"Comando falhou: {' '.join(cmd)}")
    return res


def main() -> None:
    py = sys.executable
    linhas: list[dict[str, object]] = []

    for h in HORIZONTES:
        log.info("=== Processando Horizonte h=%d dias ===", h)
        # 1. Gera features com o deslocamento shift(h)
        executar([py, "02_engenharia_features.py", "--cidade", "TODAS", "--horizonte", str(h)])

        # 2. Avalia SARIMAX h-passos
        res_sarimax = executar([py, "03_baseline_sarimax.py"])
        # 3. Avalia LightGBM
        res_lgbm = executar([py, "04_treino_walkforward.py"])

        ds = cfg.carregar_features()
        meta = pd.read_json(cfg.MODEL_META_PATH) if cfg.MODEL_META_PATH.exists() else None

        import json
        meta_dict = json.loads(cfg.MODEL_META_PATH.read_text())

        for cid in CIDADES_TESTE:
            dados_cid = meta_dict.get("cidades", {}).get(cid, {})
            rmse_lgbm = dados_cid.get("holdout", {}).get("rmse")
            rmse_persist = dados_cid.get("holdout", {}).get("rmse_persistencia")
            cv_rmse = dados_cid.get("cv", {}).get("rmse_medio")

            linhas.append({
                "cidade": cid,
                "horizonte_dias": h,
                "cv_rmse_lgbm": round(cv_rmse, 4) if cv_rmse else None,
                "holdout_rmse_lgbm": round(rmse_lgbm, 4) if rmse_lgbm else None,
                "holdout_rmse_persist": round(rmse_persist, 4) if rmse_persist else None,
                "ganho_vs_persist_pct": round((1.0 - (rmse_lgbm / rmse_persist)) * 100, 2) if (rmse_lgbm and rmse_persist) else None,
            })

    # Restaura o horizonte padrão h=1
    log.info("Restaurando dataset para horizonte padrão h=1...")
    executar([py, "02_engenharia_features.py", "--cidade", "TODAS", "--horizonte", "1"])
    executar([py, "04_treino_walkforward.py", "--refit-full"])
    executar([py, "05_explicabilidade_shap.py"])

    df_bench = pd.DataFrame(linhas)
    print("\n================== BENCHMARK MULTI-HORIZONTE (1, 3 e 7 Dias) ==================")
    print(df_bench.to_string(index=False))
    print("===============================================================================\n")


if __name__ == "__main__":
    main()

