# Benchmark de estratégias de soja

**Melhor resultado retrospectivo na janela final: Carry da curva. Nenhuma regra promovida ao boletim operacional.**

Escolha entre regras ativas pela validação 2016–2019: Reversão da soja. A escolha pelo desempenho final seria uma nova hipótese de pesquisa, não uma validação independente.
Janela final: 2020-01-01 a 2024-03-28; 1054 sessões comuns.

Resultados em USD, em excesso ao caixa, sobre capital inicial fixo de US$ 100 mil. Meta de risco anual de US$ 10 mil, teto nocional bruto de 2x; contratos fracionários. A referência comprada 1x não tem controle de volatilidade. A meta não garante volatilidade realizada de 10%.

| Estratégia | Sharpe validação | Sharpe final | Retorno anual final | Vol. anual | Drawdown | Custo anual |
|---|---:|---:|---:|---:|---:|---:|
| Carry da curva | -0.05 | 0.98 | 10.28% | 10.44% | -12.48% | 0.35% |
| Tendência + carry (50/50) | -0.36 | 0.98 | 8.62% | 8.79% | -9.40% | 0.23% |
| Tendência EWMAC | -0.63 | 0.73 | 6.91% | 9.42% | -9.79% | 0.16% |
| Soja comprada 1x | 0.03 | 0.51 | 9.38% | 18.46% | -15.88% | 0.11% |
| Soja comprada, alvo vol 10% | 0.15 | 0.50 | 5.37% | 10.65% | -15.21% | 0.10% |
| Par soja/farelo (OLS móvel) | 0.06 | 0.09 | 0.59% | 6.63% | -17.38% | 0.22% |
| Caixa (excesso zero) | 0.00 | 0.00 | 0.00% | 0.00% | 0.00% | 0.00% |
| Boosting, preços + clima (exploratório) | -1.66 | -0.08 | -0.90% | 10.65% | -28.25% | 2.37% |
| Boosting, preços | -0.83 | -0.11 | -1.17% | 10.65% | -27.13% | 2.71% |
| Logística do projeto, limiar 55% | -0.68 | -0.22 | -1.34% | 5.98% | -15.71% | 0.89% |
| Reversão da soja | 0.11 | -1.25 | -10.29% | 8.21% | -47.70% | 0.13% |

## Evidência da escolha

A estratégia foi escolhida por Sharpe líquido na validação, entre regras ativas; caixa, benchmarks comprados e o clima exploratório não concorrem à seleção. Não há ajuste de parâmetros na janela final.
Na janela final, o IC de 95% do Sharpe escolhido é [-2.27, -0.20]. O IC da diferença anual de retorno contra soja comprada com risco alvo é [-31.14%, 0.06%]. Bootstrap circular de blocos de 21 sessões, 2.000 réplicas, seed 42. Não é uma correção por todas as pesquisas feitas anteriormente.

| Estratégia | IC95% Sharpe final | IC95% diferença de retorno anual vs compra com risco alvo |
|---|---:|---:|
| Carry da curva | [-0.02, 2.00] | [-2.48%, 14.30%] |
| Tendência + carry (50/50) | [0.03, 1.94] | [-5.53%, 12.90%] |
| Reversão da soja | [-2.27, -0.20] | [-31.14%, 0.06%] |

A diferença de retorno contra o benchmark inclui zero nos candidatos de carry: esta amostra não estabelece superioridade estatística. A decisão completa e seus motivos estão no JSON.

## Estabilidade por ano

| Ano | Carry | Tendência + carry | Compra com risco alvo |
|---|---:|---:|---:|
| 2020 | 31.66% | 25.00% | 11.72% |
| 2021 | 12.66% | 11.52% | 12.08% |
| 2022 | 10.49% | 8.82% | 10.49% |
| 2023 | -8.76% | -8.15% | -8.76% |
| 2024 (parcial) | -3.05% | -1.16% | -3.05% |

Retornos sobre capital inicial fixo. As maiores diferenças surgem em 2020; carry e a combinação perderam em 2023. O resultado de 2024 cobre apenas janeiro a março.

## Sensibilidade a custos

| Estratégia | Sharpe 0 bps | Sharpe 2 bps | Sharpe 5 bps | Sharpe 10 bps |
|---|---:|---:|---:|---:|
| Carry da curva | 1.01 | 0.98 | 0.94 | 0.88 |
| Tendência + carry (50/50) | 1.00 | 0.98 | 0.95 | 0.89 |
| Tendência EWMAC | 0.75 | 0.73 | 0.71 | 0.68 |
| Soja comprada 1x | 0.51 | 0.51 | 0.50 | 0.49 |
| Soja comprada, alvo vol 10% | 0.51 | 0.50 | 0.49 | 0.47 |
| Par soja/farelo (OLS móvel) | 0.11 | 0.09 | 0.05 | -0.01 |
| Caixa (excesso zero) | 0.00 | 0.00 | 0.00 | 0.00 |
| Boosting, preços + clima (exploratório) | 0.10 | -0.08 | -0.36 | -0.82 |
| Boosting, preços | 0.10 | -0.11 | -0.42 | -0.95 |
| Logística do projeto, limiar 55% | -0.10 | -0.22 | -0.41 | -0.72 |
| Reversão da soja | -1.24 | -1.25 | -1.27 | -1.31 |

