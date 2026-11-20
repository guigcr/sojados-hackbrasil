"""Indicators: price and risk metrics. Plain pandas, one job each, all testable.

Everything runs on the weekly-aligned frame produced by fetch_data, so windows
are expressed in weeks and volatility is annualised with sqrt(52).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import config


def pct_returns(prices): return prices.pct_change()
def log_returns(prices): return np.log(prices / prices.shift(1))


def rolling_vol(returns: pd.Series, window: int, annualise: bool = True) -> pd.Series:
    vol = returns.rolling(window).std()
    return vol * np.sqrt(config.PERIODS_PER_YEAR) if annualise else vol


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window).mean()


def rolling_zscore(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window).mean()
    std = series.rolling(window).std()
    return (series - mean) / std


def rolling_corr(a: pd.Series, b: pd.Series, window: int) -> pd.Series:
    return a.rolling(window).corr(b)


def window_return(series: pd.Series, window: int) -> float:
    """Simple return over the last `window` periods."""
    if len(series.dropna()) <= window:
        return np.nan
    s = series.dropna()
    return float(s.iloc[-1] / s.iloc[-1 - window] - 1)


def max_drawdown(series: pd.Series, window: int) -> float:
    """Max peak-to-trough drawdown over the last `window` periods."""
    s = series.dropna().iloc[-window:]
    if s.empty:
        return np.nan
    running_max = s.cummax()
    dd = s / running_max - 1.0
    return float(dd.min())


def index_to_base(prices, base: float = 100.0):
    if isinstance(prices, pd.DataFrame):
        first = prices.apply(lambda c: c.loc[c.first_valid_index()])
    else:
        first = prices.loc[prices.first_valid_index()]
    return prices / first * base
