"""Margin model: the milk-feed ratio and a first-order driver attribution.

The headline question is not just *did the margin move* but *why*: was it milk-led
or feed-led? The attribution below is a genuine first-order log decomposition,
and it reports the residual so the approximation is never hidden.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from . import indicators as ind


def feed_cost_index(feed: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    """Weighted feed-cost basket, rebased to 100 (unit-free cost index)."""
    cols = [c for c in weights if c in feed.columns]
    w = pd.Series({c: weights[c] for c in cols}); w = w / w.sum()
    idx = ind.index_to_base(feed[cols], 100.0)
    return (idx * w).sum(axis=1)


def milk_feed_ratio(milk_price: pd.Series, feed_index: pd.Series) -> pd.Series:
    """Milk (rebased) / feed-cost index. Higher = margins richer for producers.
    Simplified proxy of the USDA milk-feed price ratio."""
    return ind.index_to_base(milk_price, 100.0) / feed_index


def driver_attribution(milk_price: pd.Series, feed: pd.DataFrame,
                       weights: dict[str, float], window: int) -> dict:
    """Decompose the margin-ratio change over `window` into milk and feed drivers.

    First-order log decomposition:
        d ln(ratio) = d ln(milk) - d ln(feed_index)
        d ln(feed_index) ~= sum_i  share_i * d ln(feed_i)
    where share_i is each component's average value-share in the basket over the
    window. Contributions are returned in percentage points; `residual` captures
    the (small) error from the first-order approximation and from share drift.
    """
    cols = [c for c in weights if c in feed.columns]
    w = pd.Series({c: weights[c] for c in cols}); w = w / w.sum()
    idx = ind.index_to_base(feed[cols], 100.0)
    feed_index = (idx * w).sum(axis=1)
    milk_idx = ind.index_to_base(milk_price, 100.0)
    ratio = milk_idx / feed_index

    def dln(s):  # log change over the window
        s = s.dropna()
        return float(np.log(s.iloc[-1] / s.iloc[-1 - window]))

    total = dln(ratio)
    milk_c = dln(milk_idx)

    # average value-share of each feed component over the window
    share = (idx * w)
    share = share.div(feed_index, axis=0)
    share_avg = share.iloc[-window - 1:].mean()

    feed_contrib = {}
    for c in cols:
        feed_contrib[c] = -float(share_avg[c]) * dln(idx[c])   # negative: feed up hurts margin

    explained = milk_c + sum(feed_contrib.values())
    return {
        "window": window,
        "ratio_change_pct": float(np.expm1(total) * 100),
        "milk_contrib_pct": float(milk_c * 100),
        "feed_contrib_pct": {c: v * 100 for c, v in feed_contrib.items()},
        "feed_total_pct": float(sum(feed_contrib.values()) * 100),
        "residual_pct": float((total - explained) * 100),
        "read": "milk-led" if abs(milk_c) >= abs(sum(feed_contrib.values())) else "feed-led",
    }
