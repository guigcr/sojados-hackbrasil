"""Previsão para o próximo fechamento de um vencimento de soja na CBOT."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy.stats import binomtest

from .quant_zs import make_features, make_target, novo_modelo, walk_forward

MIN_RETORNOS = 15
MIN_TREINO = 126
MIN_TESTE = 30


def ticker_cbot(ticker: str) -> str:
    ticker = ticker.strip().upper().removesuffix(".CBT")
    if not re.fullmatch(r"ZS[FHKNQUX][0-9]{2}", ticker):
        raise ValueError("Informe um vencimento, por exemplo ZSF27.CBT.")
    return ticker + ".CBT"


def preparar_historico(barras: pd.DataFrame, ticker: str, corte: pd.Timestamp) -> pd.DataFrame:
    obrigatorias = {"date", "contract", "close"}
    if faltam := obrigatorias.difference(barras.columns):
        raise ValueError("Colunas ausentes no histórico: " + ", ".join(sorted(faltam)))
    barras = barras.copy()
    barras["date"] = pd.to_datetime(barras["date"], format="%Y-%m-%d", errors="raise")
    if barras["date"].isna().any():
        raise ValueError("Todas as barras precisam ter uma data.")
    barras = barras.loc[barras["date"] <= corte].sort_values("date").reset_index(drop=True)
    if barras.empty or barras["date"].iloc[-1] != corte:
        ultimo = "nenhum" if barras.empty else barras["date"].iloc[-1].date().isoformat()
        raise ValueError(f"Histórico sem barra fechada no corte {corte.date()}. Último dado: {ultimo}.")
    if barras["date"].duplicated().any():
        raise ValueError("As datas do histórico precisam ser únicas.")
    if barras["contract"].isna().any():
        raise ValueError("Todas as barras precisam identificar o contrato.")
    if set(barras["contract"].map(ticker_cbot)) != {ticker}:
        raise ValueError("O histórico precisa conter somente o vencimento solicitado.")
    for coluna in ("close", "high", "low"):
        if coluna in barras:
            barras[coluna] = pd.to_numeric(barras[coluna], errors="raise")
    fechamento = barras["close"]
    if not (np.isfinite(fechamento) & fechamento.gt(0)).all():
        raise ValueError("Todos os fechamentos precisam ser finitos e positivos.")
    if len(barras) <= MIN_RETORNOS:
        raise ValueError(f"São necessários pelo menos {MIN_RETORNOS + 1} fechamentos.")
    barras["ret"] = fechamento.pct_change(fill_method=None)
    return barras


def probabilidade_direcional(barras: pd.DataFrame) -> dict:
    # No fechamento t, a última etiqueta disponível é o retorno observado em t,
    # que pertence à linha de features de t-1.
    retorno = barras["ret"]
    alvo = make_target(barras)
    contagem = retorno.notna().cumsum()
    frequencia = (retorno.gt(0).cumsum() + 1) / (contagem + 2)
    altas = int(retorno.gt(0).sum())
    n = int(retorno.count())
    wilson = binomtest(altas, n).proportion_ci(method="wilson")
    resultado = {
        "método": "frequência histórica suavizada (Beta 1,1)",
        "probabilidade_alta": float(frequencia.iloc[-1]),
        "altas_observadas": altas,
        "retornos_observados": n,
        "wilson_95_frequência": [float(wilson.low), float(wilson.high)],
        "walk_forward_logit": None,
    }
    if n < MIN_TREINO + MIN_TESTE:
        return resultado
    features = make_features(barras)
    validas = features.notna().all(axis=1)
    treino = validas & alvo.notna()
    if not validas.iloc[-1] or treino.sum() < MIN_TREINO or alvo[treino].nunique() < 2:
        return resultado
    oos = walk_forward(features, alvo, min_train=MIN_TREINO, step=21)
    mascara = oos.notna() & alvo.notna()
    if mascara.sum() < MIN_TESTE:
        return resultado
    brier = float(((oos[mascara] - alvo[mascara]) ** 2).mean())
    brier_ref = float(((frequencia[mascara] - alvo[mascara]) ** 2).mean())
    resultado["walk_forward_logit"] = {
        "n": int(mascara.sum()), "brier_logit": brier, "brier_frequência": brier_ref,
    }
    if brier < brier_ref:
        modelo = novo_modelo().fit(features[treino], alvo[treino])
        resultado["método"] = "regressão logística por indicadores de mercado"
        resultado["probabilidade_alta"] = float(modelo.predict_proba(features.iloc[[-1]])[0, 1])
    return resultado


def prever(barras: pd.DataFrame) -> dict:
    close = barras["close"]
    retorno = barras["ret"]
    recente = retorno.tail(60).dropna()
    referencia = float(close.iloc[-1])
    limites = recente.quantile([0.1, 0.9])
    # Comparação pareada entre passeio aleatório e média móvel de retornos.
    # Em t só entram os dez retornos que já se realizaram até o fechamento de t.
    previsto = retorno.rolling(10).mean()
    realizado = retorno.shift(-1)
    avaliacao = previsto.notna() & realizado.notna()
    return {
        "início_histórico": barras["date"].iloc[0].date().isoformat(),
        "n_fechamentos": len(barras),
        "preço_referência": referencia,
        "preço_central": referencia,
        "método_preço": "passeio aleatório (retorno central de 0%)",
        "faixa_empírica_p10_p90": [float(referencia * (1 + q)) for q in limites],
        "n_retornos_faixa": len(recente),
        "volatilidade_diária": float(recente.std()),
        "retorno_1_sessão": float(retorno.iloc[-1]),
        "retorno_5_sessões": float(referencia / close.iloc[-6] - 1),
        "maior_alta_recente": float(recente.max()),
        "validação_preço": {
            "n": int(avaliacao.sum()),
            "mae_passeio_aleatório": float(realizado[avaliacao].abs().mean()),
            "mae_média_móvel": float((realizado[avaliacao] - previsto[avaliacao]).abs().mean()),
        },
        "direção": probabilidade_direcional(barras),
    }
