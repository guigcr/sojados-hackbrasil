from __future__ import annotations

import pandas as pd
import pytest

from modelos.mercado.trading.engine import BacktestConfig, ContractSpec, run_backtest
from modelos.mercado.trading.strategies import mean_reversion_signals, trend_signals


def _bars(rows):
    return pd.DataFrame(rows, columns=["date", "contract", "open", "high", "low", "close", "volume"])


def test_signal_is_filled_only_at_next_session_open_and_pnl_is_contract_based():
    bars = _bars([
        ("2026-01-02", "ZSH27", 100, 101, 99, 100, 1000),
        ("2026-01-05", "ZSH27", 101, 103, 100, 102, 1100),
        ("2026-01-06", "ZSH27", 103, 105, 102, 104, 1200),
        ("2026-01-07", "ZSH27", 102, 103, 100, 101, 1300),
    ])
    signals = pd.DataFrame([
        ("2026-01-02", "ZSH27", 1),
        ("2026-01-05", "ZSH27", 1),
        ("2026-01-06", "ZSH27", 0),
    ], columns=["date", "contract", "target"])
    out = run_backtest(
        bars, signals,
        spec=ContractSpec(commission_per_contract_side_usd=1.0, slippage_ticks_per_side=1.0),
        config=BacktestConfig(starting_capital_usd=10_000, liquidate_at_end=False),
    )
    fills = out["fills"]
    assert fills.iloc[0]["date"] == "2026-01-05"  # not the signal date
    assert fills.iloc[0]["reference_price"] == 101
    # Long: 1 cent/bu intraday on Jan 5 + overnight and intraday on Jan 6;
    # exit at Jan 7 open includes the overnight gap from Jan 6 close.
    assert out["daily"].loc[1, "intraday_pnl_usd"] == 50
    assert out["daily"].loc[2, "overnight_pnl_usd"] == 50
    assert out["daily"].loc[2, "intraday_pnl_usd"] == 50
    assert out["daily"].loc[3, "overnight_pnl_usd"] == -100
    assert len(fills) == 2
    assert out["metrics"]["total_costs_usd"] == pytest.approx(27.0)


def test_roll_closes_old_contract_and_opens_new_contract_at_next_open():
    bars = _bars([
        ("2026-02-02", "ZSH27", 100, 101, 99, 100, 1000),
        ("2026-02-03", "ZSH27", 101, 103, 100, 102, 1100),
        ("2026-02-03", "ZSK27", 109, 111, 108, 110, 900),
        ("2026-02-04", "ZSH27", 103, 104, 102, 103, 1000),
        ("2026-02-04", "ZSK27", 110, 112, 109, 111, 1000),
        ("2026-02-05", "ZSK27", 111, 112, 110, 111, 1200),
    ])
    signals = pd.DataFrame([
        ("2026-02-02", "ZSH27", 1),
        ("2026-02-03", "ZSK27", 1),
    ], columns=["date", "contract", "target"])
    out = run_backtest(bars, signals, config=BacktestConfig(liquidate_at_end=False))
    roll_fills = out["fills"].loc[out["fills"]["date"] == "2026-02-04"]
    assert list(roll_fills["action"]) == ["CLOSE", "OPEN"]
    assert list(roll_fills["contract"]) == ["ZSH27", "ZSK27"]
    assert out["daily"].loc[2, "overnight_pnl_usd"] == 50
    assert out["daily"].loc[2, "intraday_pnl_usd"] == 50


def test_missing_execution_bar_fails_loudly_instead_of_fabricating_fill():
    bars = _bars([
        ("2026-03-02", "ZSH27", 100, 101, 99, 100, 1000),
        ("2026-03-03", "ZSK27", 101, 103, 100, 102, 1000),
    ])
    signals = pd.DataFrame([("2026-03-02", "ZSH27", 1)], columns=["date", "contract", "target"])
    with pytest.raises(ValueError, match="Barra ausente"):
        run_backtest(bars, signals)


def test_invalid_duplicate_bars_and_invalid_targets_are_rejected():
    bars = _bars([
        ("2026-04-01", "ZSH27", 100, 101, 99, 100, 1000),
        ("2026-04-01", "ZSH27", 100, 101, 99, 100, 1000),
        ("2026-04-02", "ZSH27", 101, 102, 100, 101, 1000),
    ])
    signals = pd.DataFrame([("2026-04-01", "ZSH27", 1)], columns=["date", "contract", "target"])
    with pytest.raises(ValueError, match="mais de uma barra"):
        run_backtest(bars, signals)

    bars = bars.drop_duplicates(["date", "contract"])
    signals.loc[0, "target"] = 2
    with pytest.raises(ValueError, match="target deve ser"):
        run_backtest(bars, signals)


