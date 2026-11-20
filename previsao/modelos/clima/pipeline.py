"""Pipeline Orchestrator — Executa os módulos 01 a 06 para todas as 9 cidades-polo.

Uso:
    python pipeline.py --horizonte 1 --refit-full
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys

import config as cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("orchestrator")


def executar(cmd: list[str]) -> None:
    """Executa um passo do pipeline exibindo a saída em tempo real."""
    log.info("Executando: %s", " ".join(cmd))
    res = subprocess.run(cmd, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Erro ao executar {' '.join(cmd)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cidade", default="TODAS", choices=["TODAS", *cfg.CIDADES_NOMES])
    parser.add_argument("--horizonte", type=int, default=cfg.HORIZONTE_PADRAO, help="Lead time em dias (>=1).")
    parser.add_argument("--pular-extracao", action="store_true", help="Pula o download se dados_brutos já existir.")
    parser.add_argument("--refit-full", action="store_true", help="Salva modelos finais 2010-2026 para produção.")
    args = parser.parse_args()

    py = sys.executable
    if not args.pular_extracao:
        executar([py, "01_extracao_dados.py"])
    executar([py, "02_engenharia_features.py", "--cidade", args.cidade, "--horizonte", str(args.horizonte)])
    executar([py, "03_baseline_sarimax.py", "--cidade", args.cidade])
    cmd_lgbm = [py, "04_treino_walkforward.py", "--cidade", args.cidade]
    if args.refit_full:
        cmd_lgbm.append("--refit-full")
    executar(cmd_lgbm)
    executar([py, "05_explicabilidade_shap.py", "--cidade", args.cidade])
    executar([py, "06_inferencia.py", "--cidade", args.cidade])


if __name__ == "__main__":
    main()
