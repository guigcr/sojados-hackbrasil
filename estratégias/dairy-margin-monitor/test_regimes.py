import pytest
from src import regimes as rg

def base(**kw):
    m = {"ratio_z":0.0,"feed_ret_4w":0.0,"milk_ret_4w":0.0,
         "vol_short":0.1,"vol_med":0.1,"milk_feed_corr":0.2}
    m.update(kw); return m

def test_normal():
    assert rg.classify_regime(base()) == ["Normal"]

def test_squeezed_plus_feed_shock_triggers_hedge_review():
    m = base(ratio_z=-1.8, feed_ret_4w=0.05)
    regs = rg.classify_regime(m)
    assert "Margin Squeezed" in regs and "Feed Shock" in regs
    assert rg.action_flag(regs, m)["flag"] == "Hedge Review"

def test_single_signal_is_watch():
    m = base(feed_ret_4w=0.05)
    regs = rg.classify_regime(m)
    assert rg.action_flag(regs, m)["flag"] == "Watch"

def test_high_vol_detected():
    m = base(vol_short=0.2, vol_med=0.1)
    assert "High Volatility" in rg.classify_regime(m)
