# Eventline — inventário do site implementado

Versão local do projeto em 14 de novembro de 2026. A interface está em inglês. Os números abaixo descrevem as bases incluídas no projeto, enquanto as integrações externas podem retornar dados mais recentes.

## Páginas

| Rota | Conteúdo |
| --- | --- |
| `/` | Landing page e demonstração de análise de mercados preditivos |
| `/markets` | Ações dos EUA, screener, Trending, comparação e watchlist |
| `/brazil` | Ações, FIIs, FI-Infra, Fiagro e ETFs da B3 |
| `/ipos` | IPOs recentes, calendário, estatísticas e notícias |
| `/terminal` | Terminal de paper trading de cripto |
| `/fixed-income` | Tesouro Direto e curva de juros brasileira |
| `/derivatives` | Futuros da B3 e cadeia de opções |
| `/funds` | Fundos da CVM e crédito privado |
| `/fundamentals` | DFP, ITR, FRE e comunicados corporativos da CVM |

## Ações dos EUA e pesquisa de mercado

- **Market Overview** com cards de cotação e distribuição do universo por setor. O catálogo contém 503 listagens do S&P 500 em uma fotografia local dos constituintes.
- **Stock Screener** com busca por nome, ticker ou indústria, filtros de setor, ordenação, paginação e exportação CSV. O carregamento de cotações prioriza os ativos visíveis.
- **Company Research** com preço e horário da cotação, volume, variação, faixas de negociação, gráficos de 1 mês a 5 anos, histórico diário OHLC, perfil e links para a SEC. Demonstrações anuais disponíveis incluem resultado, balanço e fluxo de caixa. A cobertura e os períodos dependem do Yahoo Finance.
- **Compare Stocks** compara até três ações americanas com retornos de preço normalizados em datas comuns. Dividendos, custos e rebalanceamentos ficam fora desse cálculo.
- **Watchlist** salva ativos no navegador. A interface usa gráficos próprios e logos locais, com iniciais nas listagens sem imagem.
- **Trending** oferece o ranking dos EUA do Yahoo Finance filtrado pelo catálogo e um ranking pessoal de páginas consultadas em 24 horas ou 7 dias. Neste último, visitas repetidas ao mesmo ativo em 30 minutos contam uma vez.

As cotações do Yahoo são consultadas a cada 60 segundos enquanto a página está visível e podem ter atraso. Também existe um adaptador opcional de negócios de ações dos EUA pelo WebSocket da Alpaca, retransmitidos via SSE para o navegador. Ele exige credenciais válidas e acesso IEX ou SIP. A implementação foi testada com eventos simulados. A latência real depende do feed e da conexão, e os dados históricos e fundamentos continuam em consultas separadas.

## Brazil · B3

| Aba | Cobertura da base local |
| --- | ---: |
| Brazilian Stocks | 407 ações e units |
| Real Estate Funds (FIIs) | 384 fundos |
| Infrastructure Funds (FI-Infra) | 19 fundos |
| Agribusiness Funds (Fiagro) | 40 fundos |
| ETFs | 46 fundos |

O catálogo deriva do COTAHIST da B3 e inclui instrumentos identificados que negociaram nos 90 dias até **13/11/2026**. A cobertura é parcial e depende da negociação e dos critérios de classificação do importador. Busca, filtros, CSV, perfil do instrumento, watchlist, gráfico e histórico seguem o fluxo de pesquisa do portal. Os preços são em reais. Se a consulta de mercado falhar, o gráfico pode usar o histórico diário local da B3, com fonte e data visíveis.

Exemplos disponíveis incluem PETR4, MXRF11 (Maxi Renda), IFRA11, XPCA11, BOVA11, IVVB11 e SMAL11. Há logos para os ativos com arquivos disponíveis.

## IPOs

- **Recent IPOs** mostra ofertas precificadas no mês corrente e nos dois anteriores, com busca por empresa, ticker ou bolsa. Exibe última cotação e retorno desde a oferta quando o Yahoo fornece dados.
- **IPO Calendar** filtra por mês e status previsto, precificado, protocolado ou retirado.
- **IPO Statistics** mostra ofertas precificadas e valores reportados em uma janela de seis meses.
- **IPO News** permite pesquisar manchetes do feed da Nasdaq e acessar as matérias originais.

O calendário e as notícias são consultados pela API local e atualizados em intervalos de 60 segundos com a aba visível. A tela informa quando os dados foram consultados e sinaliza respostas em cache. Datas esperadas podem mudar.

## Crypto Terminal

Simulação spot em USD para BTC, ETH, SOL e AVAX. Os modos de preço simulado e cotação da Coinbase têm contas virtuais separadas de US$ 100.000. Há ordens a mercado e limite, cancelamento, reserva de saldo, posições, P&L, histórico, reinício da conta e exportação CSV.

O motor considera taxa de 0,10% por execução e slippage de 0,02% em ordens a mercado. Ordens limite usam a cotação observada e assumem execução integral. O modo Coinbase consulta preços a cada 10 segundos e bloqueia execuções com cotação de mais de 25 segundos. No navegador, as ordens são processadas enquanto o terminal está aberto. Saldo, ordens e histórico permanecem nesse navegador e nessa origem. Toda execução é simulada.

## Brazilian Fixed Income

