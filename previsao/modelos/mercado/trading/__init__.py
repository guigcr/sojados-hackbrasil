"""Motor de pesquisa e backtesting de futuros agrícolas.

O pacote usa sinais calculados após o fechamento e executa ordens na próxima
abertura disponível. Não envia ordens a corretoras.
"""

from .engine import BacktestConfig, ContractSpec, run_backtest
from .strategies import logistic_signals, mean_reversion_signals, trend_signals

__all__ = [
    "BacktestConfig",
    "ContractSpec",
    "run_backtest",
    "mean_reversion_signals",
    "logistic_signals",
    "trend_signals",
]
