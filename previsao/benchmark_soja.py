"""Benchmark local e reproduzível de estratégias para o complexo soja.

Não executa os notebooks importados. Compara regras reconstruídas num único
motor de P&L, com atraso de execução, risco e custos comuns.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import brier_score_loss

from modelos.mercado.quant_zs import make_features, novo_modelo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "estratégias/pysystemtrade/data/futures"
OUT = Path(__file__).resolve().parent / "saidas/benchmark_soja"
ASSETS = ("SOYBEAN", "SOYMEAL", "SOYOIL")
MULT = pd.Series({"SOYBEAN": 50.0, "SOYMEAL": 100.0, "SOYOIL": 600.0})
CAPITAL = 100_000.0
TARGET_VOL = 0.10
LEVERAGE_CAP = 2.0
BASE_BPS = 2.0
COMMISSION = 2.50
VALIDATION = ("2016-01-01", "2019-12-31")
HOLDOUT = ("2020-01-01", "2024-03-28")
LABELS = {
    "cash": "Caixa (excesso zero)",
    "long_1x": "Soja comprada 1x",
    "long_vol": "Soja comprada, alvo vol 10%",
    "trend": "Tendência EWMAC",
    "carry": "Carry da curva",
    "trend_carry": "Tendência + carry (50/50)",
    "reversion": "Reversão da soja",
    "pair_meal": "Par soja/farelo (OLS móvel)",
    "logit": "Logística do projeto, limiar 55%",
    "tree_price": "Boosting, preços",
    "tree_weather": "Boosting, preços + clima (exploratório)",
}
RULES = {
    "periods": {"validation": VALIDATION, "holdout": HOLDOUT},
    "capital_usd": CAPITAL, "annual_dollar_risk": CAPITAL * TARGET_VOL,
    "gross_notional_cap": LEVERAGE_CAP, "one_way_bps": BASE_BPS,
    "commission_usd_per_contract_side": COMMISSION,
    "signal_to_pnl_lag_sessions": 2,
    "volatility": "EWMA span 63, min 126; floor trailing 252-day std x 0.25",
    "trend": "mean(sign(EWMA(fast)-EWMA(4*fast))), fast=16,32,64",
    "carry": "sign(EWMA90((PRICE-CARRY)/(carry_year-price_year)/PRICE))",
    "reversion": "z trailing 60, entry 2, exit 0.5, stop 4",
    "pair": "252-day rolling OLS in contract USD, 252-day residual z, same entry/exit/stop",
    "ml": "train 2010 onward, trailing 1260 rows, min 750, refit every 21 sessions; target t+2; labels realized by fit date",
    "boosting": "HistGradientBoostingRegressor, leaves=7, iterations=100, lr=.05, min_leaf=60, l2=10, early_stopping=False",
    "weather": "raw reanalysis, 7 calendar day lag, equal city weights; no historical vintages; exploratory only",
    "selection": "highest net Sharpe on validation among active eligible rules; holdout only confirms or rejects",
    "accounting": "fixed initial capital; additive P&L; no interest, taxes, FX, integer rounding or margin model",
}


def daily_rows(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["DATETIME"]).set_index("DATETIME").sort_index()
    # Keep a complete observed row, rather than mixing different intraday times.
    df = df.groupby(df.index.normalize(), sort=True).tail(1)
    df.index = df.index.normalize()
    return df.loc[df.index.day_of_week < 5]


def load_market(data_dir: Path = DATA) -> tuple[dict, dict, dict]:
    curves, adj, audit = {}, {}, {}
    for asset in ASSETS:
        paths = [data_dir / "multiple_prices_csv" / f"{asset}.csv",
                 data_dir / "adjusted_prices_csv" / f"{asset}.csv"]
        curves[asset] = daily_rows(paths[0])
        adj[asset] = daily_rows(paths[1])["price"]
        audit[asset] = {
            "files": [{"path": str(p.relative_to(ROOT)),
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths],
            "last_date": curves[asset].index.max().date().isoformat(),
        }
    index = curves[ASSETS[0]].index
    for asset in ASSETS:
        valid = curves[asset].index[curves[asset]["PRICE"].gt(0) & adj[asset].reindex(curves[asset].index).notna()]
        index = index.intersection(valid)
    index = index[(index >= "2000-01-01") & (index <= HOLDOUT[1])].sort_values()
    market = {
        "price": pd.DataFrame({a: curves[a]["PRICE"].reindex(index) for a in ASSETS}),
        "adjusted": pd.DataFrame({a: adj[a].reindex(index) for a in ASSETS}),
        "contract": pd.DataFrame({a: curves[a]["PRICE_CONTRACT"].reindex(index) for a in ASSETS}),
    }
    market["unit_pnl"] = market["adjusted"].diff().mul(MULT)
    if not np.isfinite(market["unit_pnl"].iloc[1:].to_numpy()).all():
        raise ValueError("P&L diário contém observações inválidas.")
    audit["common_sessions"] = len(index)
    audit["common_start"] = str(index[0].date())
    audit["common_end"] = str(index[-1].date())
    audit["gaps_over_5_calendar_days"] = int(index.to_series().diff().dt.days.gt(5).sum())
    return market, curves, audit


def carry_signal(curve: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    c = curve.reindex(index)
    def yearfrac(s):
        return s // 10000 + (s % 10000 // 100) / 12
    tenor = yearfrac(c["CARRY_CONTRACT"]) - yearfrac(c["PRICE_CONTRACT"])
    raw = ((c["PRICE"] - c["CARRY"]) / tenor.where(tenor.abs() > 0.01) / c["PRICE"])
    smooth = raw.ewm(span=90, min_periods=63).mean()
    return np.sign(smooth).where(raw.notna(), 0).fillna(0)


def reversion_signal(z: pd.Series) -> pd.Series:
    result, pos = [], 0.0
    for value in z:
        if not np.isfinite(value) or abs(value) > 4:
            pos = 0.0
        elif pos == 0:
            pos = -1.0 if value > 2 else 1.0 if value < -2 else 0.0
        elif (pos > 0 and value > -0.5) or (pos < 0 and value < 0.5):
            pos = 0.0
        result.append(pos)
    return pd.Series(result, index=z.index)


def weather_features(path: Path, index: pd.DatetimeIndex) -> pd.DataFrame:
    raw = pd.read_parquet(path).sort_values(["cidade", "date"])
    pieces = []
    for _, city in raw.groupby("cidade"):
        city = city.set_index("date").sort_index()
        f = pd.DataFrame(index=city.index)
        f["rain7"] = city.precipitation_sum.rolling(7).sum()
        f["rain30"] = city.precipitation_sum.rolling(30).sum()
        f["water30"] = (city.precipitation_sum - city.et0_fao_evapotranspiration).rolling(30).sum()
        f["heat30"] = city.temperature_2m_max.gt(34).rolling(30).sum()
        temp = city.temperature_2m_mean
        f["temp_z"] = (temp - temp.rolling(365).mean().shift(1)) / temp.rolling(365).std().shift(1)
        f["soil"] = city.soil_moisture_0_to_7cm_mean.rolling(7).mean()
        pieces.append(f)
    daily = pd.concat(pieces).groupby(level=0).mean()
    daily.index += pd.Timedelta(days=7)
    # Exact calendar indexing: never backfill a missing weather observation.
    return daily.reindex(index).add_prefix("weather_")


def causal_predictions(features: pd.DataFrame, target: pd.Series,
                       model_factory, min_train=750, window=1260,
                       step=21, horizon=2) -> pd.Series:
    """Fit at t using only rows whose complete label is known by t."""
    out = pd.Series(np.nan, index=features.index)
    values = features.to_numpy(dtype=float)
    y = target.to_numpy(dtype=float)
    eligible = np.isfinite(values).all(axis=1)
    for i in range(0, len(features), step):
        train = np.flatnonzero(eligible & np.isfinite(y) & (np.arange(len(y)) <= i - horizon))
        train = train[-window:]
        test = np.arange(i, min(i + step, len(y)))
        test = test[eligible[test]]
        if len(train) < min_train or len(test) == 0:
            continue
        model = model_factory()
        if hasattr(model, "predict_proba") and len(np.unique(y[train])) < 2:
            continue
        model.fit(values[train], y[train])
        pred = model.predict_proba(values[test])[:, 1] if hasattr(model, "predict_proba") else model.predict(values[test])
        out.iloc[test] = pred
    return out


def strategies(market: dict, curves: dict, climate: Path) -> tuple[dict, dict]:
    price, adj, dp = market["price"], market["adjusted"], market["unit_pnl"]
    index = price.index
    templates = {key: pd.DataFrame(0.0, index=index, columns=ASSETS) for key in LABELS}
    one = pd.Series(1.0, index=index)
    trend = pd.concat([np.sign(adj.SOYBEAN.ewm(span=f, min_periods=f).mean()
                              - adj.SOYBEAN.ewm(span=4*f, min_periods=4*f).mean())
                       for f in (16, 32, 64)], axis=1).mean(axis=1)
    carry = carry_signal(curves["SOYBEAN"], index)
    z = (adj.SOYBEAN - adj.SOYBEAN.rolling(60).mean()) / adj.SOYBEAN.rolling(60).std()
    for key, signal in {"long_1x": one, "long_vol": one, "trend": trend,
                        "carry": carry, "trend_carry": (trend+carry)/2,
                        "reversion": reversion_signal(z)}.items():
        templates[key]["SOYBEAN"] = signal.fillna(0)

    # Beta is a contract quantity ratio, estimated in contract USD units.
    x, y = adj.SOYBEAN * MULT.SOYBEAN, adj.SOYMEAL * MULT.SOYMEAL
    beta = y.rolling(252).cov(x) / x.rolling(252).var()
    alpha = y.rolling(252).mean() - beta * x.rolling(252).mean()
    # All residuals in each window use that window's frozen beta/intercept.
    residual_var = (y.rolling(252).var() + beta**2*x.rolling(252).var()
                    - 2*beta*y.rolling(252).cov(x)).clip(lower=0)
    pair_z = (y - alpha - beta*x) / np.sqrt(residual_var)
    pair_signal = reversion_signal(pair_z)
    templates["pair_meal"]["SOYMEAL"] = pair_signal
    templates["pair_meal"]["SOYBEAN"] = -beta * pair_signal

    bars = pd.DataFrame({"ret": dp.SOYBEAN / (price.SOYBEAN.shift(1)*MULT.SOYBEAN)})
    feat = make_features(bars)
    # Match the project's price-feature design, keeping future labels explicit.
    feat["month_sin"] = np.sin(2*np.pi*index.month/12)
    feat["month_cos"] = np.cos(2*np.pi*index.month/12)
    target_vol = dp.SOYBEAN.ewm(span=63, min_periods=126).std()
    target = dp.SOYBEAN.shift(-2) / target_vol
    direction = target.gt(0).astype(float).where(target.notna())
    weather = weather_features(climate, index)
    feat = feat.loc["2010-01-01":]
    direction, target = direction.reindex(feat.index), target.reindex(feat.index)
    # The exact project logistic features exclude the two calendar additions.
    prob = causal_predictions(feat.drop(columns=["month_sin", "month_cos"]), direction, novo_modelo)
    templates["logit"]["SOYBEAN"] = np.select([prob.reindex(index) > .55, prob.reindex(index) < .45], [1., -1.], 0.)
    def tree():
        return HistGradientBoostingRegressor(max_leaf_nodes=7, max_iter=100,
            learning_rate=.05, min_samples_leaf=60, l2_regularization=10,
            early_stopping=False, random_state=42)
    predictions = {}
    for key, features in [("tree_price", feat), ("tree_weather", feat.join(weather))]:
        pred = causal_predictions(features, target, tree)
        predictions[key] = pred
        templates[key]["SOYBEAN"] = np.sign(pred.reindex(index)).fillna(0)

    # Dollar volatility of the actual leg quantities, using causal covariance.
    covariance = {(a,b): dp[a].ewm(span=63, min_periods=126).cov(dp[b]) for a in ASSETS for b in ASSETS}
    holdings = {}
    for key, weights in templates.items():
        variance = sum(weights[a]*weights[b]*covariance[a,b] for a in ASSETS for b in ASSETS).clip(lower=0)
        sigma = np.sqrt(variance)
        if key not in ("cash", "pair_meal"):
            sigma = dp.SOYBEAN.ewm(span=63, min_periods=126).std().clip(
                lower=dp.SOYBEAN.rolling(252, min_periods=126).std()*.25)
        scale = CAPITAL*TARGET_VOL/np.sqrt(252)/sigma.replace(0, np.nan)
        q = weights.mul(scale, axis=0).fillna(0)
        if key == "long_1x":
            q["SOYBEAN"] = CAPITAL / (price.SOYBEAN*MULT.SOYBEAN)
        gross = q.abs().mul(price).mul(MULT).sum(axis=1)
        q = q.mul((LEVERAGE_CAP*CAPITAL/gross.replace(0, np.nan)).clip(upper=1).fillna(1), axis=0)
        holdings[key] = q
    known = prob.notna() & direction.notna()
    extra = {"logit_brier_all_oos": float(brier_score_loss(direction[known], prob[known])),
             "logit_predictions": int(known.sum()),
             "ml_first_prediction": {"logit": str(prob.first_valid_index().date()),
                **{k: str(v.first_valid_index().date()) for k,v in predictions.items()}},
             "climate_sha256": hashlib.sha256(climate.read_bytes()).hexdigest()}
    return holdings, extra


def simulate(market: dict, desired: pd.DataFrame, start: str, end: str,
             bps=BASE_BPS, commission=COMMISSION, lag=2) -> pd.DataFrame:
    """P&L from held contracts, never from changes in a refitted spread."""
    # Each scored window starts flat: no position opened before the model
    # selection cutoff is inherited by the next window.
    held = desired.loc[start:end].shift(lag).fillna(0).copy()
    previous = held.shift(1).fillna(0)
    price = market["price"].shift(1).reindex(held.index)
    contract = market["contract"].shift(1).reindex(held.index)
    changes = contract.ne(contract.shift(1))
    changes.iloc[0] = False
    # Roll requires closing the old month and opening the new one, even when
    # the desired contract count did not change.
    units = (held-previous).abs().where(~changes, held.abs()+previous.abs())
    notional = units.mul(price).mul(MULT).sum(axis=1)
    costs = notional*bps/10_000 + units.sum(axis=1)*commission
    gross = (held*market["unit_pnl"].reindex(held.index)).sum(axis=1)
    # Start flat and liquidate at the end of each independently scored period.
    exit_units = held.iloc[-1].abs()
    costs.iloc[-1] += float((exit_units*market["price"].loc[held.index[-1]]*MULT).sum()*bps/10_000 + exit_units.sum()*commission)
    out = pd.DataFrame({"gross": gross/CAPITAL, "cost": costs/CAPITAL,
                        "net": (gross-costs)/CAPITAL,
                        "gross_exposure": held.abs().mul(price).mul(MULT).sum(axis=1)/CAPITAL,
                        "turnover": notional/CAPITAL,
                        "active": held.abs().sum(axis=1).gt(1e-12).astype(int)}, index=held.index)
    out["equity"] = 1 + out.net.cumsum()
    return out


def metrics(bt: pd.DataFrame) -> dict:
    ret = bt.net
    vol = float(ret.std(ddof=1)*np.sqrt(252))
    peak = bt.equity.cummax().clip(lower=1)
    return {"sessions": len(bt), "annual_return": float(ret.mean()*252),
            "annual_vol": vol, "sharpe": float(ret.mean()*252/vol) if vol > 1e-12 else 0.,
            "total_return": float(bt.equity.iloc[-1]-1),
            "max_drawdown": float((bt.equity/peak-1).min()),
            "annual_cost": float(bt.cost.mean()*252),
            "active_fraction": float(bt.active.mean()),
            "annual_turnover": float(bt.turnover.mean()*252),
            "positive_years": int((ret.groupby(ret.index.year).sum()>0).sum()),
            "years": int(ret.index.year.nunique())}


def bootstrap_ci(a: np.ndarray, b: np.ndarray | None = None, reps=2000, block=21) -> dict:
    """Circular moving-block bootstrap, preserving short-run dependence."""
    rng = np.random.default_rng(42)
    n = len(a)
    starts = rng.integers(0,n,size=(reps,int(np.ceil(n/block))))
    indexes = ((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
    samples = a[indexes]
    std = samples.std(axis=1,ddof=1)
    sharpes = np.divide(samples.mean(axis=1)*np.sqrt(252),std,
                        out=np.zeros(reps),where=std>1e-12)
    result = {"sharpe_ci95": np.quantile(sharpes,[.025,.975]).tolist()}
    if b is not None:
        diffs = (samples-b[indexes]).mean(axis=1)*252
        result["annual_return_difference_ci95"] = np.quantile(diffs,[.025,.975]).tolist()
    return result


def crush_coverage(curves: dict, index: pd.DatetimeIndex) -> dict:
    matched = 0
    for date in index:
        quotes = {}
        for a in ASSETS:
            row = curves[a].loc[date]
            quotes[a] = {int(row[k+"_CONTRACT"]): row[k] for k in ("PRICE","CARRY","FORWARD") if pd.notna(row[k])}
        candidates = []
        for bean in quotes["SOYBEAN"]:
            products = bean+100 if (bean//100)%100 == 11 else bean
            if products in quotes["SOYMEAL"] and products in quotes["SOYOIL"]:
                candidates.append(bean)
        matched += bool(candidates)
    return {"sessions": len(index), "matched_sessions": matched,
            "coverage": matched/len(index),
            "status": "blocked: incomplete synchronized named-contract history; no synthetic fill"}


def forecast_benchmark(market: dict) -> dict:
    """Separate one-session prediction from delayed-execution trading."""
    price = market["price"].SOYBEAN
    ret = market["unit_pnl"].SOYBEAN / (price.shift(1)*MULT.SOYBEAN)
    bars = pd.DataFrame({"ret":ret})
    features = make_features(bars).loc["2010":]
    actual = ret.shift(-1).reindex(features.index)
    y = actual.gt(0).astype(float).where(actual.notna())
    prob = causal_predictions(features,y,novo_modelo,min_train=126,
                              window=len(features),horizon=1)
    history = ret.loc["2010":]
    frequency = (history.gt(0).cumsum()+1)/(history.notna().cumsum()+2)
    mean10 = ret.rolling(10).mean().reindex(features.index)
    rows = []
    for period,(start,end) in {"validation":VALIDATION,"holdout":HOLDOUT}.items():
        mask = (features.index>=start)&(features.index<=end)&actual.notna()&prob.notna()
        outcome_dates = pd.Series(ret.index,index=ret.index).shift(-1).reindex(features.index)
        mask &= outcome_dates.le(pd.Timestamp(end))
        a=actual[mask]
        rows.append({"period":period,"n":int(mask.sum()),
            "mae_random_walk":float(a.abs().mean()),
            "mae_mean_10":float((a-mean10[mask]).abs().mean()),
            "brier_frequency":float(brier_score_loss(y[mask],frequency.reindex(y.index)[mask])),
            "brier_project_logit":float(brier_score_loss(y[mask],prob[mask])),
            "brier_half":float(brier_score_loss(y[mask],np.full(mask.sum(),.5)))})
    return {"horizon_sessions":1,"rows":rows,
            "scope":"roll-adjusted return proxy; same logistic features/C as project; expanding train, min126, refit21; not the 17-bar ZSF27 contract"}


def run(output: Path = OUT) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    # Freeze the specification before generating or examining performance.
    protocol = json.dumps(RULES,indent=2,ensure_ascii=False)+"\n"
    (output/"protocolo.json").write_text(protocol)
    market, curves, audit = load_market()
    desired, model_audit = strategies(market,curves,ROOT/"previsao/modelos/clima/data/dados_brutos.parquet")
    rows, books, annual = [], {}, []
    for period, (start,end) in {"validation":VALIDATION,"holdout":HOLDOUT}.items():
        for key,q in desired.items():
            bt = simulate(market,q,start,end)
            books[period,key] = bt
            rows.append({"period":period,"strategy":key,"label":LABELS[key],**metrics(bt)})
            for year,part in bt.groupby(bt.index.year):
                annual.append({"period":period,"strategy":key,"year":int(year),"return":float(part.net.sum())})
    table = pd.DataFrame(rows)
    eligible = table.loc[(table.period=="validation") & ~table.strategy.isin(["cash","long_1x","long_vol","tree_weather"]) & table.active_fraction.gt(.05)]
    selected = eligible.sort_values("sharpe",ascending=False).iloc[0].strategy
    intervals = {}
    for key in desired:
        bt = books["holdout",key]
        intervals[key] = bootstrap_ci(bt.net.to_numpy(),books["holdout","long_vol"].net.to_numpy())
    stress = []
    for key,q in desired.items():
        for bps in [0.,1.,2.,5.,10.]:
            bt = simulate(market,q,*HOLDOUT,bps=bps)
            stress.append({"strategy":key,"bps":bps,**metrics(bt)})
    cost_stress = pd.DataFrame(stress)
    latency = []
    for lag in [2,3]:
        for key in desired:
            latency.append({"strategy":key,"lag":lag,**metrics(simulate(market,desired[key],*HOLDOUT,lag=lag))})
    coverage = crush_coverage(curves,market["price"].loc[HOLDOUT[0]:HOLDOUT[1]].index)
    validation_rows=table.loc[table.period=="validation"].set_index("strategy")
    holdout_rows=table.loc[table.period=="holdout"].set_index("strategy")
    retrospective=holdout_rows.loc[~holdout_rows.index.isin(["cash","long_1x","long_vol","tree_weather"])].sharpe.idxmax()
    reasons=[]
    if validation_rows.loc[selected,"sharpe"] <= validation_rows.loc["long_vol","sharpe"]:
        reasons.append("validation champion does not beat the risk-targeted long benchmark on validation Sharpe")
    if intervals[selected]["sharpe_ci95"][0] <= 0:
        reasons.append("holdout Sharpe confidence interval does not establish positive performance")
    forecasts=forecast_benchmark(market)
    result = {"protocol":RULES,"protocol_sha256":hashlib.sha256(protocol.encode()).hexdigest(),
              "code_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "runtime":{"python":platform.python_version(),"pandas":pd.__version__,"numpy":np.__version__},
              "data":audit,"model_audit":model_audit,"crush":coverage,
              "selected_on_validation":selected,"retrospective_holdout_winner":retrospective,
              "decision":{"status":"not_promoted" if reasons else "research_candidate","reasons":reasons},
              "forecast_benchmark":forecasts,"bootstrap":intervals,
              "metrics":table.to_dict(orient="records")}
    (output/"resultado.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    table.to_csv(output/"metricas.csv",index=False)
    cost_stress.to_csv(output/"custos.csv",index=False)
    pd.DataFrame(latency).to_csv(output/"atraso_execucao.csv",index=False)
    pd.DataFrame(annual).to_csv(output/"anos.csv",index=False)
    for key,q in desired.items():
        q.to_csv(output/f"quantidades_{key}.csv",index_label="signal_date")
    pd.DataFrame(forecasts["rows"]).to_csv(output/"previsao.csv",index=False)
    daily = pd.concat({k:books["holdout",k].net for k in desired},axis=1)
    daily.to_csv(output/"retornos_diarios.csv",index_label="date")
    render_report(result,table,cost_stress,output)
    plot(daily,selected,output)
    print(table.loc[table.period=="holdout",["label","sharpe","annual_return","max_drawdown","annual_cost"]].sort_values("sharpe",ascending=False).to_string(index=False))
    print(f"\nSelecionada na validação: {selected}\nRelatório: {output/'relatorio.md'}")
    return result


def render_report(result: dict, table: pd.DataFrame, stress: pd.DataFrame, output: Path):
    selected = result["selected_on_validation"]
    val = table[table.period=="validation"].set_index("strategy")
    hold = table[table.period=="holdout"].set_index("strategy")
    retrospective=result["retrospective_holdout_winner"]
    decision="Nenhuma regra promovida ao boletim operacional" if result["decision"]["status"]=="not_promoted" else "Candidato de pesquisa identificado"
    lines = ["# Benchmark de estratégias de soja", "",
        f"**Melhor resultado retrospectivo na janela final: {LABELS[retrospective]}. {decision}.**", "",
        f"Escolha entre regras ativas pela validação 2016–2019: {LABELS[selected]}. "
        "A escolha pelo desempenho final seria uma nova hipótese de pesquisa, não uma validação independente.",
        f"Janela final: {HOLDOUT[0]} a {HOLDOUT[1]}; {hold.loc[selected,'sessions']} sessões comuns.", "",
        "Resultados em USD, em excesso ao caixa, sobre capital inicial fixo de US$ 100 mil. "
        "Meta de risco anual de US$ 10 mil, teto nocional bruto de 2x; contratos fracionários. "
        "A referência comprada 1x não tem controle de volatilidade. A meta não garante volatilidade realizada de 10%.", "",
        "| Estratégia | Sharpe validação | Sharpe final | Retorno anual final | Vol. anual | Drawdown | Custo anual |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for key,row in hold.sort_values("sharpe",ascending=False).iterrows():
        lines.append(f"| {LABELS[key]} | {val.loc[key,'sharpe']:.2f} | {row.sharpe:.2f} | {row.annual_return:.2%} | {row.annual_vol:.2%} | {row.max_drawdown:.2%} | {row.annual_cost:.2%} |")
    ci = result["bootstrap"][selected]
    lines += ["", "## Evidência da escolha", "",
        f"A estratégia foi escolhida por Sharpe líquido na validação, entre regras ativas; "
        "caixa, benchmarks comprados e o clima exploratório não concorrem à seleção. Não há ajuste de parâmetros na janela final.",
        f"Na janela final, o IC de 95% do Sharpe escolhido é [{ci['sharpe_ci95'][0]:.2f}, {ci['sharpe_ci95'][1]:.2f}]. "
        f"O IC da diferença anual de retorno contra soja comprada com risco alvo é "
        f"[{ci['annual_return_difference_ci95'][0]:.2%}, {ci['annual_return_difference_ci95'][1]:.2%}]. "
        "Bootstrap circular de blocos de 21 sessões, 2.000 réplicas, seed 42. Não é uma correção por todas as pesquisas feitas anteriormente.",
        "", "| Estratégia | IC95% Sharpe final | IC95% diferença de retorno anual vs compra com risco alvo |",
        "|---|---:|---:|"]
    for key in ["carry","trend_carry",selected]:
        cirow=result["bootstrap"][key]
        lines.append(f"| {LABELS[key]} | [{cirow['sharpe_ci95'][0]:.2f}, {cirow['sharpe_ci95'][1]:.2f}] | "
                     f"[{cirow['annual_return_difference_ci95'][0]:.2%}, {cirow['annual_return_difference_ci95'][1]:.2%}] |")
    lines += ["", "A diferença de retorno contra o benchmark inclui zero nos candidatos de carry: "
        "esta amostra não estabelece superioridade estatística. A decisão completa e seus motivos estão no JSON.",
        "", "## Estabilidade por ano", "",
        "| Ano | Carry | Tendência + carry | Compra com risco alvo |",
        "|---|---:|---:|---:|"]
    daily=pd.read_csv(output/"retornos_diarios.csv",parse_dates=["date"]).set_index("date")
    for year,part in daily.groupby(daily.index.year):
        lines.append(f"| {year}{' (parcial)' if year==2024 else ''} | "
                     +" | ".join(f"{part[key].sum():.2%}" for key in ["carry","trend_carry","long_vol"])+" |")
    lines += ["", "Retornos sobre capital inicial fixo. As maiores diferenças surgem em 2020; "
        "carry e a combinação perderam em 2023. O resultado de 2024 cobre apenas janeiro a março.",
        "", "## Sensibilidade a custos", "",
        "| Estratégia | Sharpe 0 bps | Sharpe 2 bps | Sharpe 5 bps | Sharpe 10 bps |",
        "|---|---:|---:|---:|---:|"]
    for key in hold.sort_values("sharpe",ascending=False).index:
        sub=stress[stress.strategy==key].set_index("bps")
        lines.append(f"| {LABELS[key]} | " + " | ".join(f"{sub.loc[b,'sharpe']:.2f}" for b in [0.,2.,5.,10.])+" |")
    lines += ["", "0 bps mantém comissão de US$ 2,50 por contrato/lado. O cenário base usa 2 bps nocionais por lado mais comissão; "
        "a hipótese é de pesquisa, não uma cotação de execução. Toda mudança de quantidade e rolagem gera custo. Entradas e liquidação final são cobradas.",
        "", "## Dados e contabilidade", "",
        "- Seis CSVs locais do pysystemtrade: preços múltiplos e ajustados de SOYBEAN, SOYMEAL e SOYOIL. Hashes SHA-256 no JSON.",
        "- Última linha observada completa por dia útil, sem bfill ou mistura de horários. Datas com preços faltantes são excluídas da grade comum; o movimento até a próxima observação permanece no P&L.",
        "- Variações dos preços ajustados multiplicadas por US$ 50, US$ 100 e US$ 600 por unidade cotada, respectivamente. Nunca se calcula pct_change sobre níveis ajustados potencialmente negativos.",
        "- Cada janela começa em caixa. Sinal no fechamento t, execução presumida no fechamento t+1, primeiro P&L no fechamento t+2. Atraso adicional em atraso_execucao.csv.",
        "- P&L = soma das quantidades mantidas vezes a variação de cada futuro. Beta reestimado não cria lucro; rebalancear o beta gera custo.",
        "- Patrimônio = capital inicial + P&L acumulado. Retorno anual = P&L diário médio / capital inicial × 252. Não há reinvestimento implícito nem juros do colateral.",
        "- Modelos reestimados a cada 21 sessões com apenas etiquetas já realizadas até a data do ajuste; janela máxima de 1.260 observações.",
        "- O holdout é reservado por este script, mas já foi parcialmente explorado nos repositórios estudados; não equivale a um teste prospectivo virgem.",
        "", "## Estratégias não comparáveis ou bloqueadas", "",
        f"- **Crush verdadeiro:** somente {result['crush']['matched_sessions']} de {result['crush']['sessions']} sessões "
        f"({result['crush']['coverage']:.1%}) têm três contratos de períodos compatíveis na amostra final. Não foi inventado um histórico para completar os vencimentos.",
        "- **Clima:** comparação exploratória com reanálise local, defasada sete dias corridos. Sem vintages históricos, isso não comprova disponibilidade point-in-time nem elimina revisões. Não concorre à recomendação operacional.",
        "- **DeePM:** sem dados licenciados e modelos treinados; não recebeu resultados atribuídos ao paper.",
        "- **CMEOptions, Mirror-Market e monitores:** não possuem um sinal e histórico completo de operações comparável nesta execução.",
        "- **Contrato atual ZSF27:** o CSV do projeto tem 17 barras, insuficientes para validar esta comparação ou extrapolar a escolha para novembro de 2026.",
        "", "## Previsão de uma sessão: comparação separada", "",
        "Mesmas features e regressão logística do projeto, treino expansivo, mínimo de 126 amostras e ajuste a cada 21 sessões. "
        "Aqui o alvo é a próxima sessão; o teste de negociação acima inclui atraso de execução e usa alvo de duas sessões.", "",
        "| Janela | N | MAE passeio aleatório | MAE média de 10 retornos | Brier frequência | Brier logística | Brier 50% |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for row in result["forecast_benchmark"]["rows"]:
        lines.append(f"| {row['period']} | {row['n']} | {row['mae_random_walk']:.4%} | {row['mae_mean_10']:.4%} | "
                     f"{row['brier_frequency']:.4f} | {row['brier_project_logit']:.4f} | {row['brier_half']:.4f} |")
    lines += ["", "Menor MAE/Brier é melhor. Retorno ajustado da série histórica é uma proxy de pesquisa; "
        "esta avaliação não é um histórico de previsões emitidas do ZSF27.",
        "", "## Uso no projeto", "",
        "Manter separado o benchmark de negociação e o de previsão de preço. O passeio aleatório atual prevê retorno central zero; "
        "isso não é uma posição comprada automática. Um bom modelo de anomalia térmica também não é, por si, um modelo de retorno da soja.",
        "Comparar o candidato selecionado com caixa e compra com risco alvo, conferir os intervalos e iniciar "
        "uma avaliação prospectiva antes de alterar o boletim operacional. Resultado histórico mais alto no holdout, sozinho, não redefine a regra escolhida.",
        "", "## Reproduzir", "", "```bash", "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/benchmark_soja.py", "python3 -m unittest discover -s previsao/tests -p 'test_benchmark_soja.py'", "```", "",
        "Dependências: requirements-benchmark.txt da pasta previsao. Nenhum download é feito.",
        "", "## Referências de contrato e disponibilidade", "",
        "- https://www.cmegroup.com/education/courses/introduction-to-grains-and-oilseeds/grain-and-oilseed-overview",
        "- https://www.cmegroup.com/markets/agriculture/oilseeds/soybean/specs",
        "- https://www.ecmwf.int/en/about/media-centre/news/2026/era5t-reanalysis-data", ""]
    (output/"relatorio.md").write_text("\n".join(lines),encoding="utf-8")


def plot(daily: pd.DataFrame, selected: str, output: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    keys=list(dict.fromkeys(["long_vol",selected,"trend","carry","trend_carry","pair_meal","tree_price"]))
    fig,(ax,dd)=plt.subplots(2,1,figsize=(12,8),sharex=True,gridspec_kw={"height_ratios":[2,1]})
    for key in keys:
        equity=1+daily[key].cumsum()
        ax.plot(equity.index,(equity-1)*100,label=LABELS[key],linewidth=2 if key==selected else 1.2)
        if key in ["carry","trend_carry","long_vol"]:
            dd.plot(equity.index,(equity/equity.cummax().clip(lower=1)-1)*100,label=LABELS[key])
    ax.set(title="Soja — P&L líquido / capital inicial · janela final",ylabel="Retorno acumulado (%)")
    dd.set(ylabel="Drawdown (%)")
    ax.legend(fontsize=8,ncol=2); dd.legend(fontsize=8)
    ax.grid(alpha=.2);dd.grid(alpha=.2);fig.tight_layout()
    fig.savefig(output/"comparacao.png",dpi=160);plt.close(fig)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida",type=Path,default=OUT)
    run(parser.parse_args().saida)
