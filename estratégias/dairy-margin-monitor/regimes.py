"""Regimes and action flags.

Two layers of judgement, both rule-based and both transparent:
  * classify_regime: which descriptive states are active (Squeezed, Feed Shock, ...)
  * action_flag: a conservative trader-assistant verdict (No Trade / Watch /
    Investigate / Hedge Review). Never a buy/sell call.

All thresholds come from config so a trader can challenge or retune them.
"""
from __future__ import annotations
import config


def classify_regime(m: dict) -> list[str]:
    """Return the list of active regime labels given the latest metrics dict."""
    labels = []
    if m["ratio_z"] <= config.RATIO_Z_SQUEEZE:
        labels.append("Margin Squeezed")
    if m["ratio_z"] >= config.RATIO_Z_RICH:
        labels.append("Margin Rich")
    if m["feed_ret_4w"] >= config.FEED_SHOCK_4W_RET:
        labels.append("Feed Shock")
    if abs(m["milk_ret_4w"]) >= config.MILK_MOMENTUM_4W_RET:
        labels.append("Milk Momentum")
    if m["vol_short"] and m["vol_med"] and m["vol_short"] / m["vol_med"] >= config.HIGHVOL_RATIO:
        labels.append("High Volatility")
    if not labels:
        labels.append("Normal")
    elif len(labels) == 1 and labels[0] not in ("Margin Squeezed", "Margin Rich"):
        labels.append("Watchlist Only")
    return labels


def action_flag(regimes: list[str], m: dict) -> dict:
    """Conservative verdict from how many independent signals line up.

      No Trade       nothing unusual
      Watch          one metric abnormal
      Investigate    multiple signals aligned
      Hedge Review   margin risk has materially changed
    """
    squeezed_or_rich = ("Margin Squeezed" in regimes) or ("Margin Rich" in regimes)
    feed_shock = "Feed Shock" in regimes
    high_vol = "High Volatility" in regimes
    momentum = "Milk Momentum" in regimes
    n = sum([squeezed_or_rich, feed_shock, high_vol, momentum])

    if squeezed_or_rich and (feed_shock or high_vol):
        flag = "Hedge Review"
        why = ("Margin is at an extreme and conditions are unstable "
               "(feed shock or rising volatility); this may warrant review of "
               "downside protection or spread exposure.")
    elif n >= 2:
        flag = "Investigate"
        why = "Multiple signals are aligned; worth a closer look before the move extends."
    elif n == 1:
        flag = "Watch"
        why = "One metric is abnormal; monitor for confirmation."
    else:
        flag = "No Trade"
        why = "Nothing unusual; conditions are within normal ranges."
    return {"flag": flag, "reason": why}
