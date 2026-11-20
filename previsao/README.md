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

## Benchmark de estratégias de soja

O script `benchmark_soja.py` compara tendência, carry, reversão, par soja/farelo,
regressão logística e boosting num motor comum de risco e custos. Usa os CSVs
locais do pysystemtrade em `../estratégias/`, com preços ajustados para o P&L,
preços dos contratos para exposição e cobrança de rolagem. Não baixa dados nem
altera a previsão operacional.

Na raiz do projeto `st`:

```bash
python3 -m pip install -r previsao/requirements-benchmark.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/benchmark_soja.py
python3 -m unittest discover -s previsao/tests -p 'test_benchmark_soja.py'
```

Os resultados, protocolo, hashes das entradas, custos alternativos e gráfico
ficam em [saidas/benchmark_soja/relatorio.md](saidas/benchmark_soja/relatorio.md).
A validação é de 2016–2019 e a janela final de 2020 a março de 2024. Clima é
exploratório por falta de vintages históricos; crush completo não recebe um
backtest quando faltam preços simultâneos dos vencimentos compatíveis. O teste
de previsão de uma sessão é separado do teste de negociação com atraso.

## Pesquisa de assertividade de 60% e reinforcement learning

`melhorar_acuracia.py` compara seis modelos/ensembles e sete limiares, com
curva de futuros, retornos de farelo/óleo/milho/trigo e calendário. O alvo
permanece o movimento entre a entrada em t+1 e a saída em t+2. A seleção usa
somente 2016–2019, exige pelo menos 100 sinais e 10% de cobertura, e escolhe o
maior limite inferior de Wilson. O resultado de 2020–março/2024 vem depois;
essa janela já foi explorada no projeto e não é um teste prospectivo virgem.

As features e o protocolo são definidos antes do cálculo. Treino, calibração
temporal e comparação são separados; os resultados são acompanhados de
intervalos em blocos e comparação pareada nas mesmas datas. Todos os 42
candidatos e a escolha anterior à avaliação final ficam registrados.

O projeto adicionado em `../estratégias/reinforcement_learning_oe-master`
estuda execução ótima de ordens. O experimento inclui uma aproximação Q
terminal para direção, com recompensas contrafactuais sem impacto de preço;
ela não reproduz o DQN do paper nem usa seus pesos. A auditoria de escopo e
do código está no relatório e no JSON. Valores Q não são probabilidades.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/melhorar_acuracia.py
python3 -m unittest discover -s previsao/tests -p 'test_acuracia_soja.py'
python3 scripts/export-soybean-accuracy.py
```

Os arquivos ficam em [saidas/acuracia_soja/relatorio.md](saidas/acuracia_soja/relatorio.md).
O exportador publica a evidência retrospectiva no painel; não substitui os
sinais ao vivo nem altera percentuais para atingir artificialmente a meta.

### Rodada 2: regimes, memória recorrente e meta-labeling

`acuracia_soja_v2.py` acrescenta três classificadores base: boosting em janelas
de 504/1.260/2.520 observações, especialistas ponderados por três regimes
gaussianos e readout de uma memória recorrente fixa de 64 estados. Camadas de
stacking e meta-labeling usam previsões-base fora da amostra desde 2010. Um
filtro adicional exige concordância das três direções.

A normalização da memória é móvel e causal. Gate de regimes, especialistas,
imputação, escala e calibração são ajustados só no passado. A separação das
etiquetas por data de realização é auditada em cada estágio; o teste também
altera preços e resultados futuros para conferir invariância de prefixo.

Há mais 42 candidatos, totalizando 84 nas duas rodadas de acurácia. A seleção
continua usando apenas 2016–2019, com mínimo de 100 sinais e 10% de cobertura.
O período 2020–março/2024 já foi consultado repetidamente: um eventual 60%
retrospectivo exige confirmação prospectiva, e não altera o painel ao vivo.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLCONFIGDIR=/tmp/soy-v2-mpl python3 previsao/acuracia_soja_v2.py
python3 -m unittest discover -s previsao/tests -p 'test_acuracia_soja_v2.py'
python3 scripts/export-soybean-accuracy-v2.py
```

Relatório, gráfico, calibração, sinais e auditoria ficam em
[saidas/acuracia_soja_v2/relatorio.md](saidas/acuracia_soja_v2/relatorio.md).

### Rodada 3: estratégias clássicas e operações swing

`estrategias_alternativas_soja.py` testa mais 21 candidatos de direção diária
(calendário, rompimentos, pullback e concordância carry/tendência). A regra
selecionada em 2016–2019, rompimento de 120 sessões, marcou 52,94% em 714
decisões no período 2020–março/2024; a meta diária continua não confirmada.

Um estudo separado compara oito operações swing. Sua métrica é a proporção
de operações fechadas com lucro **líquido**, não acurácia direcional diária.
O exemplo carry, alvo 0,5 e stop 2,5 volatilidades diárias, teve 127/191
operações lucrativas (66,49%) no período final, PF 1,25 e Sharpe 0,60. Mas
perdeu dinheiro em 2016–2019 (59,65%, PF 0,78, Sharpe −0,64). Nenhuma regra
passou a seleção anterior; o exemplo foi destacado depois de ver os resultados.

As entradas e saídas por gatilho executam no fechamento seguinte. Após dez
sessões há sinal de saída por tempo, executado na sessão seguinte. Alvos/stops
usam fechamentos observados; não há execução retrospectiva em barreiras nem
intradiário inventado. Custos incluem entrada, saída, rolagem e liquidação final.
O diário de P&L reconcilia com cada operação, e intervalos em blocos refletem
parte da dependência temporal, sem corrigir todas as tentativas acumuladas.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/estrategias_alternativas_soja.py
python3 -m unittest discover -s previsao/tests -p 'test_estrategias_alternativas.py'
python3 scripts/export-soybean-alternatives.py
```

[Relatório e operações](saidas/estrategias_alternativas_soja/relatorio.md).
O painel mostra os oito resultados e a validação anterior, sem promover
nenhum para os sinais ao vivo ou usar 66,49% como probabilidade atual.

### Exportação para o MVP

Na raiz do projeto, `npm run export:soybean-research` atualiza os quatro
exportadores e o pacote público em `public/research/soybeans/`. O pacote inclui
os 105 candidatos diários, três referências, oito configurações swing,
operações do exemplo carry, retornos diários exatos e relatórios. Os hashes
associam os arquivos publicados aos resultados originais. Após `npm run build`,
`npm run check:soybean-mvp` verifica filtros, reconciliação do gráfico,
separação das métricas, links e downloads nas duas páginas.
