"""
quant_zs.py - modelo quant simples (direcao do dia seguinte) + backtest + paper trading da soja ZS.

Ideia: no fechamento do dia t o modelo da P(alta em t+1). Se P > limiar -> compra; se P < 1-limiar -> vende;
senao fica fora. A posicao e carregada de t ate t+1 (fechamento a fechamento).

Tudo aqui e deliberadamente simples e honesto: o objetivo e MEDIR se o modelo acerta mais que o acaso,
nao vender um backtest bonito. Acerto de ~50-53% e o esperado em mercado liquido.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__:
    from .cbot_data import DATA, USD_PER_CENT
else:
    from cbot_data import DATA, USD_PER_CENT

LEDGER = DATA / "paper_trades.csv"


# ----------------------------------------------------------------------------- features
def make_features(df: pd.DataFrame) -> pd.DataFrame:
    """df = saida de serie_continua()/serie_zsf(). Usa so informacao ate o fechamento de t."""
    r = df["ret"].fillna(0.0)
    lp = np.log1p(r).cumsum()                                  # log-preco "sem saltos de rolagem"
    f = pd.DataFrame(index=df.index)
    f["ret_1"] = r
    f["ret_3"] = r.rolling(3).sum()
    f["mom_5"] = r.rolling(5).sum()
    f["mom_20"] = r.rolling(20).sum()
    f["mom_60"] = r.rolling(60).sum()
    f["vol_10"] = r.rolling(10).std()
    f["vol_21"] = r.rolling(21).std()
    f["vol_ratio"] = f["vol_10"] / f["vol_21"]
    f["z_ma20"] = (lp - lp.rolling(20).mean()) / lp.rolling(20).std()
    f["z_ma60"] = (lp - lp.rolling(60).mean()) / lp.rolling(60).std()
    if {"high", "low", "close"} <= set(df.columns):
        f["range"] = (df["high"] - df["low"]) / df["close"]
    f["ret_1_z"] = r / f["vol_21"]                              # tamanho do movimento vs normal
    return f.replace([np.inf, -np.inf], np.nan)


def make_target(df: pd.DataFrame) -> pd.Series:
    """1 se o retorno de t+1 > 0. A ultima linha (futuro desconhecido) fica NaN."""
    nxt = df["ret"].shift(-1)
    return (nxt > 0).astype(float).where(nxt.notna())


def novo_modelo(C=0.1):
    return make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=1000))


# ----------------------------------------------------------------------------- walk-forward
def walk_forward(X: pd.DataFrame, y: pd.Series, min_train=750, step=21, janela=None, C=0.1) -> pd.Series:
    """Previsoes fora da amostra: treina com o passado, preve o proximo bloco de `step` dias, avanca.
    janela=None -> janela expansiva; janela=N -> so os ultimos N dias."""
    ok = X.notna().all(axis=1)
    proba = pd.Series(np.nan, index=X.index, name="p_up")
    idx = np.where(ok)[0]
    for i in range(min_train, len(idx), step):
        tr_idx = idx[:i] if janela is None else idx[max(0, i - janela):i]
        tr_idx = tr_idx[~np.isnan(y.iloc[tr_idx].to_numpy())]
        te_idx = idx[i:i + step]
        if len(tr_idx) < 100 or len(te_idx) == 0 or y.iloc[tr_idx].nunique() < 2:
            continue
        m = novo_modelo(C).fit(X.iloc[tr_idx], y.iloc[tr_idx])
        proba.iloc[te_idx] = m.predict_proba(X.iloc[te_idx])[:, 1]
    return proba


# ----------------------------------------------------------------------------- avaliacao
def avaliar(y: pd.Series, p: pd.Series) -> dict:
    """O modelo acerta? Compara com o acaso e com 'sempre apostar no lado mais comum'."""
    d = pd.concat([y, p], axis=1, keys=["y", "p"]).dropna()
    pred = (d["p"] > 0.5).astype(float)
    acertos = int((pred == d["y"]).sum())
    n = len(d)
    base_up = d["y"].mean()
    teste = binomtest(acertos, n, max(base_up, 1 - base_up), alternative="greater")
    return {
        "n_previsoes": n,
        "acerto": acertos / n,
        "baseline_lado_mais_comum": max(base_up, 1 - base_up),
        "p_valor_vs_baseline": teste.pvalue,        # < 0.05 = acerto dificilmente e sorte
        "auc": roc_auc_score(d["y"], d["p"]),        # 0.5 = nenhum poder preditivo
        "brier": brier_score_loss(d["y"], d["p"]),   # menor e melhor (0.25 = chute 50%)
    }


def acerto_por_confianca(y: pd.Series, p: pd.Series, bins=(0.5, 0.52, 0.54, 0.56, 0.60, 1.0)) -> pd.DataFrame:
    """Acerto por faixa de confianca |p-0.5|. Se o modelo presta, acerto sobe com a confianca."""
    d = pd.concat([y, p], axis=1, keys=["y", "p"]).dropna()
    d["conf"] = np.maximum(d["p"], 1 - d["p"])
    d["acertou"] = ((d["p"] > 0.5) == (d["y"] == 1)).astype(float)
    d["faixa"] = pd.cut(d["conf"], list(bins), include_lowest=True)
    return d.groupby("faixa", observed=True)["acertou"].agg(n="count", acerto="mean").round(3)


# ----------------------------------------------------------------------------- backtest
def posicao(p: pd.Series, limiar=0.55, long_only=False) -> pd.Series:
    pos = pd.Series(0.0, index=p.index)
    pos[p > limiar] = 1.0
    if not long_only:
        pos[p < 1 - limiar] = -1.0
    return pos.where(p.notna())


def backtest(ret: pd.Series, pos: pd.Series, custo_bps=2.0) -> pd.DataFrame:
    """ret = retorno diario da serie; pos[t] vale para o retorno de t+1.
    custo_bps cobra por unidade de posicao negociada (comissao + slippage). ~2 bps ~ 1/5 de tick em ZS."""
    d = pd.concat([ret.shift(-1).rename("ret_next"), pos.rename("pos")], axis=1).dropna()
    giro = d["pos"].diff().abs().fillna(d["pos"].abs())
    d["pnl"] = d["pos"] * d["ret_next"] - giro * custo_bps / 1e4
    d["bh"] = d["ret_next"]                                    # comprar e segurar (referencia)
    d["equity"] = (1 + d["pnl"]).cumprod()
    d["equity_bh"] = (1 + d["bh"]).cumprod()
    return d


def metricas(bt: pd.DataFrame) -> dict:
    def sharpe(x):
        return float(x.mean() / x.std() * np.sqrt(252)) if x.std() > 0 else np.nan

    def maxdd(eq):
        return float((eq / eq.cummax() - 1).min())

    em = bt["pos"] != 0
    return {
        "dias": len(bt),
        "dias_posicionado": int(em.sum()),
        "retorno_total": float(bt["equity"].iloc[-1] - 1),
        "sharpe": sharpe(bt["pnl"]),
        "max_drawdown": maxdd(bt["equity"]),
        "acerto_nos_trades": float((bt.loc[em, "pnl"] > 0).mean()) if em.any() else np.nan,
        "buy_hold_retorno": float(bt["equity_bh"].iloc[-1] - 1),
        "buy_hold_sharpe": sharpe(bt["bh"]),
        "buy_hold_max_dd": maxdd(bt["equity_bh"]),
    }


# ----------------------------------------------------------------------------- paper trading
LEDGER_COLS = ["signal_date", "contract", "p_up", "side", "entry_px", "exit_date", "exit_px",
               "up_real", "acertou_direcao", "pnl_usd", "status"]


def ler_ledger(path: Path = LEDGER) -> pd.DataFrame:
    if Path(path).exists():
        return pd.read_csv(path, dtype={"exit_date": "object"})
    return pd.DataFrame(columns=LEDGER_COLS)


def sinal_de_hoje(feat: pd.DataFrame, y: pd.Series, C=0.1, janela=None) -> float:
    """Treina com tudo que ja tem resposta conhecida e preve a ultima linha (hoje)."""
    ok = feat.notna().all(axis=1)
    treino = ok & y.notna()
    if janela:
        treino &= pd.Series(np.arange(len(feat)) >= len(feat) - janela, index=feat.index)
    m = novo_modelo(C).fit(feat[treino], y[treino])
    return float(m.predict_proba(feat.iloc[[-1]])[:, 1][0])


def paper_step(precos: pd.DataFrame, p_hoje: float, limiar=0.55, long_only=False,
               contratos=1, custo_usd=25.0, path: Path = LEDGER) -> pd.DataFrame:
    """Um passo diario do paper trading. Rode DEPOIS do fechamento, com os precos ja atualizados.

    1) Resolve sinais abertos cujo proximo pregao ja existe (preco de saida = fechamento do MESMO contrato).
    2) Registra o sinal de hoje (entrada = fechamento de hoje), se ainda nao foi registrado.

    precos: DataFrame long com date, contract, close  (use serie_continua para a frente + contratos)
    custo_usd: custo ida-e-volta por contrato (comissao + slippage); so cobrado quando ha posicao.
    """
    led = ler_ledger(path)
    px = precos.pivot_table(index="date", columns="contract", values="close", aggfunc="last").sort_index()
    datas = list(px.index)

    # 1) resolver abertos
    for i, row in led[led["status"] == "aberto"].iterrows():
        if row["signal_date"] not in px.index or row["contract"] not in px.columns:
            continue
        pos_i = datas.index(row["signal_date"])
        if pos_i + 1 >= len(datas):
            continue                                                    # ainda sem o dia seguinte
        d_exit = datas[pos_i + 1]
        exit_px = px.at[d_exit, row["contract"]]
        if pd.isna(exit_px):
            continue
        up = float(exit_px > row["entry_px"])
        led.loc[i, ["exit_date", "exit_px", "up_real", "status"]] = [d_exit, exit_px, up, "fechado"]
        led.loc[i, "acertou_direcao"] = float((row["p_up"] > 0.5) == (up == 1))
        bruto = row["side"] * (exit_px - row["entry_px"]) * USD_PER_CENT * contratos
        led.loc[i, "pnl_usd"] = bruto - (custo_usd * contratos if row["side"] != 0 else 0.0)

    # 2) sinal de hoje
    hoje = datas[-1]
    if hoje not in set(led["signal_date"]):
        contrato = precos.sort_values("date").iloc[-1]["contract"]
        side = 1 if p_hoje > limiar else (0 if long_only else -1) if p_hoje < 1 - limiar else 0
        novo = {"signal_date": hoje, "contract": contrato, "p_up": round(p_hoje, 4), "side": side,
                "entry_px": px.at[hoje, contrato], "exit_date": None, "exit_px": np.nan,
                "up_real": np.nan, "acertou_direcao": np.nan, "pnl_usd": np.nan, "status": "aberto"}
        led = pd.concat([led, pd.DataFrame([novo])], ignore_index=True)

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    led.to_csv(path, index=False)
    return led


def relatorio_paper(led: pd.DataFrame) -> dict:
    f = led[led["status"] == "fechado"]
    if f.empty:
        return {"sinais_fechados": 0}
    t = f[f["side"] != 0]
    n, ac = len(f), int(f["acertou_direcao"].sum())
    out = {
        "sinais_fechados": n,
        "acerto_direcao": ac / n,
        "p_valor_vs_acaso_50%": binomtest(ac, n, 0.5, alternative="greater").pvalue,
        "trades": len(t),
        "acerto_nos_trades": float((t["pnl_usd"] > 0).mean()) if len(t) else np.nan,
        "pnl_total_usd": float(f["pnl_usd"].sum()),
        "pnl_medio_por_trade_usd": float(t["pnl_usd"].mean()) if len(t) else np.nan,
    }
    return out
