"""Write the daily dairy margin note: a desk-style brief, plain English, that
answers the five questions a trader asks each morning.
"""
from __future__ import annotations
import datetime as dt
import pandas as pd


def _pct(x): return "n/a" if pd.isna(x) else f"{x*100:+.1f}%"


def build_note(asof: dt.date, m: dict, attribution: dict, regimes: list[str],
               action: dict) -> str:
    L = []
    L.append(f"# Daily Dairy Margin Note: {asof:%d %b %Y}")
    L.append("")
    L.append(f"**Regime:** {' + '.join(regimes)}  |  **Action flag:** {action['flag']}")
    L.append("")

    # 1. market read (margin vs history)
    if "Margin Squeezed" in regimes:
        margin_word = "squeezed versus the 1-year range"
    elif "Margin Rich" in regimes:
        margin_word = "rich versus the 1-year range"
    else:
        margin_word = "within its normal 1-year range"
    L.append(f"**Market read.** Dairy margin conditions look {margin_word}. "
             f"The milk-feed ratio sits at a {m['ratio_z']:+.1f} rolling z-score, "
             f"{attribution['read']} over the last {attribution['window']} weeks.")
    L.append("")

    # 2/3. what changed (driver attribution + unusual?)
    fc = attribution["feed_contrib_pct"]
    feed_str = ", ".join(f"{k} {v:+.1f}pp" for k, v in fc.items())
    L.append(f"**What changed.** Margin ratio moved {attribution['ratio_change_pct']:+.1f}% "
             f"over {attribution['window']} weeks. Milk contributed "
             f"{attribution['milk_contrib_pct']:+.1f}pp; feed contributed "
             f"{attribution['feed_total_pct']:+.1f}pp ({feed_str}); "
             f"residual {attribution['residual_pct']:+.1f}pp. "
             f"Net read: the move is **{attribution['read']}**.")
    L.append("")

    # 4. risk read (vol regime)
    vol_line = ("20-week realised volatility is above its longer average, so the "
                "move is becoming less stable."
                if "High Volatility" in regimes else
                "Realised volatility is contained; the move looks orderly for now.")
    L.append(f"**Risk read.** {vol_line} "
             f"Milk and feed correlation is {m['milk_feed_corr']:+.2f} "
             f"({'low, so margin compression is not naturally offset' if m['milk_feed_corr'] < 0.3 else 'meaningful, partly cushioning the margin'}).")
    L.append("")

    # 5. watchpoints + action
    L.append("**Desk watchpoints.** USDA milk production and cold-storage updates, "
             "CME dairy settlements, corn and soybean-meal moves, export-demand "
             "commentary, and weather impact on feed costs.")
    L.append("")
    L.append(f"**Action flag: {action['flag']}.** {action['reason']}")
    L.append("")
    L.append("---")
    L.append("_Decision-support and monitoring only, not a trading strategy or a "
             "buy/sell call. Margin proxy = milk (rebased) / weighted feed-cost "
             "index, a simplified USDA milk-feed price ratio. Feed/macro are live "
             "from Yahoo Finance; milk is the supplied USDA file. Sample mode uses "
             "synthetic data for demonstration only._")
    return "\n".join(L)
