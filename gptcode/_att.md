# Pesquisa quantitativa de soja

Previsão para o próximo fechamento de um vencimento da soja na CBOT. A análise combina previsão e validação quantitativas com leitura técnica, fundamentos, notícias, clima e argumentos de alta e baixa, seguindo a estrutura do guia [TradingAgents](https://github.com/TauricResearch/TradingAgents).

| Caminho | Conteúdo |
|---|---|
| `prever_soja.py` | Entrada única para gerar o boletim e o JSON |
| `modelos/mercado/` | Previsão de futuros, debate e coletores brasileiros e CBOT |
| `modelos/clima/` | Pipeline já existente para anomalias térmicas e seus dados e artefatos |
| `dados/mercado/` | Histórico verificado, contexto com datas de publicação e fontes |
| `saidas/` | Relatórios e resultados estruturados por contrato e data |
| `arquivo/` | Notebooks de apoio e, na pasta local, os três ZIPs originais |

## Reproduzir a previsão para 20/11/2026

A partir da raiz da pasta, com Python 3.11 ou superior:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python prever_soja.py --corte 2026-11-19 --alvo 2026-11-20
```

O exemplo usa as 17 barras disponíveis do contrato **ZSF27.CBT**, janeiro de 2027, sem rolagem. Funciona com os arquivos incluídos depois de instalar as dependências. A primeira execução está em [saidas/zsf27_2026-11-20.md](saidas/zsf27_2026-11-20.md).

## Atualizar ou fornecer outro histórico

```bash
python prever_soja.py --ticker ZSF27.CBT --corte AAAA-MM-DD --alvo AAAA-MM-DD --atualizar
python prever_soja.py --ticker ZSF27.CBT --corte AAAA-MM-DD --alvo AAAA-MM-DD --historico caminho.csv
```

Informe a última sessão fechada em `--corte` e a próxima sessão prevista no [calendário da CME](https://www.cmegroup.com/trading-hours.html) em `--alvo`. Na atualização direta, confira se o provedor já publicou o fechamento final antes de rodar. O comando verifica a presença da data de corte nas barras e arquiva a base baixada junto com a saída. O formato do CSV está descrito em [dados/mercado/README.md](dados/mercado/README.md).

Para atualizar notícias e fundamentos, forneça um JSON com o esquema do arquivo de exemplo em `--contexto`. As notícias e os fundamentos entram na interpretação a partir da data de publicação e expiram após o prazo declarado. O clima usa o Parquet local e informa a data da última observação. Nenhuma dessas fontes altera os números do modelo de preço.

## Como a previsão é calculada

- **Preço central.** Usa o último fechamento como projeção para o próximo. O relatório compara o erro absoluto médio desse passeio aleatório com o da média móvel de 10 retornos usando a mesma sequência de previsões cronológicas.
- **Faixa.** Aplica ao último preço os quantis de 10% e 90% dos até 60 retornos recentes. A faixa é descritiva e a cobertura futura ainda precisa ser testada.
- **Direção.** Começa pela frequência suavizada de altas, `(altas + 1) / (observações + 2)`. Com histórico suficiente, a regressão logística do projeto é comparada em walk-forward com a frequência expansiva. A saída usa a regressão quando ela obtém Brier menor em pelo menos 30 previsões avaliadas. Essa comparação serve para seleção, com validação final em uma janela independente ainda pendente.
- **Mesa.** O debate determinístico reúne técnico, fundamentos, notícias e clima, apresenta os dois lados e registra o parecer de pesquisa. Para acrescentar uma síntese de LLM, inicie o Ollama e acrescente `--ollama NOME_DO_MODELO` com um modelo local instalado. A síntese fica em uma seção própria e os cálculos são reproduzíveis sem credencial de API.

O alvo é o futuro da soja em centavos de dólar por bushel. Estimar o preço da saca em reais exigiria também câmbio e uma série de base local para a praça desejada.


## Backtesting de contratos futuros ZS

O diretório `modelos/mercado/trading/` contém um motor de backtesting baseado em contratos individuais, com sinal no fechamento e execução na próxima abertura. Ele calcula P&L por contrato, separa P&L overnight e intraday, cobra comissão e slippage por lado, registra fills, estima margem quando informada e produz métricas diárias. Não envia ordens reais.

O adaptador usa por padrão as barras de soja já armazenadas pelo Mirror Market (`estratégias/Mirror-Market/data/history/contract_bars.csv`). Consulte [TRADING.md](TRADING.md) para a metodologia, hipóteses, limitações e exemplos completos. Exemplo rápido, a partir desta pasta:

```bash
python -m modelos.mercado.trading.cli \
  --source mirror \
  --strategy logistic \
  --capital 100000 \
  --contracts 1 \
  --commission-per-side 2.50 \
  --slippage-ticks 1 \
  --output saidas/backtest_zs
```

A comissão e o slippage do exemplo são parâmetros demonstrativos; substitua pelos custos aplicáveis à sua corretora e teste cenários adversos. A regressão logística e as estratégias Trend/Mean Reversion são candidatas de pesquisa, não recomendações de operação. Rode os testes em `tests/` antes de alterar o motor.
