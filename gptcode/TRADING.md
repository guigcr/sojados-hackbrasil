# Trading Engine — soja CBOT (ZS)

Este módulo acrescenta um backtest de futuros baseado em barras de **contratos individuais**. Ele reutiliza o coletor `modelos.mercado.cbot_data` e a série contínua apenas para produzir sinais; o cálculo financeiro usa OHLC do contrato efetivamente mantido.

## Regras temporais

1. O sinal é calculado após o fechamento da data `T`.
2. A ordem só pode ser executada na abertura da próxima sessão existente no calendário de barras.
3. A posição anterior é marcada do fechamento anterior até a abertura atual.
4. Alterações de lado, quantidade ou vencimento fecham a posição anterior e abrem a nova na abertura.
5. A posição atual é marcada da abertura ao fechamento.
6. Posições e P&L são calculados por contrato. O motor falha explicitamente se faltar a barra necessária para executar ou marcar uma posição; não interpola preços.

## Especificação ZS

O contrato CBOT Soybean tem 5.000 bushels. Como os preços são cotados em centavos de USD por bushel, um movimento de 1,00 na cotação equivale a US$ 50 por contrato. Com tick de 0,25, o valor do tick é US$ 12,50.

A comissão e o slippage variam por corretora, rota, liquidez e período. Por isso, os padrões são zero e **não devem ser interpretados como custos reais**. Para uma avaliação séria, passe as taxas verificadas da corretora/bolsa e rode cenários de slippage. A margem também precisa ser informada; sem ela, o motor não estima utilização de margem. Esta versão calcula margem informativa, mas ainda não simula chamadas de margem ou liquidação forçada.

## Preparar dependências

Na pasta `site`, instale os pacotes de `previsao/requirements.txt` em seu ambiente Python.

## Executar

Por padrão, o CLI usa o arquivo de contratos do próprio Mirror Market (`estratégias/Mirror-Market/data/history/contract_bars.csv`) e filtra `commodity=Soybeans`. Também aceita `--source cbot` para o cache local de `cbot_data.py` ou `--source csv` para um arquivo normalizado.

```bash
cd previsao
python -m modelos.mercado.trading.cli \
  --source mirror \
  --strategy trend \
  --short-window 50 \
  --long-window 200 \
  --capital 100000 \
  --contracts 1 \
  --commission-per-side 2.50 \
  --slippage-ticks 1 \
  --output saidas/backtest_zs
```

Para a regressão logística existente em `quant_zs.py` (probabilidades históricas walk-forward):

```bash
cd previsao
python -m modelos.mercado.trading.cli \
  --strategy logistic \
  --threshold 0.55 \
  --min-train 126 \
  --walk-forward-step 21 \
  --commission-per-side 2.50 \
  --slippage-ticks 1
```

Para Mean Reversion:

```bash
cd previsao
python -m modelos.mercado.trading.cli \
  --strategy mean-reversion \
  --mean-window 20 \
  --entry-z 2.0 \
  --commission-per-side 2.50 \
  --slippage-ticks 1
```

O cache precisa existir: execute `python modelos/mercado/cbot_data.py` a partir de `previsao` para atualizá-lo. A coleta depende de acesso às fontes externas e pode falhar por indisponibilidade ou bloqueio; isso não impede o motor de ler um CSV já armazenado.

## Arquivos produzidos

- `signals.csv`: sinais gerados no fechamento, com contrato escolhido naquele momento.
- `fills.csv`: aberturas e fechamentos simulados na próxima abertura.
- `daily.csv`: P&L overnight, intraday, custos, equity e margem informativa.
- `summary.json`: métricas da estratégia, benchmark comprado no contrato-front, período, fonte e hipóteses da simulação.
- `benchmark_daily.csv` e `benchmark_fills.csv`: evolução do benchmark com a mesma execução e custos.

## Limitações declaradas desta primeira versão

- Frequência diária; sem execução intraday ou modelagem de fila no book.
- Um instrumento (ZS) e uma posição direcional por vez.
- Quantidade fixa inteira; sem sizing por volatilidade ou orçamento de risco.
- A regra de vencimento é a seleção de contrato da `serie_continua` no fechamento do sinal. A ordem desse sinal é executada no dia seguinte nesse contrato. Isso é deliberadamente diferente de escolher o contrato pelo volume do próprio dia de execução, que ainda não estaria conhecido na abertura.
- Margem é exibida se fornecida, mas não existe chamada de margem/forced liquidation.
- Não envia ordens reais e não substitui homologação de dados, corretora ou modelo operacional.
- O primeiro e último pontos do histórico podem produzir retornos incompletos; o motor não inventa observações anteriores ao início do CSV.
- Resultados históricos não garantem desempenho futuro. Parâmetros devem ser definidos no treino/validação e avaliados uma única vez em teste final intocado.

## Testes

A partir da pasta `previsao`:

```bash
python -m pytest tests -q
```
