"""Estratégias de referência que geram sinais após o fechamento da sessão."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _validate_front(front: pd.DataFrame) -> pd.DataFrame:
    required = {"date", "contract", "close", "ret"}
    missing = required.difference(front.columns)
    if missing:
        raise ValueError("Série contínua sem colunas: " + ", ".join(sorted(missing)))
    data = front.copy().sort_values("date").reset_index(drop=True)
    data["date"] = pd.to_datetime(data["date"], errors="raise").dt.tz_localize(None)
    data["ret"] = pd.to_numeric(data["ret"], errors="coerce")
    if (data["ret"].dropna() <= -1).any():
        raise ValueError("Retorno da série contém valor menor ou igual a -100%.")
    # Reconstrói um índice de retorno usando o retorno calculado dentro do mesmo contrato.
    # Não usa o nível de preço cru, que pode saltar quando o contrato da frente muda.
    data["return_index"] = 100.0 * np.exp(np.log1p(data["ret"].fillna(0.0)).cumsum())
    return data


def trend_signals(front: pd.DataFrame, short_window: int = 50,
                  long_window: int = 200) -> pd.DataFrame:
    """Sinal de tendência SMA curta/longa no índice de retornos sem salto de rolagem."""
    if short_window < 2 or long_window <= short_window:
        raise ValueError("Use long_window > short_window >= 2.")
    data = _validate_front(front)
    short = data["return_index"].rolling(short_window, min_periods=short_window).mean()
    long = data["return_index"].rolling(long_window, min_periods=long_window).mean()
    valid = short.notna() & long.notna()
    target = np.where(short > long, 1, np.where(short < long, -1, 0))
    return pd.DataFrame({"date": data.loc[valid, "date"],
                         "contract": data.loc[valid, "contract"],
                         "target": target[valid].astype(int)})


def mean_reversion_signals(front: pd.DataFrame, window: int = 20,
                           entry_z: float = 2.0) -> pd.DataFrame:
    """Sinal contrarian: compra abaixo de -entry_z, vende acima de +entry_z; fora disso fica flat."""
    if window < 2 or entry_z <= 0:
        raise ValueError("window precisa ser >= 2 e entry_z precisa ser positivo.")
    data = _validate_front(front)
    mean = data["return_index"].rolling(window, min_periods=window).mean()
    std = data["return_index"].rolling(window, min_periods=window).std(ddof=1)
    z = (data["return_index"] - mean) / std.replace(0, np.nan)
    valid = z.notna()
    target = np.where(z <= -entry_z, 1, np.where(z >= entry_z, -1, 0))
    return pd.DataFrame({"date": data.loc[valid, "date"],
                         "contract": data.loc[valid, "contract"],
                         "target": target[valid].astype(int)})


def logistic_signals(front: pd.DataFrame, *, threshold: float = 0.55,
                     min_train: int = 126, step: int = 21, C: float = 0.1,
                     window: int | None = None) -> pd.DataFrame:
    """Converte a regressão logística walk-forward existente em sinais de trading.

    As probabilidades históricas são fora da amostra. A probabilidade da última
    sessão é recalculada com todos os rótulos que já estavam conhecidos no
    fechamento dessa sessão. A execução continua sendo na próxima abertura.
    """
    if not 0.5 < threshold < 1.0:
        raise ValueError("threshold precisa estar entre 0,5 e 1,0.")
    if min_train < 50 or step < 1 or C <= 0:
        raise ValueError("min_train >= 50, step >= 1 e C > 0 são necessários.")

    try:
        from ..quant_zs import make_features, make_target, novo_modelo, walk_forward
    except ImportError:  # execução do módulo como script legado
        from quant_zs import make_features, make_target, novo_modelo, walk_forward

    data = _validate_front(front)
    # quant_zs espera o retorno e os OHLC do contrato-front por sessão.
    feature_frame = data.copy()
    features = make_features(feature_frame)
    target = make_target(feature_frame)
    probabilities = walk_forward(features, target, min_train=min_train, step=step,
                                 janela=window, C=C)

    # Modelo atualizado no último fechamento: labels até t-1 já são conhecidos em t.
    valid_features = features.notna().all(axis=1)
    train_mask = valid_features & target.notna()
    if valid_features.iloc[-1] and int(train_mask.sum()) >= min_train and target[train_mask].nunique() == 2:
        model = novo_modelo(C).fit(features.loc[train_mask], target.loc[train_mask])
        probabilities.iloc[-1] = float(model.predict_proba(features.iloc[[-1]])[0, 1])

    valid = probabilities.notna() & data["contract"].notna()
    p = probabilities.loc[valid]
    target_side = np.where(p > threshold, 1, np.where(p < 1 - threshold, -1, 0))
    return pd.DataFrame({
        "date": data.loc[valid, "date"].to_numpy(),
        "contract": data.loc[valid, "contract"].to_numpy(),
        "target": target_side.astype(int),
        "p_up": p.to_numpy(dtype=float),
    })
