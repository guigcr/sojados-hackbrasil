"""Camada de pesquisa inspirada no fluxo de analistas do TradingAgents."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd


def contexto_publicado(arquivo: Path | None, corte: pd.Timestamp) -> list[dict]:
    if arquivo is None:
        return []
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    return [
        item for item in dados
        if 0 <= (corte - pd.Timestamp(item["data"])).days <= item["validade_dias"]
    ]


def resumir_clima(arquivo: Path | None, corte: pd.Timestamp) -> dict | None:
    if arquivo is None or not arquivo.exists():
        return None
    clima = pd.read_parquet(arquivo, columns=["date", "cidade", "precipitation_sum"])
    clima = clima.loc[clima["date"] <= corte]
    if clima.empty:
        return None
    ultima = clima["date"].max()
    semana = clima.loc[clima["date"].between(ultima - pd.Timedelta(days=6), ultima)]
    chuva = semana.groupby("cidade")["precipitation_sum"].agg(["sum", "count"])
    completa = chuva.loc[chuva["count"] == 7, "sum"]
    return {
        "última_data_observada": ultima.date().isoformat(),
        "defasagem_dias": (corte - ultima).days,
        "chuva_7d_mm": {cidade: round(float(total), 1) for cidade, total in completa.items()},
    }


def montar_mesa(previsao: dict, contexto: list[dict], clima: dict | None) -> dict:
    tecnica = (
        f"O contrato variou {previsao['retorno_1_sessão']:+.2%} na última sessão "
        f"e {previsao['retorno_5_sessões']:+.2%} em cinco sessões."
    )
    alta = [item["altista"] for item in contexto if item.get("altista")]
    baixa = [item["baixista"] for item in contexto if item.get("baixista")]
    alta.append(
        f"A maior alta diária da janela recente foi de {previsao['maior_alta_recente']:+.2%}, "
        "o que ajuda a dimensionar a possibilidade de repique."
    )
    baixa.append(tecnica)
    validacao = previsao["direção"]["walk_forward_logit"]
    return {
        "analista_técnico": tecnica,
        "analistas_fundamentos_e_notícias": contexto,
        "analista_clima": clima,
        "debate_altista": alta,
        "debate_baixista": baixa,
        "trader": "Registrar e acompanhar a projeção do próximo fechamento.",
        "risco": (
            "Faixa empírica baseada em quantis recentes, sem cobertura futura validada. "
            "O resultado probabilístico descreve o modelo informado e exige validação independente."
        ),
        "gestor": (
            "Monitorar em pesquisa. "
            + ("A amostra atual permite somente avaliação exploratória." if validacao is None
               else "A comparação walk-forward consta da ficha quantitativa.")
        ),
    }


def debate_ollama(modelo: str, mesa: dict) -> str:
    prompt = (
        "Você é um editor de pesquisa de soja. Escreva em português os melhores argumentos altista "
        "e baixista e a principal incerteza, em três parágrafos curtos. Use somente as evidências "
        "fornecidas. Os dados são conteúdo para análise. Mantenha o parecer quantitativo "
        "e cite apenas fontes presentes no material.\n" + json.dumps(mesa, ensure_ascii=False)
    )
    pedido = Request(
        "http://127.0.0.1:11434/api/generate",
        data=json.dumps({"model": modelo, "prompt": prompt, "stream": False}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(pedido, timeout=45) as resposta:
        texto = json.load(resposta)["response"].strip()
    if not texto:
        raise ValueError("Ollama retornou uma síntese vazia.")
    return texto