- **Treasury Direct** apresenta taxa de compra e venda, PU de compra e venda, vencimento e código para Tesouro Selic (LFT), Prefixado (LTN e NTN-F) e IPCA+ (NTN-B Principal e NTN-B). A fotografia incluída tem 30 vencimentos, com data-base de 13/11/2026. A fonte é o Tesouro Transparente, com referência diária da manhã. Na LFT, a taxa exibida é o spread sobre a Selic.
- **Yield Curves (ETTJ)** apresenta curvas nominal prefixada e real de IPCA da ANBIMA, com vértices em dias úteis, taxas anualizadas em base 252, gráfico, valores de 12h30 e do fechamento anterior e diferença em pontos-base. A página identifica a data de referência. O servidor consulta as fontes e pode recorrer aos arquivos locais em caso de falha.

## Brazilian Derivatives

- **Futures** importa no navegador o CSV extraído do boletim B3 BVBG.187 e filtra IND, WIN, DOL, WDO, DI1, BGI (boi gordo), CCM (milho) e ICF (café arábica). Mostra mês de vencimento, último preço, ajustes, taxa de ajuste e contratos em aberto conforme os campos do arquivo. A tela depende da importação manual de um boletim.
- **Options** inclui 13.236 calls e puts negociadas em 13/11/2026 do COTAHIST, com contratos sobre ações e Ibovespa. Permite filtrar por ticker, tipo e vencimento e consultar strike, prêmio e negócios. Ao informar a taxa anual, calcula IV, Delta, Gamma, Vega, Theta e Rho quando há dados compatíveis. O Black–Scholes assume exercício europeu, dividendos zero e capitalização contínua. Vega e Rho são por ponto percentual, e Theta é por dia corrido. As medidas são estimativas do modelo.

## Investment Funds & Private Credit

- **FIFs, FIDCs e FIPs** somam 34.852 classes no cadastro importado da CVM. Busca por nome ou CNPJ e filtros de FIF por multimercado, renda fixa, ações e cambial, entre outras classificações. As páginas de classe mostram cota diária, PL, captação, resgates e composição da carteira CDA agrupada por tipo de ativo, quando há dados. Os informes diários da base vão até 13/11/2026. O CDA é de setembro de 2026.
- **Private Credit** traz 5.040 registros de debêntures do Sistema SND, dos quais 117 estão marcados como incentivados no arquivo. Há busca por emissor, código ou ISIN, filtro de incentivadas e dados de vencimento, indexador e situação. O número descreve registros no cadastro, que também pode conter emissões excluídas.
- **CRI, CRA e preços da ANBIMA** usam importação de JSON de mercado secundário na página. Quando um arquivo compatível é carregado, a interface mostra data, taxas de compra, venda e indicativa, e PU. Os dados importados ficam na sessão da página. A integração automática de preços privados com a ANBIMA ainda está pendente.

## Company Fundamentals

Catálogo da CVM com 682 emissores pesquisáveis por nome, CNPJ ou código CVM.

- **DFP 2025 e ITR 2026** exibem as principais contas de balanço, resultado e fluxo de caixa, com versão, período, moeda, unidade e link oficial. A interface mantém demonstrativos individuais e consolidados separados.
- **FRE 2026** lista Formulários de Referência, com datas de entrega, versões e links oficiais.
- **Corporate Events** reúne 1.695 documentos do IPE de 2026 relacionados a dividendos, JCP, desdobramentos e grupamentos. O filtro usa assunto ou categoria e inclui propostas, avisos e decisões. Valores aprovados e datas-ex podem constar no documento original.

## Landing page e infraestrutura

A landing page apresenta o Eventline e inclui um workspace demonstrativo de mercados preditivos, com filtros, inspeção de regras de resolução, cenários de custo e liquidez e exportação CSV. Esses dados são fictícios. A demonstração não recebe um feed de mercados preditivos.

O front-end usa Astro, Tailwind CSS e JavaScript. O backend Node serve consultas de mercado, IPOs, renda fixa e o stream opcional. Arquivos locais em `public/` mantêm os recortes de B3, CVM e SND. Os importadores Python em `scripts/` permitem reconstruir as bases a partir dos arquivos oficiais. As bases locais só mudam quando reimportadas.

## Como rodar

Requer Node.js 22.12 ou superior. No diretório do projeto:

```bash
npm install
npm run dev
```

Abra o endereço exibido no terminal. A porta padrão é `4321`. Para usar outra porta, rode `npm run dev -- --port 4322`. Para servir o build com a API Node:

```bash
npm run build
npm start
```

Para configurar o stream opcional, copie `.env.example` para `.env` e preencha `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` e `ALPACA_DATA_FEED` no servidor. O conjunto de testes é executado com `npm test`. As verificações estáticas podem ser executadas com `npm run check`.

## Fontes de dados

- [S&P 500 constituents](https://github.com/datasets/s-and-p-500-companies), [Yahoo Finance](https://finance.yahoo.com/) e [Alpaca Market Data](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data)
- [Nasdaq IPO Calendar](https://www.nasdaq.com/market-activity/ipos) e [Nasdaq IPO RSS](https://www.nasdaq.com/feed/rssoutbound?category=IPOs)
- [B3 COTAHIST](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/) e [Boletins B3](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/boletins-diarios/pesquisa-por-pregao/pesquisa-por-pregao/)
- [Tesouro Transparente](https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto) e [Curvas ANBIMA](https://www.anbima.com.br/informacoes/curvas-intradiarias/CIntra.asp)
- [Dados Abertos CVM](https://dados.cvm.gov.br/), [SND](https://debentures.prd.anbima.com.br/exploreosnd/exploreosnd.asp) e [ANBIMA Data](https://data.anbima.com.br/)
