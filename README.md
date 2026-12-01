# Sojados

**Pesquisa quantitativa de soja, acompanhamento de Fiagros e simulação de operações em uma interface web.**

O Sojados reúne cotações, previsões com data de corte, notícias e evidências dos experimentos para tornar a pesquisa do agronegócio mais fácil de consultar e conferir. É um MVP de pesquisa: as operações usam dinheiro virtual e os resultados históricos ficam separados dos sinais observados agora.

Repositório: [github.com/guigcr/site](https://github.com/guigcr/site).

## O problema

Quem acompanha o agronegócio precisa combinar informações espalhadas entre preços de futuros, relatórios agrícolas, notícias, dados climáticos e fundos listados. Uma previsão isolada não responde quando foi calculada, quais dados estavam disponíveis, quantas vezes acertou ou se seu resultado sobreviveu aos custos.

Além disso, uma cota de Fiagro tem riscos próprios de crédito, juros e liquidez. A assertividade de uma estratégia de futuros de soja não pode ser transferida automaticamente para a previsão de um fundo.

## A solução

O projeto organiza a pesquisa em três fluxos principais:

1. **Investigar a soja:** consultar o contrato, o corte dos dados, os sinais de tendência/carry e os resultados medidos das estratégias. Baixar relatórios, tabelas e operações para conferir o benchmark.
2. **Acompanhar previsões no tempo:** escolher um Fiagro e um horizonte, observar a previsão emitida e acompanhar seu resultado quando houver dados posteriores suficientes. A linha do tempo distingue reconstruções históricas das capturas feitas durante a sessão do navegador.
3. **Experimentar sem movimentar dinheiro:** simular operações com carteira virtual, taxas, ordens e exportação do histórico. O laboratório permite reproduzir uma estratégia de médias móveis e, na instalação local com Docker, testar código próprio.

O painel de notícias mostra manchetes com fonte e data. Essas manchetes contextualizam o mercado; não são apresentadas como uma melhora comprovada na previsão quantitativa.

## Demonstração: o que abrir

Após iniciar o projeto, acesse `http://localhost:4321`.

| Página | O que experimentar |
| --- | --- |
| `/` | Visão inicial da pesquisa e atalhos do produto. |
| `/soybeans` | Sinais da soja, comparação das estratégias e evidências para download. |
| `/fiagro-signals` | Previsões por fundo/horizonte, linha do tempo, assertividade e notícias. |
| `/fiagro-terminal` | Carteira e operações virtuais de Fiagros, com pesquisa agrícola integrada. |
| `/brazil?asset=fiagro` | Catálogo de Fiagros e pesquisa do mercado brasileiro. |
| `/strategy-lab` | Backtest e reprodução de estratégias em BTC, BOVA11 ou PETR4. |
| `/markets` | Consulta de ações, gráficos, fundamentos, comparação e lista local de favoritos. |
| `/fixed-income`, `/derivatives`, `/funds` | Pesquisa de renda fixa, derivativos, fundos e crédito privado. |
| `/predictions`, `/ipos`, `/terminal` | Mercados preditivos, IPOs e simulação de criptoativos. |

### Exemplo: acompanhar um Fiagro

1. Abra `/fiagro-signals` e selecione **KNCA11**.
2. Escolha o horizonte de **1 pregão**. Confira fonte, data de corte e tamanho da amostra antes de ler a estimativa.
3. Deixe as atualizações ativas para registrar previsões elegíveis. Os registros ficam no armazenamento local deste navegador.
4. Use o filtro de capturas para separar previsões registradas durante a sessão das reconstruções históricas.
5. O resultado só é avaliado quando as observações necessárias estiverem disponíveis. Previsões pendentes não contam como acertos.

Os horizontes disponíveis são 1 minuto, 5 minutos, 1 pregão e 5 pregões. Os modos intradiários dependem de barras realmente negociadas. Na ausência delas, o sistema informa a indisponibilidade; não transforma dados diários em histórico de minutos.

### Exemplo: conferir uma estratégia de soja

Abra `/soybeans`, filtre o laboratório por carry ou rompimento e compare a validação anterior com a janela retrospectiva. Consulte acertos, número de decisões, cobertura, custos e risco. Em seguida, baixe o CSV correspondente em `/research/soybeans/` para conferir os registros que sustentam o resultado.

## Executar localmente

### Requisitos

- **Node.js 22**, versão 22.12 ou superior dentro da linha 22, e npm. O arquivo `.nvmrc` seleciona essa linha.
- Git para clonar o repositório.
- Internet para consultar os provedores externos. Os arquivos históricos publicados continuam disponíveis sem uma cotação atual.
- Python e Docker são opcionais; não são necessários para iniciar o site.

```bash
git clone https://github.com/guigcr/site.git sojados
cd sojados
# Se você usa nvm:
nvm install
nvm use
npm ci
npm run dev
```

Abra `http://localhost:4321`. Se essa porta já estiver ocupada, o Astro informa a porta alternativa no terminal.

Execute os comandos na **raiz do repositório**, onde estão `astro.config.mjs` e este README. A pasta `site-sojados-main/` é um protótipo auxiliar: alguns módulos seus são importados pelo site principal, mas ela não é a raiz deste deploy.

### Executar a versão compilada

```bash
npm run build
npm start
```

O build verifica os tipos e gera as páginas em `dist/`. O servidor Node serve as páginas e as APIs no mesmo endereço, por padrão `http://127.0.0.1:4321`. Para definir outro endereço ou porta:

```bash
HOST=0.0.0.0 PORT=8080 npm start
```

`npm run preview` também permite conferir a compilação com o plugin local de APIs. Servir apenas `dist/` em um servidor estático não disponibiliza as consultas dinâmicas.

### Exemplos da API

Com `npm run dev` ou `npm start` ativo:

```bash
# Estado da API; não consulta nem certifica a disponibilidade dos provedores.
curl 'http://localhost:4321/api/health'

# Previsões do próprio fundo, sem reaproveitar a acurácia da soja.
curl 'http://localhost:4321/api/fiagro/predictions?symbol=KNCA11&horizon=1d'

# Manchetes publicadas e seus links de origem.
curl 'http://localhost:4321/api/fiagro/news?symbol=KNCA11'

# Sinais das estratégias da soja, com modo, datas e amostra.
curl 'http://localhost:4321/api/agro/strategies'
```

Falhas dos provedores podem produzir uma resposta de indisponibilidade ou um arquivo histórico explicitamente identificado. O exemplo não exige credenciais nem promete uma cotação em tempo real.

## Publicar na Vercel

O repositório inclui `vercel.json`, `.vercelignore` e uma função Node nativa em `api/[...path].js`. As páginas Astro continuam estáticas; as consultas `/api/*` usam os mesmos adaptadores do servidor local. Não é necessário iniciar `npm start` na Vercel.

1. Envie as alterações deste projeto para o GitHub.
2. Em **Vercel → Add New Project**, importe `guigcr/site`.
3. Confira estas opções:

| Opção | Valor |
| --- | --- |
| Root Directory | `./` — raiz do repositório |
| Framework Preset | `Astro` |
| Node.js Version | `22.x` |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |

4. Faça o deploy. Para um projeto já importado, confira a raiz e a versão do Node em Settings e use **Redeploy** após enviar o código.
5. Abra `/api/health` no domínio publicado e depois teste `/soybeans` e `/fiagro-signals`.

O MVP público funciona sem variáveis de ambiente. A função inclui os pequenos arquivos de dados necessários às consultas e aos fallbacks históricos; ambientes Python, bancos locais e repositórios de pesquisa não fazem parte da função.

**Escopo da hospedagem:** cotações por consulta, previsões, notícias e os resultados históricos podem ser servidos pela Vercel. A pesquisa RAG com Python/SQLite, a execução de uploads em Docker e o stream persistente Alpaca ficam na instalação Node local. Na Vercel, essas funções locais informam sua indisponibilidade; não são substituídas por respostas inventadas. O backtest de médias móveis com dados já incluídos permanece disponível.

Veja [o guia de deploy e diagnóstico](docs/VERCEL.md) para erros de build, configuração de raiz, APIs com 404 e diferenças entre o ambiente local e a hospedagem.

## Configuração opcional

Para ativar integrações adicionais localmente:

```bash
cp .env.example .env
```

Preencha somente o que for usar e reinicie o servidor. Na Vercel, use **Settings → Environment Variables** para as integrações compatíveis; não envie `.env` ao GitHub.

| Variáveis | Finalidade |
| --- | --- |
| `ANBIMA_CLIENT_ID`, `ANBIMA_CLIENT_SECRET` | Acesso autorizado às APIs de preços e índices de crédito privado. |
| `B3_FUTURES_FILE` | Caminho de um CSV de ajustes entregue no servidor local por um processo externo. Não é um arquivo enviado automaticamente à Vercel. |
| `ALPACA_API_KEY`, `ALPACA_SECRET_KEY`, `ALPACA_DATA_FEED` | Stream de negócios no servidor Node local, conforme a assinatura contratada. |
| `STRATEGY_LAB_ENABLED=1` | Habilita uploads no laboratório local após preparar o Docker. |
| `SOJA_PYTHON`, `SOJA_DATABASE_URL` | Interpretador e banco persistente do serviço RAG local. |
| `ANTHROPIC_API_KEY`, `SOJA_LLM_MODEL`, `SOJA_LLM_CUTOFF` | Geração separada de interpretações no pipeline Python; consultar o README do RAG. |
| `VITE_API_URL` | URL pública de um backend agrícola separado, usado pelo painel auxiliar de modelos. Sem ela, esse painel usa exemplos explicitamente simulados. Não coloque segredos nessa URL. |

### Ativar a pesquisa de notícias com RAG local

Esse módulo requer Python 3.12 ou superior. As instruções completas, incluindo banco, coleta, indexação e interpretações, estão em [soja_rag/README.md](soja_rag/README.md).

```bash
cd soja_rag
make setup
make migrate
.venv/bin/sojarag collect
.venv/bin/sojarag index
cd ..
npm run dev
```

A pesquisa usa documentos cuja disponibilidade respeita o corte solicitado. Atualizar o navegador consulta resultados armazenados: não coleta automaticamente novas notícias nem dispara chamadas de LLM.

### Executar uma estratégia própria localmente

Com Docker em execução:

```bash
docker build -t eventline-strategy:local strategy-runner
STRATEGY_LAB_ENABLED=1 npm run dev
```

Abra `/strategy-lab` e envie um arquivo Python, C++20 ou ZIP de até 2 MB. A estratégia recebe uma barra por linha em CSV e devolve um peso alvo entre 0 e 1. O sinal é executado na abertura seguinte, com custos de 0,10% por execução. O runner aceita apenas acesso local e não é iniciado pela Vercel. O nome técnico da imagem acima foi preservado por compatibilidade.

## Como interpretar as métricas

- **Assertividade direcional:** acertos divididos pelas previsões avaliadas, com horizonte e amostra definidos. Capturas prospectivas, reconstruções históricas e movimentos sem variação são identificados separadamente.
- **Frequência estimada:** uma frequência histórica suavizada. Não é uma probabilidade calibrada de sucesso futuro.
- **Operações lucrativas:** proporção de trades encerrados com lucro líquido; é uma métrica diferente da direção diária.
- **Benchmark:** seleção em 2016–2019 e comparação retrospectiva em 2020–março de 2024. A segunda janela já foi explorada repetidamente no projeto e não constitui uma nova validação prospectiva.

A meta de 60% de assertividade diária **não foi confirmada**. Um exemplo swing de carry registrou 127 operações lucrativas em 191 (66,49%) na comparação retrospectiva, mas perdeu dinheiro na validação anterior. Ele não foi promovido a uma estratégia operacional validada.

O projeto contém 105 candidatos diários, três regras de referência e oito configurações swing nos arquivos de evidência. Consulte [a pesquisa quantitativa](previsao/README.md) e [os relatórios publicados](public/research/soybeans/) para protocolos, custos, hashes e resultados.

## Dados e limites do MVP

- **Mercado:** consultas públicas do Yahoo Finance, com possível atraso, limitação de requisições ou indisponibilidade. Atualizar a cada 15 segundos não torna o feed HFT.
- **Arquivos brasileiros:** B3 COTAHIST, cadastros CVM e arquivos de renda fixa/crédito com suas datas de referência. Os arquivos incluídos não são uma atualização automática de todo o mercado.
- **Notícias:** manchetes e links de RSS, incluindo Google News para Fiagros, sujeitos à disponibilidade do provedor.
- **Pesquisa agrícola:** relatórios e experimentos locais, com separação entre evidência histórica, cotação atual e painéis demonstrativos.
- **Persistência:** carteiras, favoritos e capturas do site usam `localStorage` por navegador e domínio. Não há sincronização entre dispositivos; limpar os dados do navegador remove esses registros.
- **Negociação:** nenhuma ordem é enviada a corretoras. A simulação não representa fila, profundidade ou execução parcial reais.

## Arquitetura e organização

A interface é construída com **Astro 5, JavaScript/TypeScript e Tailwind CSS 4**, usando gráficos SVG/canvas e fontes locais. O frontend consulta APIs na mesma origem. Os adaptadores Node consultam provedores externos ou arquivos históricos identificados.

| Caminho | Responsabilidade |
| --- | --- |
| `src/pages/` | Rotas e composição das 15 páginas do site principal. |
| `src/components/`, `src/scripts/`, `src/styles/` | Interface, interações, simulação e apresentação dos resultados. |
| `src/lib/` | Regras compartilhadas das previsões e dos motores de simulação. |
| `server/` | APIs de mercado, notícias, previsões e servidor Node local. |
| `api/[...path].js` | Entrada das consultas na Vercel, sem abrir um servidor HTTP próprio. |
| `public/` | Ativos, históricos, catálogos e evidências disponibilizados pelo site. |
| `previsao/` | Experimentos Python, protocolos, relatórios e testes quantitativos. |
| `soja_rag/` | Serviço Python de coleta e recuperação temporal de documentos. |
| `strategy-runner/` | Sandbox Docker para estratégias fornecidas na instalação local. |
| `tests/` | Testes dos motores, adaptadores, previsões e integridade da interface. |
| `site-sojados-main/` | Protótipo auxiliar; módulos de dados e serviços usados pelo painel agrícola. |

## Verificar e contribuir

```bash
npm test
npm run build
# Requer Python 3; verifica a evidência exportada e as páginas compiladas.
npm run check:soybean-mvp
```

Para atualizar as evidências web depois de reproduzir os experimentos Python:

```bash
npm run export:soybean-research
npm run build
npm run check:soybean-mvp
```

A execução dos experimentos e suas dependências estão documentadas em [previsao/README.md](previsao/README.md). O build do site usa as evidências já exportadas e não treina os modelos novamente.

Ao propor uma alteração, descreva o comportamento esperado, como reproduzi-lo e quais verificações executou. Preserve as datas, a identificação das fontes e a distinção entre dados reais, arquivos históricos e simulação.
