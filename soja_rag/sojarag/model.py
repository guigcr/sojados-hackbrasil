import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def prepare_prices(path: Path) -> pd.DataFrame:
    required = {"decision_at", "execution_at", "exit_at", "entry_price", "exit_price"}
    frame = pd.read_csv(path)
    if not required <= set(frame.columns):
        raise ValueError("Price CSV requires " + ", ".join(sorted(required)))
    for name in ("decision_at", "execution_at", "exit_at"):
        values = frame[name].astype(str)
        if not values.str.contains(r"(?:Z|[+-]\d\d:\d\d)$", regex=True).all():
            raise ValueError("Price timestamps require explicit timezones")
        frame[name] = pd.to_datetime(frame[name], utc=True)
    frame = frame.sort_values("decision_at").reset_index(drop=True)
    if frame["decision_at"].duplicated().any():
        raise ValueError("Duplicate decision timestamps")
    if not (
        (frame["execution_at"] > frame["decision_at"]) & (frame["exit_at"] > frame["execution_at"])
    ).all():
        raise ValueError("Require decision < execution < exit")
    for name in ("entry_price", "exit_price"):
        if not (np.isfinite(frame[name]) & frame[name].gt(0)).all():
            raise ValueError("Prices must be finite and positive")
    frame["return"] = frame["exit_price"] / frame["entry_price"] - 1
    frame["target"] = (frame["return"] > 0).astype(int)
    return frame


def walk_forward(
    frame: pd.DataFrame,
    feats: list[str],
    min_train: int = 120,
    step: int = 20,
    embargo_days: int = 1,
    seed: int = 42,
) -> pd.Series:
    if min_train < 2 or step < 1 or embargo_days < 0:
        raise ValueError("Invalid walk-forward configuration")
    predictions = pd.Series(index=frame.index, dtype=float)
    for i in range(min_train, len(frame), step):
        test = frame.iloc[i : i + step]
        cutoff = test["decision_at"].iloc[0] - pd.Timedelta(days=embargo_days)
        train = frame.iloc[:i].loc[frame.iloc[:i]["exit_at"] < cutoff]
        if len(train) < min_train:
            continue
        if train["target"].nunique() == 1:
            learner: Any = DummyClassifier(strategy="prior")
        else:
            learner = make_pipeline(
                StandardScaler(), LogisticRegression(random_state=seed, max_iter=1000)
            )
        learner.fit(train[feats], train["target"])
        distribution = learner.predict_proba(test[feats])
        classes = list(learner.classes_)
        predictions.loc[test.index] = distribution[:, classes.index(1)] if 1 in classes else 0.0
    return predictions


def evaluate(
    frame: pd.DataFrame,
    features: list[str],
    min_train: int = 120,
    step: int = 20,
    embargo_days: int = 1,
    cost_bps: float = 10,
) -> dict[str, Any]:
    forbidden = {"target", "return", "entry_price", "exit_price", "execution_at", "exit_at"}
    if not features or forbidden.intersection(features):
        raise ValueError("Execution values and labels cannot be input features")
    if cost_bps < 0:
        raise ValueError("cost_bps must be nonnegative")
    if not np.isfinite(frame[features].to_numpy(dtype=float)).all():
        raise ValueError("Missing or non-finite features")
    probability = walk_forward(frame, features, min_train, step, embargo_days)
    evaluated = probability.dropna()
    if evaluated.empty:
        raise ValueError("Insufficient eligible training rows after purge and embargo")
    subset = frame.loc[evaluated.index]
    if (
        subset["execution_at"].iloc[1:].reset_index(drop=True)
        < subset["exit_at"].iloc[:-1].reset_index(drop=True)
    ).any():
        raise ValueError("Overlapping trades require an explicit capital-allocation model")
    position = np.where(evaluated > 0.5, 1.0, -1.0)
    # Independent, fully closed trades: charge entry + exit on every position.
    net_returns = position * subset["return"].to_numpy() - 2 * cost_bps / 10000
    equity = np.cumprod(1 + net_returns)
    if np.any(1 + net_returns <= 0):
        raise ValueError("Trade exhausted capital under the specified position sizing")
    peaks = np.maximum.accumulate(np.r_[1.0, equity])[1:]
    return {
        "n": len(evaluated),
        "accuracy": accuracy_score(subset["target"], evaluated > 0.5),
        "brier": brier_score_loss(subset["target"], evaluated),
        "net_return": float(equity[-1] - 1),
        "max_drawdown": float(np.max(1 - equity / peaks)),
        "cost_bps_per_side": cost_bps,
        "limitations": [
            "News incremental value has not been demonstrated.",
            "Input features require independently audited point-in-time provenance.",
            "No hyperparameter search, leverage or intraday execution simulation.",
        ],
    }


def attach_news_features(
    frame: pd.DataFrame, settings: Any, run_id: str
) -> tuple[pd.DataFrame, list[str]]:
    from sqlalchemy import select

    from .config import THEMES
    from .db import Run, Signal, engine, transaction

    db = engine(settings)
    try:
        with transaction(db) as session:
            recorded = session.get(Run, run_id)
            if recorded is None or recorded.kind != "signals" or recorded.status != "completed":
                raise ValueError("Select a completed signals run")
            signals = session.scalars(
                select(Signal).where(Signal.run_id == run_id).order_by(Signal.as_of)
            ).all()
            result = frame.copy()
            names = ["news_" + theme for theme in THEMES]
            for theme, name in zip(THEMES, names, strict=True):
                result[name] = [
                    next(
                        (
                            item.direction * item.confidence
                            for item in reversed(signals)
                            if item.theme == theme
                            and decision.timestamp() - 5 * 86400
                            <= item.as_of
                            <= decision.timestamp()
                        ),
                        0.0,
                    )
                    for decision in result["decision_at"]
                ]
            return result, names
    finally:
        db.dispose()


def run(
    prices: Path,
    features: list[str],
    output: Path,
    min_train: int = 120,
    news_run: str | None = None,
    settings: Any = None,
) -> dict[str, Any]:
    import hashlib
    import importlib.metadata

    from .config import Settings

    frame = prepare_prices(prices)
    result = evaluate(frame, features, min_train=min_train)
    if news_run:
        extended, news = attach_news_features(frame, settings or Settings(), news_run)
        result = {
            "baseline": result,
            "baseline_news": evaluate(extended, features + news, min_train=min_train),
            "news_run": news_run,
            "interpretation": "Descriptive comparison; statistical significance and LLM contamination remain unvalidated.",
        }
    result["manifest"] = {
        "prices_sha256": hashlib.sha256(prices.read_bytes()).hexdigest(),
        "features": features,
        "min_train": min_train,
        "seed": 42,
        "estimator": "standardized regularized logistic regression",
        "versions": {
            name: importlib.metadata.version(name)
            for name in ("sojarag", "numpy", "pandas", "scikit-learn")
        },
    }
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result
