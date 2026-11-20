#!/usr/bin/env python3
"""Dairy Margin & Hedge Signal Monitor: run end to end.

    python -m src.cli --sample
    python -m src.cli --live --milk-csv data/usda_milk.csv
"""
from __future__ import annotations
import argparse, datetime as dt, os
import pandas as pd

import config
from src import fetch_data, indicators as ind, margin_model as mm, regimes as rg, note_writer


def compute_metrics(feed, milk):
    feed_idx = mm.feed_cost_index(feed, config.FEED_WEIGHTS)
    milk_p = milk[config.MILK_PRICE_COL]
    ratio = mm.milk_feed_ratio(milk_p, feed_idx).dropna()
    ratio_z = ind.rolling_zscore(ratio, config.W_LONG)

    milk_ret = ind.pct_returns(milk_p)
    feed_ret = ind.pct_returns(feed_idx)
    m = {
        "ratio": ratio, "ratio_z_series": ratio_z,
        "ratio_z": float(ratio_z.iloc[-1]),
        "milk_ret_4w": ind.window_return(milk_p, config.W_SHORT),
        "feed_ret_4w": ind.window_return(feed_idx, config.W_SHORT),
        "vol_short": float(ind.rolling_vol(milk_ret, config.W_SHORT).iloc[-1]),
        "vol_med": float(ind.rolling_vol(milk_ret, config.W_MED).iloc[-1]),
        "milk_feed_corr": float(ind.rolling_corr(milk_ret, feed_ret, config.W_MED).iloc[-1]),
        "drawdown_12w": ind.max_drawdown(milk_p, config.W_MED),
    }
    return m, ratio, feed_idx


def charts(milk_p, ratio, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(out, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ratio.plot(ax=ax, lw=1.3, label="milk-feed ratio")
    mn, sd = ratio.rolling(config.W_LONG).mean(), ratio.rolling(config.W_LONG).std()
    (mn + 1.5*sd).plot(ax=ax, ls="--", color="grey", lw=.8, label="+/-1.5 sd")
    (mn - 1.5*sd).plot(ax=ax, ls="--", color="grey", lw=.8)
    ax.set_title("Milk-feed margin ratio with regime bands"); ax.legend(); fig.tight_layout()
    fig.savefig(os.path.join(out, "dashboard_snapshot.png"), dpi=120); plt.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sample", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--milk-csv", default=None)
    p.add_argument("--out", default="outputs")
    a = p.parse_args()

    feed, milk = fetch_data.get_dataset(use_sample=not a.live, milk_csv=a.milk_csv)
    m, ratio, feed_idx = compute_metrics(feed, milk)
    attribution = mm.driver_attribution(milk[config.MILK_PRICE_COL], feed,
                                         config.FEED_WEIGHTS, config.W_SHORT)
    regimes = rg.classify_regime(m)
    action = rg.action_flag(regimes, m)
    asof = ratio.index[-1].date()
    text = note_writer.build_note(asof, m, attribution, regimes, action)

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "latest_market_note.md"), "w") as f:
        f.write(text)
    charts(milk[config.MILK_PRICE_COL], ratio, os.path.join(a.out, "charts"))
    print(text)
    print(f"\n[written] {a.out}/latest_market_note.md and charts/dashboard_snapshot.png")


if __name__ == "__main__":
    main()
