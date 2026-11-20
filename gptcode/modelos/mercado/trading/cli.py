"""CLI para executar um backtest com os contratos CBOT armazenados localmente.

Exemplo:
python -m modelos.mercado.trading.cli --strategy trend --short-window 50 --long-window 200 \
  --commission-per-side 2.50 --slippage-ticks 1 --output saidas/backtest_zs
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from ..cbot_data import carregar_contratos, serie_continua
from .data_adapter import DEFAULT_MIRROR_BARS, load_mirror_market_bars, load_standard_bars
from .engine import BacktestConfig, ContractSpec, run_backtest
from .strategies import logistic_signals, mean_reversion_signals, trend_signals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mirror", "cbot", "csv"], default="mirror",
                        help="Fonte local: barras existentes do Mirror Market (padrão), cache cbot_data ou CSV normalizado.")
    parser.add_argument("--bars-csv", type=Path,
                        help="CSV alternativo. Para source=mirror, usa o layout do Mirror Market; para source=csv, layout normalizado.")
    parser.add_argument("--commodity", default="Soybeans", help="Commodity exata no CSV Mirror Market; padrão Soybeans.")
    parser.add_argument("--strategy", choices=["trend", "mean-reversion", "logistic"], default="trend")
    parser.add_argument("--short-window", type=int, default=50)
    parser.add_argument("--long-window", type=int, default=200)
    parser.add_argument("--mean-window", type=int, default=20)
    parser.add_argument("--entry-z", type=float, default=2.0)
    parser.add_argument("--threshold", type=float, default=0.55, help="Limiar de probabilidade da regressão logística.")
    parser.add_argument("--min-train", type=int, default=126)
    parser.add_argument("--walk-forward-step", type=int, default=21)
    parser.add_argument("--logistic-C", type=float, default=0.1)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--contracts", type=int, default=1)
    parser.add_argument("--commission-per-side", type=float, default=0.0,
                        help="USD por contrato e por lado. Informe a taxa real da sua corretora/bolsa.")
    parser.add_argument("--slippage-ticks", type=float, default=0.0,
                        help="Ticks adversos por lado. Zero é cenário idealizado, não execução realista.")
    parser.add_argument("--margin-per-contract", type=float,
                        help="Margem por contrato em USD; sem valor, margem não será estimada.")
    parser.add_argument("--min-volume", type=float, default=0.0)
    parser.add_argument("--keep-open", action="store_true", help="Não liquidar a posição no último fechamento.")
    parser.add_argument("--output", type=Path, default=Path("saidas/backtest_zs"))
    args = parser.parse_args()

    if args.source == "mirror":
        bars = load_mirror_market_bars(args.bars_csv or DEFAULT_MIRROR_BARS, args.commodity)
    elif args.source == "cbot":
        if args.bars_csv:
            parser.error("Use --source csv para um CSV normalizado; --source cbot usa o cache do cbot_data.")
        bars = carregar_contratos()
    else:
        if not args.bars_csv:
            parser.error("--source csv exige --bars-csv.")
        bars = load_standard_bars(args.bars_csv)
    front = serie_continua(bars, min_volume=args.min_volume)
    if args.strategy == "trend":
        signals = trend_signals(front, args.short_window, args.long_window)
    elif args.strategy == "mean-reversion":
        signals = mean_reversion_signals(front, args.mean_window, args.entry_z)
    else:
        signals = logistic_signals(front, threshold=args.threshold, min_train=args.min_train,
                                   step=args.walk_forward_step, C=args.logistic_C)
    if signals.empty:
        parser.error("Não há sinais: verifique o tamanho do histórico e os parâmetros.")

    spec = ContractSpec(
        usd_per_price_unit=50.0, tick_size=0.25,
        commission_per_contract_side_usd=args.commission_per_side,
        slippage_ticks_per_side=args.slippage_ticks,
        margin_per_contract_usd=args.margin_per_contract,
    )
    config = BacktestConfig(
        starting_capital_usd=args.capital, default_contracts=args.contracts,
        liquidate_at_end=not args.keep_open,
    )
    result = run_backtest(bars, signals, spec=spec, config=config)
    args.output.mkdir(parents=True, exist_ok=True)
    result["daily"].to_csv(args.output / "daily.csv", index=False)
    result["fills"].to_csv(args.output / "fills.csv", index=False)
    signals.to_csv(args.output / "signals.csv", index=False)
    # Benchmark explícito: manter uma posição comprada no contrato-front definido
    # pelo volume no fechamento anterior; o mesmo motor executa a rolagem e cobra
    # exatamente os mesmos custos da estratégia testada.
    benchmark_signals = front[["date", "contract"]].copy()
    benchmark_signals["target"] = 1
    benchmark = run_backtest(bars, benchmark_signals, spec=spec, config=config)
    benchmark["daily"].to_csv(args.output / "benchmark_daily.csv", index=False)
    benchmark["fills"].to_csv(args.output / "benchmark_fills.csv", index=False)

    report = {"metrics": result["metrics"], "strategy_metrics": result["metrics"],
              "long_front_contract_benchmark_metrics": benchmark["metrics"],
              "assumptions": result["assumptions"], "strategy": args.strategy,
              "signal_count": len(signals), "source": args.source,
              "first_bar_date": str(pd.to_datetime(bars["date"]).min().date()),
              "last_bar_date": str(pd.to_datetime(bars["date"]).max().date()),
              "contract_bar_rows": int(len(bars))}
    (args.output / "summary.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Arquivos gravados em: {args.output.resolve()}")


if __name__ == "__main__":
    main()
