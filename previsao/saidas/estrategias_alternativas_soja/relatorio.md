# Estratégias alternativas de soja — métricas separadas

O teste principal mantém o acerto direcional diário t+1→t+2. Um teste paralelo mede operações swing fechadas com lucro líquido. Essas taxas não são intercambiáveis. O período final 2020–março/2024 já foi consultado antes; esta pesquisa não confirma desempenho prospectivo.

Foram definidos 21 candidatos diários e 8 configurações swing antes do cálculo, além dos 84 candidatos anteriores.

## Escolhas feitas usando apenas 2016–2019

Direcional diário: **breakout_120**, final 52.94%, 378/714 acertos, cobertura 67.9%.
Nenhuma configuração swing cumpriu os critérios de seleção na validação: 60% de operações lucrativas, pelo menos 50 operações, PF>1 e Sharpe positivo.

Critérios históricos swing na amostra final: **não atingidos**. Isso não é uma confirmação de 60% de direção diária.

## Todas as configurações swing

| Regra | Vitória validação | PF validação | Sharpe validação | Vitória final após custos | N final | PF final | Sharpe final | Expectativa por operação |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| carry_tp0.5_sl1.5 | 55.05% | 0.80 | -0.65 | 58.45% | 219 | 1.16 | 0.44 | US$ 78.78 |
| carry_tp0.5_sl2.5 | 59.65% | 0.78 | -0.64 | 66.49% | 191 | 1.25 | 0.60 | US$ 126.38 |
| carry_tp0.75_sl1.5 | 55.91% | 0.86 | -0.44 | 56.52% | 207 | 1.07 | 0.19 | US$ 36.00 |
| carry_tp0.75_sl2.5 | 58.33% | 0.76 | -0.67 | 66.09% | 174 | 1.27 | 0.61 | US$ 141.53 |
| trend_tp0.5_sl1.5 | 50.79% | 0.70 | -1.04 | 55.25% | 219 | 0.92 | -0.26 | US$ -45.55 |
| trend_tp0.5_sl2.5 | 54.04% | 0.65 | -1.09 | 62.57% | 187 | 1.04 | 0.10 | US$ 22.03 |
| trend_tp0.75_sl1.5 | 52.22% | 0.77 | -0.76 | 52.68% | 205 | 0.85 | -0.47 | US$ -90.70 |
| trend_tp0.75_sl2.5 | 53.38% | 0.61 | -1.17 | 61.58% | 177 | 1.04 | 0.10 | US$ 21.81 |

## Estratégias diárias

| Regra | Acerto validação | Acerto final | N final | Cobertura | Sharpe líquido |
|---|---:|---:|---:|---:|---:|
| seasonal_month_0.55 | 41.67% | 54.65% | 86 | 8.2% | 0.28 |
| seasonal_month_0.6 | sem amostra | sem amostra | 0 | 0.0% | 0.00 |
| seasonal_month_0.65 | sem amostra | sem amostra | 0 | 0.0% | 0.00 |
| seasonal_weekday_0.55 | sem amostra | sem amostra | 0 | 0.0% | 0.00 |
| seasonal_weekday_0.6 | sem amostra | sem amostra | 0 | 0.0% | 0.00 |
| seasonal_weekday_0.65 | sem amostra | sem amostra | 0 | 0.0% | 0.00 |
| seasonal_month_weekday_0.55 | 49.33% | 53.37% | 371 | 35.3% | 0.06 |
| seasonal_month_weekday_0.6 | 43.37% | 53.97% | 63 | 6.0% | 0.30 |
| seasonal_month_weekday_0.65 | 33.33% | sem amostra | 0 | 0.0% | 0.00 |
| breakout_20 | 48.19% | 51.31% | 686 | 65.2% | 0.44 |
| breakout_20_lowvol | 47.77% | 50.87% | 401 | 38.1% | 0.32 |
| breakout_60 | 49.62% | 53.15% | 745 | 70.8% | 0.72 |
| breakout_60_lowvol | 48.62% | 52.54% | 394 | 37.5% | 0.20 |
| breakout_120 | 51.65% | 52.94% | 714 | 67.9% | 0.68 |
| breakout_120_lowvol | 53.12% | 52.64% | 397 | 37.7% | 0.32 |
| trend_pullback_0.5 | 50.78% | 52.69% | 279 | 26.5% | -0.17 |
| trend_pullback_1.0 | 54.26% | 52.48% | 141 | 13.4% | -0.54 |
| trend_pullback_1.5 | 56.92% | 53.45% | 58 | 5.5% | 0.11 |
| carry_trend_agreement | 48.26% | 54.98% | 733 | 69.7% | 0.94 |
| carry_trend_power_0.5 | 48.41% | 55.23% | 621 | 59.0% | 0.91 |
| carry_trend_power_1.0 | 49.03% | 55.49% | 537 | 51.0% | 0.92 |

## Como o swing é simulado

- Uma posição por vez. A direção vem de carry ou tendência 32/128, sem escolher a direção depois de observar o resultado.
- Entrada no fechamento seguinte ao sinal. Alvo de 0,5 ou 0,75 volatilidade diária; stop de 1,5 ou 2,5 volatilidades. Após dez sessões surge um sinal de saída por tempo, executado no fechamento seguinte: até onze sessões de posição.
- Um alvo ou stop observado no fechamento gera saída somente no fechamento seguinte. Portanto, alvo tocado não garante que a operação termine lucrativa.
- Não há máximas/mínimas intradiárias inventadas. Gaps e reversões entre gatilho e execução entram no lucro/prejuízo realizado.
- A volatilidade e as distâncias são fixadas na decisão; a quantidade fica fixa na entrada, respeitando o teto nocional pelo preço observado nessa entrada. Custos de entrada, saída, rolagem e liquidação final são cobrados.
- As posições são fracionárias, sobre capital inicial fixo de US$100 mil e orçamento de risco anual de US$10 mil, com teto nocional de 2x na entrada. Não se modelam margem, impostos ou remuneração do colateral.
- O diário de P&L reconcilia com a soma dos resultados líquidos das operações. Operação sem lucro após custos não é uma vitória.
- Alvos menores que stops podem elevar a taxa de vitória e simultaneamente piorar a expectativa. Avalie PF, perda média, ganho médio e expectativa, não só o percentual.
- Wilson é uma aproximação para a proporção. O JSON também traz bootstrap em blocos de 21 sessões dos eventos de encerramento, para refletir dependência temporal; nenhum intervalo corrige todas as tentativas acumuladas.
- A amostra termina em 28/03/2024. Percentuais históricos não são probabilidades calibradas para o contrato atual em 2026. Nenhum sinal ao vivo foi substituído.

## Reproduzir

```bash
python3 previsao/estrategias_alternativas_soja.py
python3 -m unittest discover -s previsao/tests -p 'test_estrategias_alternativas.py'
```

Referências: https://www.cmegroup.com/education/courses/introduction-to-grains-and-oilseeds/understanding-seasonality-in-grains
https://www.cmegroup.com/education/courses/building-a-trade-plan/risk-management-and-your-trade-plan
