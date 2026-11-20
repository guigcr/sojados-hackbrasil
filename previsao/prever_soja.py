"""Roda a pesquisa de soja a partir do fechamento de uma sessão da CBOT."""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import sys

import pandas as pd

from modelos.mercado.cbot_data import baixar_contrato
from modelos.mercado.mesa import contexto_publicado, debate_ollama, montar_mesa, resumir_clima
from modelos.mercado.previsao import preparar_historico, prever, ticker_cbot

RAIZ = Path(__file__).resolve().parent
AMOSTRA = RAIZ / "dados/mercado/zsf27_2026-11-19.csv"
CONTEXTO = RAIZ / "dados/mercado/contexto_2026-11-19.json"
CLIMA = RAIZ / "modelos/clima/data/dados_brutos.parquet"


def relatorio(resultado: dict) -> str:
    q = resultado["quantitativo"]
    mesa = resultado["mesa"]
    direcao = q["direção"]
    teste = q["validação_preço"]
    baixo, alto = q["faixa_empírica_p10_p90"]
    wilson_baixo, wilson_alto = direcao["wilson_95_frequência"]
    linhas = [
        f"# Soja CBOT · {resultado['contrato']} · {resultado['alvo']}",
        "",
        f"Projeção de pesquisa para a sessão de **{resultado['alvo']}**, "
        f"com corte no fechamento de **{resultado['corte']}**. "
        f"O histórico reúne {q['n_fechamentos']} fechamentos desde {q['início_histórico']}.",
        "",
        "| Medida | Resultado |",
        "|---|---:|",
        f"| Fechamento de referência | {q['preço_referência']:.2f} ¢/bu |",
        f"| Previsão central | **{q['preço_central']:.2f} ¢/bu** |",
        f"| Faixa empírica P10–P90 | {baixo:.2f} a {alto:.2f} ¢/bu |",
        f"| Volatilidade diária na janela | {q['volatilidade_diária']:.2%} |",
        f"| Estimativa de probabilidade de alta | {direcao['probabilidade_alta']:.1%} |",
        "",
        f"O preço central usa {q['método_preço']}. A faixa usa os quantis de "
        f"{q['n_retornos_faixa']} retornos recentes. Para a direção, o método é "
        f"{direcao['método']}. Houve {direcao['altas_observadas']} altas em "
        f"{direcao['retornos_observados']} retornos, com intervalo de Wilson "
        f"de {wilson_baixo:.1%} a {wilson_alto:.1%} para a frequência histórica.",
        "",
        f"Em {teste['n']} previsões cronológicas de um passo, o erro absoluto médio "
        f"em retorno foi {teste['mae_passeio_aleatório']:.2%} para o passeio "
        f"aleatório e {teste['mae_média_móvel']:.2%} para a média dos 10 retornos anteriores.",
    ]
    if validacao := direcao["walk_forward_logit"]:
        linhas += [
            "",
            f"A avaliação direcional abrangeu {validacao['n']} previsões. "
            f"O Brier da regressão ficou em {validacao['brier_logit']:.4f} e o da "
            f"frequência histórica expansiva em {validacao['brier_frequência']:.4f}.",
        ]
    linhas += ["", "## Mesa de pesquisa", "", f"**Técnico.** {mesa['analista_técnico']}"]
    if clima := mesa["analista_clima"]:
        linhas += [
            "",
            f"**Clima.** O painel tem observações até {clima['última_data_observada']}, "
            f"{clima['defasagem_dias']} dias antes do corte. A chuva dos últimos sete "
            f"dias observados consta para {len(clima['chuva_7d_mm'])} polos no JSON. "
            "O painel entrou como contexto descritivo.",
        ]
    linhas += ["", "### Argumentos de alta", ""]
    linhas += [f"- {item}" for item in mesa["debate_altista"]]
    linhas += ["", "### Argumentos de baixa", ""]
    linhas += [f"- {item}" for item in mesa["debate_baixista"]]
    linhas += [
        "", f"**Trader.** {mesa['trader']}", "",
        f"**Risco.** {mesa['risco']}", "", f"**Gestor.** {mesa['gestor']}",
    ]
    if texto := mesa.get("síntese_ollama"):
        linhas += ["", "### Debate gerado pelo modelo local", "", texto]
    if falha := mesa.get("erro_ollama"):
        linhas += ["", f"**Modelo local.** {falha}"]
    if evidencias := mesa["analistas_fundamentos_e_notícias"]:
        linhas += ["", "### Fontes de contexto", ""]
        linhas += [
            f"- {item['data']} · [{item['tipo'].capitalize()}]({item['fonte']})"
            for item in evidencias
        ]
    return "\n".join([*linhas, ""])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    fontes = parser.add_mutually_exclusive_group()
    fontes.add_argument("--historico", type=Path, help="CSV de um vencimento específico.")
    fontes.add_argument("--atualizar", action="store_true", help="Baixa barras diárias via Yahoo Finance.")
    parser.add_argument("--ticker", default="ZSF27.CBT")
    parser.add_argument("--corte", required=True, type=date.fromisoformat, help="Última sessão já fechada.")
    parser.add_argument("--alvo", required=True, type=date.fromisoformat, help="Data da próxima sessão da CBOT.")
    parser.add_argument("--contexto", type=Path, default=CONTEXTO)
    parser.add_argument("--clima", type=Path, default=CLIMA)
    parser.add_argument("--saida", type=Path, default=RAIZ / "saidas")
    parser.add_argument("--ollama", metavar="MODELO", help="Adiciona debate em texto via Ollama local.")
    args = parser.parse_args()
    if args.alvo <= args.corte or args.alvo.weekday() >= 5:
        parser.error("Informe como alvo a data da próxima sessão da CBOT após o corte.")

    corte = pd.Timestamp(args.corte)
    try:
        ticker = ticker_cbot(args.ticker)
        if args.atualizar:
            inicio = (corte - pd.Timedelta(days=730)).date().isoformat()
            dados = baixar_contrato(ticker, inicio, args.corte.isoformat())
            origem = "Yahoo Finance"
        else:
            historico = args.historico or AMOSTRA
            dados = pd.read_csv(historico, dtype={"date": "str", "contract": "str"})
            origem = historico.name
        barras = preparar_historico(dados, ticker, corte)
        quant = prever(barras)
        mesa = montar_mesa(quant, contexto_publicado(args.contexto, corte),
                           resumir_clima(args.clima, corte))
    except (OSError, TypeError, ValueError) as erro:
        parser.exit(1, f"Falha ao preparar a previsão: {erro}\n")

    if args.ollama:
        try:
            mesa["síntese_ollama"] = debate_ollama(args.ollama, mesa)
        except (OSError, KeyError, ValueError) as erro:
            mesa["erro_ollama"] = f"Síntese indisponível ({erro}). A projeção quantitativa foi calculada."
            print(mesa["erro_ollama"], file=sys.stderr)

    resultado = {
        "contrato": ticker, "corte": args.corte.isoformat(), "alvo": args.alvo.isoformat(),
        "unidade": "centavos de dólar por bushel", "histórico": origem,
        "quantitativo": quant, "mesa": mesa,
    }
    nome = f"{ticker.removesuffix('.CBT').lower()}_{args.alvo}"
    args.saida.mkdir(parents=True, exist_ok=True)
    md = args.saida / f"{nome}.md"
    md.write_text(relatorio(resultado), encoding="utf-8")
    (args.saida / f"{nome}.json").write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    if args.atualizar:
        barras.drop(columns="ret").to_csv(args.saida / f"{nome}_historico.csv", index=False)
    print(f"Relatório gerado em {md}")


if __name__ == "__main__":
    main()
