"""Backtest diário de contratos futuros com execução na próxima abertura.

Convenção de preços: ZS é cotado em centavos de USD por bushel. Para ZS,
USD_PER_PRICE_UNIT=50 (US$ por movimento de 1,00 centavo/bu) e tick_size=0,25.

O motor trabalha com contratos individuais, nunca com retornos de uma série
contínua para calcular P&L. Uma série contínua pode ser usada para gerar sinais,
mas a execução e a marcação a mercado usam barras do contrato negociado.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ContractSpec:
    """Especificação econômica do contrato e hipóteses de execução."""

    usd_per_price_unit: float = 50.0
    tick_size: float = 0.25
    commission_per_contract_side_usd: float = 0.0
    slippage_ticks_per_side: float = 0.0
    margin_per_contract_usd: float | None = None

    def __post_init__(self) -> None:
        if self.usd_per_price_unit <= 0:
            raise ValueError("usd_per_price_unit precisa ser positivo.")
        if self.tick_size <= 0:
            raise ValueError("tick_size precisa ser positivo.")
        if self.commission_per_contract_side_usd < 0:
            raise ValueError("Comissão não pode ser negativa.")
        if self.slippage_ticks_per_side < 0:
            raise ValueError("Slippage não pode ser negativo.")
        if self.margin_per_contract_usd is not None and self.margin_per_contract_usd < 0:
            raise ValueError("Margem por contrato não pode ser negativa.")

    @property
    def tick_value_usd(self) -> float:
        return self.usd_per_price_unit * self.tick_size


@dataclass(frozen=True)
class BacktestConfig:
    starting_capital_usd: float = 100_000.0
    default_contracts: int = 1
    liquidate_at_end: bool = True

    def __post_init__(self) -> None:
        if self.starting_capital_usd <= 0:
            raise ValueError("O capital inicial precisa ser positivo.")
        if self.default_contracts < 1:
            raise ValueError("default_contracts precisa ser pelo menos 1.")


def _normalize_bars(bars: pd.DataFrame) -> pd.DataFrame:
    required = {"date", "contract", "open", "close"}
    missing = required.difference(bars.columns)
    if missing:
        raise ValueError("Barras sem colunas obrigatórias: " + ", ".join(sorted(missing)))
    data = bars.copy()
    data["date"] = pd.to_datetime(data["date"], errors="raise").dt.tz_localize(None)
    data["contract"] = data["contract"].astype(str).str.strip()
    if (data["contract"] == "").any():
        raise ValueError("Há barras sem identificação do contrato.")
    for col in ("open", "close"):
        data[col] = pd.to_numeric(data[col], errors="raise")
        if not np.isfinite(data[col]).all() or (data[col] <= 0).any():
            raise ValueError(f"A coluna {col} precisa conter preços finitos e positivos.")
    for col in ("high", "low"):
        if col in data:
            data[col] = pd.to_numeric(data[col], errors="coerce")
    if {"high", "low"}.issubset(data.columns):
        complete_ohlc = data[["open", "high", "low", "close"]].notna().all(axis=1)
        invalid_ohlc = complete_ohlc & (
            data["high"].lt(data["low"])
            | data["high"].lt(data[["open", "close"]].max(axis=1))
            | data["low"].gt(data[["open", "close"]].min(axis=1))
        )
        if invalid_ohlc.any():
            raise ValueError("Barras OHLC inconsistentes: high/low não contêm open e close.")
    if data["date"].isna().any():
        raise ValueError("Todas as barras precisam ter uma data válida.")
    if data.duplicated(["date", "contract"]).any():
        raise ValueError("Existe mais de uma barra para a mesma data e contrato.")
    if "volume" in data:
        data["volume"] = pd.to_numeric(data["volume"], errors="coerce")
        if (data["volume"].dropna() < 0).any():
            raise ValueError("Volume não pode ser negativo.")
    return data.sort_values(["date", "contract"]).reset_index(drop=True)


def _normalize_signals(signals: pd.DataFrame, dates: pd.DatetimeIndex,
                       default_contracts: int) -> pd.DataFrame:
    required = {"date", "target"}
    missing = required.difference(signals.columns)
    if missing:
        raise ValueError("Sinais sem colunas obrigatórias: " + ", ".join(sorted(missing)))
    data = signals.copy()
    data["date"] = pd.to_datetime(data["date"], errors="raise").dt.tz_localize(None)
    if data["date"].duplicated().any():
        raise ValueError("Deve existir no máximo um sinal por data.")
    unknown = sorted(set(data["date"]) - set(dates))
    if unknown:
        raise ValueError(f"Datas de sinal ausentes no calendário de barras: {unknown[:3]}.")
    data["target"] = pd.to_numeric(data["target"], errors="raise")
    if not data["target"].isin([-1, 0, 1]).all():
        raise ValueError("target deve ser -1 (short), 0 (flat) ou 1 (long).")
    if "contracts" not in data:
        data["contracts"] = default_contracts
    data["contracts"] = pd.to_numeric(data["contracts"], errors="raise")
    if (data["contracts"] < 1).any() or not np.equal(data["contracts"], np.floor(data["contracts"])).all():
        raise ValueError("contracts deve conter inteiros positivos; use target=0 para zerar.")
    if "contract" not in data:
        data["contract"] = None
    data["contract"] = data["contract"].where(data["contract"].notna(), None)
    active_without_contract = data["target"].ne(0) & data["contract"].isna()
    if active_without_contract.any():
        raise ValueError("Sinais long/short precisam informar o contrato negociável.")
    return data.sort_values("date").reset_index(drop=True)


def run_backtest(
    bars: pd.DataFrame,
    signals: pd.DataFrame,
    *,
    spec: ContractSpec | None = None,
    config: BacktestConfig | None = None,
) -> dict[str, Any]:
    """Executa sinais de fechamento na abertura da próxima sessão disponível.

    ``signals`` deve conter ``date``, ``contract`` e ``target``. O sinal da data T
    só é executado na primeira data de barras posterior a T. ``target`` é -1, 0
    ou +1; ``contracts`` opcional define a quantidade inteira. O motor marca a
    posição antiga até a abertura, processa alterações/rolagens na abertura e
    marca a nova posição da abertura ao fechamento.

    Custos e slippage são debitados por lado e por contrato. A margem é exibida,
    mas não há liquidação automática por chamada de margem nesta versão.
    """
    spec = spec or ContractSpec()
    config = config or BacktestConfig()
    data = _normalize_bars(bars)
    calendar = pd.DatetimeIndex(data["date"].drop_duplicates().sort_values())
    if len(calendar) < 2:
        raise ValueError("São necessárias pelo menos duas sessões para executar sinais.")
    sig = _normalize_signals(signals, calendar, config.default_contracts)

    bar_map = data.set_index(["date", "contract"])
    signal_by_execution_date: dict[pd.Timestamp, pd.Series] = {}
    date_to_pos = {d: i for i, d in enumerate(calendar)}
    for _, signal in sig.iterrows():
        i = date_to_pos[signal["date"]]
        if i + 1 < len(calendar):
            signal_by_execution_date[calendar[i + 1]] = signal

    fills: list[dict[str, Any]] = []
    daily: list[dict[str, Any]] = []
    position: dict[str, Any] | None = None  # side, contracts, contract, previous_close
    equity = float(config.starting_capital_usd)

    def get_bar(day: pd.Timestamp, contract: str) -> pd.Series:
        key = (day, contract)
        if key not in bar_map.index:
            raise ValueError(
                f"Barra ausente para {contract} em {day.date()}; não é seguro estimar execução/MTM. "
                "Verifique o histórico e a regra de rollover."
            )
        return bar_map.loc[key]

    def add_fill(day: pd.Timestamp, contract: str, action: str, order_side: int,
                 qty: int, reference_px: float, reason: str) -> float:
        slippage_usd = qty * spec.slippage_ticks_per_side * spec.tick_value_usd
        commission_usd = qty * spec.commission_per_contract_side_usd
        total_cost = slippage_usd + commission_usd
        fill_px = reference_px + (order_side * spec.slippage_ticks_per_side * spec.tick_size)
        fills.append({
            "date": day.date().isoformat(), "contract": contract, "action": action,
            "order_side": "BUY" if order_side > 0 else "SELL", "contracts": qty,
            "reference_price": float(reference_px), "fill_price": float(fill_px),
            "commission_usd": float(commission_usd), "slippage_usd": float(slippage_usd),
            "total_cost_usd": float(total_cost), "reason": reason,
        })
        return total_cost

    for day in calendar:
        overnight_pnl = 0.0
        intraday_pnl = 0.0
        costs = 0.0
        turnover = 0
        old_position = position

        # Primeiro marca o risco overnight da posição carregada até a abertura.
        old_open_bar = None
        if old_position is not None:
            old_open_bar = get_bar(day, old_position["contract"])
            overnight_pnl = (
                old_position["side"] * old_position["contracts"]
                * (float(old_open_bar["open"]) - old_position["previous_close"])
                * spec.usd_per_price_unit
            )

        # O sinal produzido no fechamento anterior só chega para execução agora.
        new_position = old_position.copy() if old_position else None
        signal = signal_by_execution_date.get(day)
        if signal is not None:
            target = int(signal["target"])
            target_qty = int(signal["contracts"]) if target else 0
            target_contract = str(signal["contract"]) if target else None
            target_position = ({"side": target, "contracts": target_qty, "contract": target_contract}
                               if target else None)

            if target_position != ({k: old_position[k] for k in ("side", "contracts", "contract")}
                                   if old_position else None):
                # Fecha a posição anterior na abertura do contrato anterior.
                if old_position is not None:
                    assert old_open_bar is not None
                    close_order_side = -int(old_position["side"])
                    costs += add_fill(day, old_position["contract"], "CLOSE", close_order_side,
                                      int(old_position["contracts"]), float(old_open_bar["open"]),
                                      "signal_change_or_roll")
                    turnover += int(old_position["contracts"])
                    new_position = None

                # Abre a nova posição, também na abertura da sessão.
                if target_position is not None:
                    new_bar = get_bar(day, target_contract)
                    open_order_side = int(target)
                    costs += add_fill(day, target_contract, "OPEN", open_order_side,
                                      target_qty, float(new_bar["open"]), "signal")
                    turnover += target_qty
                    new_position = target_position

        # A nova/atual posição acumula apenas o movimento intraday do seu contrato.
        if new_position is not None:
            held_bar = get_bar(day, new_position["contract"])
            intraday_pnl = (
                new_position["side"] * new_position["contracts"]
                * (float(held_bar["close"]) - float(held_bar["open"]))
                * spec.usd_per_price_unit
            )
            new_position["previous_close"] = float(held_bar["close"])

        gross_pnl = overnight_pnl + intraday_pnl
        net_pnl = gross_pnl - costs
        equity += net_pnl
        margin_used = (abs(new_position["contracts"]) * spec.margin_per_contract_usd
                       if new_position is not None and spec.margin_per_contract_usd is not None else np.nan)
        margin_utilization = (margin_used / equity if np.isfinite(margin_used) and equity > 0 else np.nan)

        daily.append({
            "date": day.date().isoformat(),
            "contract": new_position["contract"] if new_position else None,
            "position": new_position["side"] if new_position else 0,
            "contracts": new_position["contracts"] if new_position else 0,
            "overnight_pnl_usd": float(overnight_pnl),
            "intraday_pnl_usd": float(intraday_pnl),
            "gross_pnl_usd": float(gross_pnl), "costs_usd": float(costs),
            "net_pnl_usd": float(net_pnl), "equity_usd": float(equity),
            "return_pct": float(net_pnl / (equity - net_pnl)) if equity != net_pnl else np.nan,
            "margin_used_usd": float(margin_used) if np.isfinite(margin_used) else np.nan,
            "margin_utilization": float(margin_utilization) if np.isfinite(margin_utilization) else np.nan,
            "turnover_contracts": int(turnover),
        })
        position = new_position

    # Marca e encerra a posição final no fechamento, se solicitado.
    if config.liquidate_at_end and position is not None:
        day = calendar[-1]
        final_bar = get_bar(day, position["contract"])
        close_cost = add_fill(day, position["contract"], "CLOSE", -int(position["side"]),
                              int(position["contracts"]), float(final_bar["close"]), "end_of_test")
        equity -= close_cost
        last = daily[-1]
        last["costs_usd"] += close_cost
        last["net_pnl_usd"] -= close_cost
        last["equity_usd"] = equity
        last["return_pct"] = last["net_pnl_usd"] / (equity - last["net_pnl_usd"]) if equity != last["net_pnl_usd"] else np.nan
        last["position"] = 0
        last["contracts"] = 0
        last["contract"] = None
        if np.isfinite(last["margin_used_usd"]):
            last["margin_used_usd"] = 0.0
            last["margin_utilization"] = 0.0
        last["turnover_contracts"] += int(position["contracts"])
        position = None

    daily_df = pd.DataFrame(daily)
    fills_df = pd.DataFrame(fills, columns=[
        "date", "contract", "action", "order_side", "contracts", "reference_price",
        "fill_price", "commission_usd", "slippage_usd", "total_cost_usd", "reason",
    ])
    metrics = performance_metrics(daily_df, fills_df, config.starting_capital_usd)
    return {
        "daily": daily_df,
        "fills": fills_df,
        "metrics": metrics,
        "assumptions": {
            "contract_spec": asdict(spec),
            "backtest_config": asdict(config),
            "execution": "signal_at_close__fill_at_next_session_open",
            "mark_to_market": "previous_position_close_to_open_then_current_position_open_to_close",
            "uses_individual_contract_bars": True,
            "live_orders_sent": False,
        },
    }


def performance_metrics(daily: pd.DataFrame, fills: pd.DataFrame,
                        starting_capital_usd: float) -> dict[str, Any]:
    """Métricas calculadas sobre P&L líquido diário; sem inferência de significância."""
    pnl = daily["net_pnl_usd"].astype(float)
    returns = daily["return_pct"].replace([np.inf, -np.inf], np.nan).dropna()
    std = returns.std(ddof=1)
    # Downside deviation usa todos os dias: retornos positivos contribuem com zero.
    downside_std = np.sqrt(np.mean(np.square(np.minimum(returns.to_numpy(), 0.0)))) if len(returns) else np.nan
    equity = daily["equity_usd"].astype(float)
    peak = pd.concat([pd.Series([starting_capital_usd]), equity.reset_index(drop=True)])
    drawdown = peak / peak.cummax() - 1.0
    positive = pnl[pnl > 0].sum()
    negative = -pnl[pnl < 0].sum()
    active_days = (daily["position"].ne(0) | daily["gross_pnl_usd"].ne(0) | daily["costs_usd"].gt(0))
    active_pnl = pnl.loc[active_days]
    final_equity = float(equity.iloc[-1]) if len(equity) else float(starting_capital_usd)
    return {
        "sessions": int(len(daily)),
        "starting_capital_usd": float(starting_capital_usd),
        "ending_equity_usd": final_equity,
        "net_pnl_usd": final_equity - float(starting_capital_usd),
        "net_return": final_equity / float(starting_capital_usd) - 1.0,
        "max_drawdown": float(drawdown.min()),
        "sharpe_daily_annualized": (float(returns.mean() / std * np.sqrt(252))
                                     if len(returns) > 1 and std > 0 else None),
        "sortino_daily_annualized": (float(returns.mean() / downside_std * np.sqrt(252))
                                      if len(returns) > 0 and downside_std > 0 else None),
        "profit_factor_daily": (float(positive / negative) if negative > 0 else None),
        "positive_calendar_day_rate": float((pnl > 0).mean()) if len(pnl) else None,
        "days_with_exposure_or_pnl": int(active_days.sum()),
        "positive_active_day_rate": float((active_pnl > 0).mean()) if len(active_pnl) else None,
        "fills": int(len(fills)),
        "contracts_traded": int(fills["contracts"].sum()) if len(fills) else 0,
        "total_costs_usd": float(fills["total_cost_usd"].sum()) if len(fills) else 0.0,
        "note": "P&L líquido diário; Sharpe/Sortino anualizados por 252 sessões. Não é evidência de rentabilidade futura.",
    }
