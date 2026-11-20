# Soja: regimes, memória e meta-labeling — rodada 2

A meta continua sendo 60% de acerto na mesma sessão negociada, com cobertura e custos explícitos. Esta rodada acrescenta complexidade e registra 42 candidatos, somando 84 nas duas rodadas de acurácia. O período 2020–março/2024 já foi consultado antes; nenhum resultado desta rodada é uma confirmação prospectiva.

**Escolha pela validação 2016–2019:** Memória recorrente (reservoir), limiar 50.0%.
**Comparação final:** 54.30%, 537/989 acertos, cobertura 94.0%, Sharpe líquido 1.32.
IC95% em blocos: 51.25% a 57.21%.
**Critérios históricos da meta atingidos:** não. Nenhum modelo foi promovido ao sinal ao vivo.

## Limiar de cada modelo escolhido só na validação

| Modelo | Limiar | Acerto validação | Acerto final | N | Cobertura | IC95% em blocos | Sharpe líquido |
|---|---:|---:|---:|---:|---:|---:|---:|
| Boosting multijanelas | 50.0% | 47.74% | 54.05% | 951 | 90.4% | 51.04%–57.01% | 1.20 |
| Especialistas por regime | 50.0% | 47.48% | 53.45% | 956 | 90.9% | 50.10%–56.53% | 0.79 |
| Memória recorrente (reservoir) | 50.0% | 49.21% | 54.30% | 989 | 94.0% | 51.25%–57.21% | 1.32 |
| Stacking temporal | 55.0% | 53.54% | 50.11% | 467 | 44.4% | 45.11%–54.82% | -0.22 |
| Filtro de meta-labeling | 50.0% | 47.70% | 54.00% | 987 | 93.8% | 51.24%–56.75% | 1.07 |
| Consenso dos especialistas | 50.0% | 46.27% | 55.34% | 730 | 69.4% | 52.01%–58.47% | 1.51 |

## Ganho contra tendência + carry nos mesmos dias

| Modelo | N comum | Diferença de acerto | IC95% da diferença |
|---|---:|---:|---:|
| Boosting multijanelas | 855 | +0.35 pp | [-2.16, +2.92] pp |
| Especialistas por regime | 856 | -1.05 pp | [-3.55, +1.31] pp |
| Memória recorrente (reservoir) | 893 | +0.11 pp | [-2.95, +3.10] pp |
| Stacking temporal | 445 | -0.67 pp | [-4.28, +2.73] pp |
| Filtro de meta-labeling | 902 | +0.89 pp | [-1.42, +3.43] pp |
| Consenso dos especialistas | 689 | +0.73 pp | [-0.66, +2.30] pp |

## O que ficou mais complexo

1. Boosting multijanelas: mistura de 504, 1.260 e 2.520 observações para reduzir dependência de um único período de treino.
2. Especialistas por regime: três componentes gaussianos de volatilidade, tendência e carry. Gate, imputação e escala são ajustados apenas no passado; a probabilidade de regime pondera os classificadores locais.
3. Memória recorrente: 64 estados fixos, esparsos, com atualização causal e normalização móvel passada. Só o readout é supervisionado.
4. Stacking: uma camada direcional treinada com previsões fora da amostra dos três modelos base, mais contexto conhecido da curva e do mercado.
5. Meta-labeling: estima se a direção proposta pelo consenso terá acerto e pode abster-se. Não muda o alvo, não escolhe retrospectivamente apenas operações ganhadoras e não conta dias sem sinal como acertos.
6. Consenso: exige que as três direções concordem; a menor frequência de sinais aparece como perda de cobertura.

## Proteções e limites

- As previsões-base para treinar as camadas superiores começam em 2010 e são geradas em walk-forward. Não são previsões do próprio treino.
- Etiquetas do treino maturam até a primeira decisão da calibração; etiquetas da calibração maturam até a data de ajuste. Há auditoria por estágio e data de ajuste de cada previsão-base.
- Meta-modelos usam 1.260 linhas anteriores mais calibração posterior de 252 linhas; modelos-base podem usar até 2.520 linhas anteriores.
- Seleção apenas em 2016–2019, pelo limite inferior de Wilson, com pelo menos 100 sinais e 10% de cobertura. O teste final não escolhe novamente o modelo.
- Movimento negociado t+1→t+2, preços ajustados como diferenças, alvo de risco de 10%, custos de 2bps/lado mais US$2,50 por contrato/lado, com rolagem e liquidação final.
- Bootstrap circular de blocos de 21 sessões, 2.000 réplicas. Os intervalos não corrigem todas as tentativas acumuladas; consulta repetida do período final limita a força da evidência.
- Uma estimativa de confiança de 60% não é a taxa observada de acerto. A tabela de calibração registra a relação entre confiança emitida e resultado realizado.
- Os dados terminam em 28/03/2024. Não há prova de desempenho atual em 2026, execução intradiária, capacidade, margem ou contratos inteiros.

## Arquivos

comparacao.csv contém todos os 42 candidatos desta rodada; resultado.json contém a escolha congelada e hashes; sinais_*.csv contém direções e confiança; auditoria_temporal.json e data_ajuste_previsoes_base.csv registram a cronologia. calibracao_selecionado.csv confronta confiança e acerto. comparacao.png mostra acerto, intervalo e cobertura.

## Reproduzir

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLCONFIGDIR=/tmp/soy-v2-mpl python3 previsao/acuracia_soja_v2.py
python3 -m unittest discover -s previsao/tests -p 'test_acuracia_soja_v2.py'
```