0 bps mantém comissão de US$ 2,50 por contrato/lado. O cenário base usa 2 bps nocionais por lado mais comissão; a hipótese é de pesquisa, não uma cotação de execução. Toda mudança de quantidade e rolagem gera custo. Entradas e liquidação final são cobradas.

## Dados e contabilidade

- Seis CSVs locais do pysystemtrade: preços múltiplos e ajustados de SOYBEAN, SOYMEAL e SOYOIL. Hashes SHA-256 no JSON.
- Última linha observada completa por dia útil, sem bfill ou mistura de horários. Datas com preços faltantes são excluídas da grade comum; o movimento até a próxima observação permanece no P&L.
- Variações dos preços ajustados multiplicadas por US$ 50, US$ 100 e US$ 600 por unidade cotada, respectivamente. Nunca se calcula pct_change sobre níveis ajustados potencialmente negativos.
- Cada janela começa em caixa. Sinal no fechamento t, execução presumida no fechamento t+1, primeiro P&L no fechamento t+2. Atraso adicional em atraso_execucao.csv.
- P&L = soma das quantidades mantidas vezes a variação de cada futuro. Beta reestimado não cria lucro; rebalancear o beta gera custo.
- Patrimônio = capital inicial + P&L acumulado. Retorno anual = P&L diário médio / capital inicial × 252. Não há reinvestimento implícito nem juros do colateral.
- Modelos reestimados a cada 21 sessões com apenas etiquetas já realizadas até a data do ajuste; janela máxima de 1.260 observações.
- O holdout é reservado por este script, mas já foi parcialmente explorado nos repositórios estudados; não equivale a um teste prospectivo virgem.

## Estratégias não comparáveis ou bloqueadas

- **Crush verdadeiro:** somente 279 de 1054 sessões (26.5%) têm três contratos de períodos compatíveis na amostra final. Não foi inventado um histórico para completar os vencimentos.
- **Clima:** comparação exploratória com reanálise local, defasada sete dias corridos. Sem vintages históricos, isso não comprova disponibilidade point-in-time nem elimina revisões. Não concorre à recomendação operacional.
- **DeePM:** sem dados licenciados e modelos treinados; não recebeu resultados atribuídos ao paper.
- **CMEOptions, Mirror-Market e monitores:** não possuem um sinal e histórico completo de operações comparável nesta execução.
- **Contrato atual ZSF27:** o CSV do projeto tem 17 barras, insuficientes para validar esta comparação ou extrapolar a escolha para novembro de 2026.

## Previsão de uma sessão: comparação separada

Mesmas features e regressão logística do projeto, treino expansivo, mínimo de 126 amostras e ajuste a cada 21 sessões. Aqui o alvo é a próxima sessão; o teste de negociação acima inclui atraso de execução e usa alvo de duas sessões.

| Janela | N | MAE passeio aleatório | MAE média de 10 retornos | Brier frequência | Brier logística | Brier 50% |
|---|---:|---:|---:|---:|---:|---:|
| validation | 997 | 0.7067% | 0.7496% | 0.2501 | 0.2515 | 0.2500 |
| holdout | 1053 | 0.8211% | 0.8748% | 0.2498 | 0.2504 | 0.2500 |

Menor MAE/Brier é melhor. Retorno ajustado da série histórica é uma proxy de pesquisa; esta avaliação não é um histórico de previsões emitidas do ZSF27.

## Uso no projeto

Manter separado o benchmark de negociação e o de previsão de preço. O passeio aleatório atual prevê retorno central zero; isso não é uma posição comprada automática. Um bom modelo de anomalia térmica também não é, por si, um modelo de retorno da soja.
Comparar o candidato selecionado com caixa e compra com risco alvo, conferir os intervalos e iniciar uma avaliação prospectiva antes de alterar o boletim operacional. Resultado histórico mais alto no holdout, sozinho, não redefine a regra escolhida.

## Reproduzir

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/benchmark_soja.py
python3 -m unittest discover -s previsao/tests -p 'test_benchmark_soja.py'
```

Dependências: requirements-benchmark.txt da pasta previsao. Nenhum download é feito.

## Referências de contrato e disponibilidade

- https://www.cmegroup.com/education/courses/introduction-to-grains-and-oilseeds/grain-and-oilseed-overview
- https://www.cmegroup.com/markets/agriculture/oilseeds/soybean/specs
- https://www.ecmwf.int/en/about/media-centre/news/2026/era5t-reanalysis-data
