# Tentativa de aumentar a assertividade da soja

**Meta: pelo menos 60% de acerto direcional, com amostra, cobertura e custos explícitos.**

O experimento define seis modelos/ensembles e sete limiares antes do cálculo. Seleção apenas em 2016–2019. Comparação final em 2020–28/03/2024, período já explorado no projeto: isto é pesquisa retrospectiva, não validação prospectiva.

**Selecionado na validação:** q_bandit, limiar 50.0%.
**Resultado final:** 461/892 acertos (51.68%), cobertura 84.8%, Sharpe líquido 0.39.
IC95% de acurácia por bootstrap em blocos: [0.48027146171693735, 0.5497419299307855].
**Critérios da meta atingidos:** não. Nenhum modelo foi promovido a sinal ao vivo.

## Modelos com limiar de 50%

| Modelo | Acerto validação | Acerto final | N final | Cobertura final | Sharpe líquido final |
|---|---:|---:|---:|---:|---:|
| logistic_market | 48.13% | 51.43% | 908 | 86.3% | 0.41 |
| logistic_curve | 48.64% | 52.56% | 995 | 94.6% | 0.57 |
| boosted_curve | 48.56% | 55.29% | 935 | 88.9% | 1.31 |
| extra_trees | 48.30% | 51.39% | 973 | 92.5% | 0.13 |
| q_bandit | 49.08% | 51.68% | 892 | 84.8% | 0.39 |
| ensemble | 48.13% | 52.06% | 972 | 92.4% | 0.62 |

## Seleção e comparações seletivas

| Modelo | Limiar escolhido só na validação | Acerto validação | Acerto final | N final | Cobertura final |
|---|---:|---:|---:|---:|---:|---:|
| logistic_market | 50.0% | 48.13% | 51.43% | 908 | 86.3% |
| logistic_curve | 50.0% | 48.64% | 52.56% | 995 | 94.6% |
| boosted_curve | 50.0% | 48.56% | 55.29% | 935 | 88.9% |
| extra_trees | 50.0% | 48.30% | 51.39% | 973 | 92.5% |
| q_bandit | 50.0% | 49.08% | 51.68% | 892 | 84.8% |
| ensemble | 50.0% | 48.13% | 52.06% | 972 | 92.4% |

A tabela completa com todos os 42 candidatos está em comparacao.csv. Não se escolhe o melhor resultado final depois de consultar essa tabela. A busca de limiares pode tornar a validação otimista.

## Regras existentes na mesma definição de acerto

| Regra | Acerto | Acertos / N | Cobertura |
|---|---:|---:|---:|
| trend | 52.85% | 556/1052 | 100.0% |
| carry | 53.49% | 537/1004 | 95.4% |
| trend_carry | 53.70% | 508/946 | 89.9% |

## Comparação pareada com tendência + carry

Cada modelo usa seu limiar escolhido apenas na validação. Acerto de ambos é comparado somente nos dias em que ambos emitiram sinal. O intervalo em blocos considera a dependência temporal e inclui a seleção de dias por abstinência.

| Modelo | N comum | Acerto modelo nos dias comuns | Acerto regra nos dias comuns | Diferença | IC95% da diferença |
|---|---:|---:|---:|---:|---:|
| logistic_market | 819 | 52.14% | 53.48% | -1.34 pp | [-4.64, +2.08] pp |
| logistic_curve | 909 | 52.92% | 53.47% | -0.55 pp | [-3.29, +1.88] pp |
| boosted_curve | 839 | 54.95% | 53.99% | +0.95 pp | [-1.66, +3.65] pp |
| extra_trees | 884 | 52.15% | 53.39% | -1.24 pp | [-3.77, +1.21] pp |
| q_bandit | 799 | 52.94% | 53.69% | -0.75 pp | [-3.60, +1.98] pp |
| ensemble | 874 | 52.86% | 53.55% | -0.69 pp | [-3.26, +1.72] pp |

## O projeto de reinforcement learning adicionado

O README dos autores descreve execução ótima de uma ordem já decidida, comparada com TWAP. Seu estado contém tempo e estoque restante, e a base incluída é Apple intradiária. Isso não demonstra previsão direcional de soja.
No código revisado, a recompensa alternativa subtrai o preço dele mesmo e zera esse termo. No arquivo Double DQN.py, a seleção online do argmax está comentada; a atualização ativa usa o máximo da rede-alvo.
O candidato q_bandit desta pesquisa usa aproximação de valores Q para três ações terminais sobre dados de soja, sem recompensa futura de Bellman. Não é uma reprodução do DQN/Double DQN ou do ambiente sequencial de execução do paper. Não usa exploração online, replay ou os pesos do paper: recompensas das três ações são calculadas sobre movimentos passados, assumindo ausência de impacto no preço. Os valores Q não são probabilidades: uma calibração temporal separada mapeia os escores para as três classes.

## Regras de avaliação

- Alvo inalterado: movimento de uma sessão, entre o fechamento de entrada t+1 e o fechamento t+2. Não se trocou o alvo por uma condição mais fácil para elevar o percentual.
- Preços ajustados só entram como diferenças; preços nominais definem exposição. As features de curva e mercados relacionados só usam observações já disponíveis.
- Treino base de até 1.260 linhas e calibração posterior de 252 linhas. As etiquetas do treino precisam estar realizadas antes da primeira decisão de calibração; as da calibração, antes do novo ajuste.
- Escalonamento e imputação são ajustados somente no treino. Não se usa a climatologia/reanálise nem dados futuros para obter a melhora.
- Limiar pode deixar o modelo sem operar. Cobertura é a fração de decisões elegíveis com sinal; acurácia só é contada sobre sinais emitidos.
- Mínimo de 100 sinais e 10% de cobertura na seleção. Bootstrap circular em blocos de 21 sessões, 2.000 réplicas. Wilson é descritivo e não resolve dependência temporal ou múltiplas tentativas.
- Acerto de direção ignora custos, mas o Sharpe e os retornos líquidos usam o mesmo motor de custos e atraso do benchmark original.
- Os dados acabam em março de 2024. Qualquer resultado precisa de teste prospectivo antes de representar uma probabilidade atual da soja em 2026.

## Reproduzir

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/melhorar_acuracia.py
python3 -m unittest discover -s previsao/tests -p 'test_acuracia_soja.py'
```

Fonte dos autores: https://github.com/arturbeg/reinforcement_learning_oe
