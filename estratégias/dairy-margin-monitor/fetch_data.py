"""Data: live (Yahoo Finance) or bundled sample, resampled to a weekly grid.

Milk data (USDA) is weekly/monthly while feed trades daily, so we align
everything to weekly (Friday) before computing anything. That keeps volatility,
z-scores, and correlations honest rather than distorted by forward-filled milk.
"""
from __future__ import annotations
import os
import pandas as pd
import config

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data")


def _weekly(df: pd.DataFrame) -> pd.DataFrame:
    return df.resample(config.RESAMPLE).last()


def load_sample():
    feed = pd.read_csv(os.path.join(DATA_DIR, "sample_feed.csv"),
                       parse_dates=["date"], index_col="date")
    milk = pd.read_csv(os.path.join(DATA_DIR, "sample_usda_milk_prices.csv"),
                       parse_dates=["date"], index_col="date")
    return _weekly(feed), _weekly(milk)


def fetch_live(start="2022-06-01", end=None):
    import yfinance as yf
    symbols = {**config.FEED_TICKERS, **config.MACRO_TICKERS}
    raw = yf.download(list(symbols), start=start, end=end,
                      auto_adjust=True, progress=False)["Close"]
    raw = raw.rename(columns=symbols).sort_index()
    raw.index.name = "date"
    return _weekly(raw.ffill().dropna(how="any"))


def load_milk_csv(path: str):
    milk = pd.read_csv(path, parse_dates=["date"], index_col="date").sort_index()
    return _weekly(milk)


def get_dataset(use_sample=True, milk_csv=None):
    if use_sample:
        return load_sample()
    feed = fetch_live()
    if not milk_csv:
        raise ValueError("Live mode needs --milk-csv pointing at a USDA milk file.")
    milk = load_milk_csv(milk_csv).reindex(feed.index).ffill()
    return feed, milk
