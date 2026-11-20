import numpy as np
import pandas as pd
import pytest

from sojarag.model import evaluate, prepare_prices, run, walk_forward


def sample(count=50, constant=False):
    dates = pd.date_range("2020-01-01", periods=count, tz="UTC")
    return pd.DataFrame(
        {
            "decision_at": dates,
            "execution_at": dates + pd.Timedelta(hours=1),
            "exit_at": dates + pd.Timedelta(hours=2),
            "entry_price": 100.0,
            "exit_price": 101.0 if constant else np.where(np.arange(count) % 2, 101.0, 99.0),
            "known": np.sin(np.arange(count)),
        }
    )


def test_prices_and_walk_forward(tmp_path):
    path = tmp_path / "prices.csv"
    sample().to_csv(path, index=False)
    frame = prepare_prices(path)
    predictions = walk_forward(frame, ["known"], min_train=10, step=5)
    assert predictions.notna().sum() > 0
    result = evaluate(frame, ["known"], min_train=10, step=5, cost_bps=10)
    assert result["n"] > 0 and result["cost_bps_per_side"] == 10
    out = tmp_path / "report.json"
    assert run(path, ["known"], out, min_train=10)["n"] > 0 and out.exists()
    frame["known"] = np.nan
    with pytest.raises(ValueError):
        evaluate(frame, ["known"], min_train=10)
    with pytest.raises(ValueError):
        evaluate(frame, ["known"], cost_bps=-1)
    with pytest.raises(ValueError):
        walk_forward(frame, ["known"], step=0)


def test_single_class_and_purge(tmp_path):
    path = tmp_path / "prices.csv"
    sample(constant=True).to_csv(path, index=False)
    frame = prepare_prices(path)
    assert walk_forward(frame, ["known"], min_train=10).dropna().eq(1).all()
    frame["exit_at"] = frame["decision_at"] + pd.Timedelta(days=1000)
    with pytest.raises(ValueError):
        evaluate(frame, ["known"], min_train=10)


@pytest.mark.parametrize("change", ["missing", "timezone", "duplicate", "prices", "ordering"])
def test_price_validation(tmp_path, change):
    data = sample()
    if change == "missing":
        data = data.drop(columns="exit_price")
    elif change == "timezone":
        data["decision_at"] = data["decision_at"].dt.tz_localize(None)
    elif change == "duplicate":
        data.loc[1, "decision_at"] = data.loc[0, "decision_at"]
    elif change == "prices":
        data.loc[0, "entry_price"] = 0
    else:
        data["execution_at"] = data["decision_at"]
    path = tmp_path / "bad.csv"
    data.to_csv(path, index=False)
    with pytest.raises(ValueError):
        prepare_prices(path)


def test_forbidden_features_and_overlapping_capital(tmp_path):
    path = tmp_path / "prices.csv"
    sample().to_csv(path, index=False)
    frame = prepare_prices(path)
    with pytest.raises(ValueError, match="cannot"):
        evaluate(frame, ["return"], min_train=10)
    frame["exit_at"] = frame["decision_at"] + pd.Timedelta(days=3)
    with pytest.raises(ValueError, match="Overlapping"):
        evaluate(frame, ["known"], min_train=10)


def test_news_alignment_uses_only_signals_available_at_decision(settings, tmp_path):
    from sojarag.config import THEMES
    from sojarag.db import Signal, engine, new_run, transaction
    from sojarag.model import attach_news_features

    db = engine(settings)
    data = sample()
    theme = next(iter(THEMES))
    with transaction(db) as session:
        recorded = new_run(session, "signals", settings)
        recorded.status = "completed"
        run_id = recorded.id
        session.add(
            Signal(
                run_id=run_id,
                as_of=data["decision_at"].iloc[10].timestamp(),
                theme=theme,
                direction=1,
                confidence=0.8,
                summary="test",
                evidence=[],
                model="fixture",
                request_hash="fixture",
            )
        )
    extended, names = attach_news_features(data, settings, run_id)
    assert extended[names[0]].iloc[9] == 0
    assert extended[names[0]].iloc[10] == 0.8
    assert extended[names[0]].iloc[16] == 0
    with pytest.raises(ValueError):
        attach_news_features(data, settings, "missing")
    path = tmp_path / "prices.csv"
    data.to_csv(path, index=False)
    report = run(
        path, ["known"], tmp_path / "result.json", min_train=10, news_run=run_id, settings=settings
    )
    assert report["baseline"]["n"] == report["baseline_news"]["n"]
    db.dispose()