def test_end_of_test_liquidation_records_close_fill_and_cost():
    bars = _bars([
        ("2026-05-04", "ZSH27", 100, 101, 99, 100, 1000),
        ("2026-05-05", "ZSH27", 100, 102, 99, 102, 1000),
    ])
    signals = pd.DataFrame([("2026-05-04", "ZSH27", 1)], columns=["date", "contract", "target"])
    out = run_backtest(
        bars, signals,
        spec=ContractSpec(commission_per_contract_side_usd=2.0),
        config=BacktestConfig(liquidate_at_end=True),
    )
    assert list(out["fills"]["action"]) == ["OPEN", "CLOSE"]
    assert out["fills"].iloc[-1]["reason"] == "end_of_test"
    assert out["daily"].iloc[-1]["position"] == 0
    assert out["metrics"]["total_costs_usd"] == 4.0


def test_strategy_signals_are_chronological_and_use_next_open_execution_contract():
    dates = pd.bdate_range("2025-01-01", periods=240)
    close = pd.Series(range(100, 340), dtype=float)
    front = pd.DataFrame({
        "date": dates,
        "contract": ["ZSH27"] * len(dates),
        "close": close,
        "ret": close.pct_change(),
    })
    trend = trend_signals(front, short_window=10, long_window=30)
    mean_rev = mean_reversion_signals(front, window=20, entry_z=1.5)
    assert not trend.empty
    assert trend["date"].is_monotonic_increasing
    assert trend["target"].isin([-1, 0, 1]).all()
    assert mean_rev["target"].isin([-1, 0, 1]).all()


def test_mirror_market_adapter_filters_soybeans_and_normalizes_contract_bars():
    from modelos.mercado.trading.data_adapter import load_mirror_market_bars

    root = __import__("pathlib").Path(__file__).resolve().parents[2]
    path = root / "estratégias" / "Mirror-Market" / "data" / "history" / "contract_bars.csv"
    if not path.exists():
        pytest.skip("Base histórica Mirror Market não está presente neste checkout.")
    bars = load_mirror_market_bars(path)
    assert not bars.empty
    assert set(["date", "contract", "open", "high", "low", "close", "volume"]).issubset(bars.columns)
    assert bars["contract"].str.startswith("ZS").all()
    assert bars["close"].notna().all()


def test_logistic_signals_use_out_of_sample_predictions_and_valid_sides():
    from modelos.mercado.trading.strategies import logistic_signals

    dates = pd.bdate_range("2024-01-02", periods=320)
    returns = pd.Series([0.001 + (0.006 if i % 7 < 4 else -0.004) for i in range(320)])
    close = 1000 * (1 + returns).cumprod()
    front = pd.DataFrame({
        "date": dates, "contract": "ZSH27", "close": close,
        "open": close * (1 - 0.001), "high": close * 1.002,
        "low": close * 0.998, "ret": returns,
    })
    signals = logistic_signals(front, threshold=0.55, min_train=60, step=20)
    assert not signals.empty
    assert signals["target"].isin([-1, 0, 1]).all()
    assert signals["p_up"].between(0, 1).all()
    assert signals["date"].is_monotonic_increasing


def test_continuous_series_handles_sessions_with_no_reported_volume_without_futurewarning():
    from modelos.mercado.cbot_data import serie_continua

    bars = pd.DataFrame([
        ("2026-06-01", "ZSH27", 100, 101, 99, 100, float("nan")),
        ("2026-06-02", "ZSH27", 101, 102, 100, 101, float("nan")),
    ], columns=["date", "contract", "open", "high", "low", "close", "volume"])
    import warnings
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        front = serie_continua(bars)
    assert len(front) == 2
    assert front["contract"].eq("ZSH27").all()
    assert not [w for w in recorded if "idxmax" in str(w.message)]


def test_engine_rejects_inconsistent_ohlc():
    bars = _bars([
        ("2026-07-01", "ZSH27", 100, 99, 98, 100, 1000),
        ("2026-07-02", "ZSH27", 101, 102, 100, 101, 1000),
    ])
    signals = pd.DataFrame([("2026-07-01", "ZSH27", 1)], columns=["date", "contract", "target"])
    with pytest.raises(ValueError, match="OHLC inconsistentes"):
        run_backtest(bars, signals)
