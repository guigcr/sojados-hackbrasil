# Eventline

English startup landing page built with Astro, Tailwind CSS v4, and self-hosted Fontsource fonts.

## Run locally

Install Node.js 22.12 or newer, then run:

```sh
npm install
npm run dev
```

## Validate and build

```sh
npm run build
npm run preview
```

The build runs Astro's checker before producing the static site in `dist/`.

## Structure

- `src/pages/index.astro` composes the landing page.
- `src/components/` contains the header, sections, FAQ, and workspace.
- `src/layouts/BaseLayout.astro` owns metadata and local font imports.
- `src/styles/global.css` contains Tailwind theme tokens and product styling.
- `src/scripts/workspace.js` contains sample data and browser interactions.
- `index.html` is the original standalone prototype.

## Deploy

The landing page is static. The research portal now requires its Node data API. Run `npm run build && npm start` to serve both built assets and API on port 4321. `PORT` and `HOST` configure the listener; it defaults to loopback. Uploading only `dist/` to static hosting will not provide stock data. A public deployment needs a server/adapter, provider licensing review, authentication/rate limits, and production caching.

## Demo scope

The workspace uses fictional data. Filters, rule inspection, scenario calculations, and CSV export run in the browser. The calculation assumes both legs fill, binary settlement, and the specified per-contract fee. It caps quantity by budget, position limit, and paired quote size. Live ingestion, historical replay, LLM integration, waitlist submissions, and analytics are future work.

## Crypto paper trading terminal

Open `/terminal` after starting `npm run dev`.

- BTC, ETH, SOL, and AVAX spot pairs in USD.
- Separate $100,000 virtual accounts for simulation and Coinbase quote modes.
- Market buys/sells, limit orders, cancellation, reserved balances, average-cost P&L, and CSV trade export.
- 0.10% fee per fill. Market orders apply 0.02% slippage to observed bid/ask. Limit fills occur at a qualifying observed quote with full execution assumed. Depth, partial fills, and exchange queue position are not modeled.
- Live mode polls the public Coinbase Exchange ticker every ten seconds. Requests depend on network availability and browser access. Quotes older than 25 seconds block fills. Its chart starts with observations collected during the current session.
- Simulation prices are generated from a deterministic time function and labeled throughout the interface.
- Account state is stored in localStorage per origin. Browser Web Locks serialize mutations across tabs. Use localhost or HTTPS with a current browser. Orders process only while a terminal page is open. Clearing browser data removes the account.
- Ledger displays the latest 200 fills; CSV exports all fills.

Run engine regression tests with `node --test tests/paper-engine.test.js`.

## Verification status

Astro check and production build passed with zero diagnostics. Five engine tests cover fees, realized P&L, reservations, cancellation, price improvement, stale quotes, invalid quantities, and repeated matching. Browser validation confirmed a simulated purchase and sale.

## Native equity research portal

Open `/markets` after `npm run dev`. The same API runs under `npm run preview`; for the built application use `npm start` after building.

- Entirely owned HTML/CSS/JavaScript UI, native SVG charts, and local table controls. No TradingView scripts, widgets, or iframes.
- 503 S&P 500 constituent listings imported from https://github.com/datasets/s-and-p-500-companies on November 14, 2026. This is a fixed snapshot, not all US or global stocks, and not an automatic index membership feed.
- Search by name/ticker/industry; sector filters, alphabetic/sector sorting, pagination, CSV export.
- Company overview, chart ranges (1M/3M/6M/1Y/5Y), pointer inspection, daily OHLC history, trading statistics, profile and SEC filing links.
- Annual income statement, balance sheet, and cash flow data with fiscal period dates and currencies. Missing figures remain blank. Provider history is limited, typically four annual observations.
- Three-company comparison aligned on common daily dates, with percentage price returns. Excludes dividends, costs and rebalancing.
- Local watchlist saved under `eventline-research-watchlist-v2`; previous embedded-workspace and crypto account data are preserved. Clearing browser data removes saved lists.

### Data adapter

`server/market-api.mjs` retrieves Yahoo Finance public chart and financial-timeseries JSON endpoints on the server. These are unofficial endpoints, may be delayed or rate limited, and have no availability guarantee. They are an MVP integration, not an exchange-licensed commercial feed. The UI displays source/timestamps and explicit errors instead of generated fallback prices.

Chart cache: 60 seconds; financials cache: one hour. Browser requests are limited to four concurrently and deduplicated. Quotes load on the visible page, not across the whole universe. Daily change uses the prior available trading-day close, not the chart-range starting baseline. Graphs show daily close series, not dividend-adjusted total return. USD table labels apply to this US constituent universe.

`src/data/stocks.json` holds the company directory. `src/scripts/markets.js` owns the research interactions. `src/styles/markets.css` owns its design. `server/start.mjs` serves built assets and APIs without extra dependencies.

### Current scope

This is a native research MVP inspired by Stock Analysis, not complete feature parity. Global coverage, ETFs, IPO/earnings calendars, news, analyst forecasts, market-cap and valuation screening, user accounts, paid subscriptions, and a licensed commercial feed are not implemented. Crypto paper trading remains at `/terminal`.

Run `npm test` for the paper engine and market adapter tests; `npm run build` checks and builds all routes.

### Trending

Open `/markets?view=trending` or use **Trending** in the sidebar.

- **Market trending** uses Yahoo Finance's US trending endpoint, cached server-side for five minutes. It preserves original provider ranks and filters the 30 returned instruments to symbols in the local company directory. Rank gaps and limited results are expected. Provider update and retrieval times are visible. This is not a gainers/volume ranking, and no pageview counts are inferred.
- **Most viewed by you** counts local company-page visits in the last 24 hours or seven days. A repeat visit to a company within 30 minutes does not increment the count; tab changes therefore do not inflate popularity. Up to 2,000 events from the last seven days are retained in browser storage under `eventline-research-history-v1`. These events are not sent to the server. This is personal history, not site-wide analytics.
- Both tabs offer search, prices, day changes, volume, company links and watchlist buttons. Empty and provider-error states remain explicit; no fictional fallback ranking is displayed.

After editing the server adapter, restart `npm run dev` if Vite has not reloaded its configuration.

### Company logos and price updates

Company logos are served locally from `public/stock-logos/` in the screener, Trending, watchlist, overview cards, search and company profiles. `manifest.json` records image provenance. Unavailable images fall back to initials, never another company's logo. Refresh the primary image set with `node scripts/download-stock-logos.mjs`; official-site favicon overrides are documented in the manifest.

Yahoo snapshots refresh every 60 seconds while the tab is visible. The **Refresh prices** button refreshes the visible companies; the server's 60-second cache still applies. The feed banner and quote tooltips distinguish refresh time from market-event time. Refreshing faster cannot remove provider delay. Charts, financial statements, daily change, and volume remain snapshots.

#### Optional live trade stream (requires your data subscription)

1. Copy `.env.example` to `.env` locally.
2. Set `ALPACA_API_KEY`, `ALPACA_SECRET_KEY`, and `ALPACA_DATA_FEED` (`iex` or `sip`). Keep these secrets out of chat and source control.
3. Restart `npm run dev` (or `npm start` after building). These scripts load `.env` server-side.

`server/stock-stream.mjs` opens a shared authenticated Alpaca WebSocket and relays trade events via same-origin SSE. It subscribes only to visible tickers (maximum 30 across connected tabs), removes inactive subscriptions, reconnects with backoff, and closes when no clients remain. No trading/account-order API is used. The browser shows a separate latest-trade value with exchange timestamp including milliseconds; Yahoo snapshot values and daily stats remain explicitly separate. A timestamp with milliseconds is not a guarantee of millisecond network latency. No recent trade can mean market inactivity, not necessarily a broken connection.

IEX is one exchange; SIP access depends on your account entitlement. Without credentials the app explicitly stays in snapshot mode. Actual authenticated provider delivery has not been validated without a key. Parser, missing-key behavior, handshake/subscription/relay logic are tested with mocked events. Commercial/public distribution requires the appropriate market-data rights and production access controls. This implementation defaults to a local server.

## Feeds opcionais de pesquisa

- A landing consulta os 30 mercados ativos com maior volume em 24h na API pública Gamma da Polymarket. A listagem é atualizada em ciclos de um minuto, com timestamp e CSV. O simulador de relações continua separado, com contratos fictícios.
- Futuros podem ser carregados automaticamente de um CSV compatível com BVBG.187. Configure `B3_FUTURES_FILE` com o caminho absoluto no servidor. O processo autorizado de entrega deve substituir o arquivo de forma atômica. A página lê o arquivo entregue, seleciona o pregão mais recente e mantém a importação manual como alternativa. UP2DATA é entrega de fim de dia.
- Configure `ANBIMA_CLIENT_ID` e `ANBIMA_CLIENT_SECRET` no servidor para as APIs de Preços e Índices de CRI/CRA e debêntures. As credenciais precisam ter acesso a esses endpoints. A seção Private Credit combina os preços com o registro SND onde há código correspondente. A consulta tem cache de cinco minutos. A data no painel é a referência publicada pela ANBIMA.
- Para distribuição pública, proteja o acesso aos dados contratados conforme os direitos do feed. Tempo real B3 depende de contratar um sinal e integrar o protocolo do distribuidor escolhido. Nenhuma licença ou assinatura é ativada pelo app.

## Soybean strategy monitor

`/fiagro-terminal#soybean-strategies` and `/soybeans#soybean-strategies` show
trend following, futures carry and their equal-weight combination through
`GET /api/agro/strategies`. Run `npm run dev`, or `npm start` after building;
the market API requires the existing Node server.

The active named contract comes from the latest local soybean report. The
monitor requests up to five years of daily prices for that contract and the
next listed soybean maturity. It checks quotes every 15 seconds and caches
daily histories for five minutes. Signals use completed daily bars only:
decision at close t, entry at t+1 close, directional outcome at t+2 close.
Trend requires 256 closes; carry requires 63 same-date curve observations.
Current-contract accuracy excludes entry or outcome gaps longer than four
calendar days, so sparse far-dated quotes are not scored as daily trades.
Contracts, cutoff dates, provider quote timestamps, stale states and missing
history remain visible. Public-provider snapshots can be delayed; they are not
an exchange real-time stream. An expired report contract is not silently rolled.

Directional accuracy is wins / realized active daily decisions; unchanged
prices count as misses. Estimated hit chance is a Beta(1,1) historical frequency
conditioned on the strategy and current side, requiring at least 30 realized
same-side decisions. It is explicitly **not a calibrated predictive probability**.
Wilson intervals, sample sizes and dates accompany the estimates. The API also
reports a chronological Brier check that excludes not-yet-realized labels.

The 2020–March 2024 benchmark is separate from current-contract results. Its
dates and hit rates render in the HTML even if the API cannot connect. Provider
outages show an explicitly archived benchmark snapshot, never a fabricated live
signal. Named-contract rules are adaptations; continuous-curve benchmark
performance is not assigned to the current contract.

After rerunning the Python benchmark, regenerate the web evidence:

```sh
python3 scripts/export-soybean-strategies.py
node --test tests/soybean-strategies.test.mjs tests/agro-live.test.mjs
npm run build
```

The exporter derives directional outcomes from saved causal quantities and
roll-adjusted daily price changes, preserving the benchmark input hashes.

The panel also includes **Accuracy research · 60% target**, a dated comparison
of six approaches and seven confidence thresholds. Run
`previsao/melhorar_acuracia.py`, then `python3 scripts/export-soybean-accuracy.py`
to refresh that evidence before rebuilding. Model selection uses 2016–2019;
2020–March 2024 is a retrospective comparison already explored by the project.
The first-round experiment did not confirm 60% or an operational upgrade. The
added RL repository concerns optimal order execution; its separate Q-bandit
adaptation is identified as research, without relabeling it as the original
DQN paper or modifying the live strategy probabilities.

The second round, `previsao/acuracia_soja_v2.py`, adds multi-window boosting,
three soft regime experts, fixed recurrent memory, causal stacking,
meta-labeling and expert agreement. Higher-level models train on actual
walk-forward base predictions from 2010 onward. Run
`python3 scripts/export-soybean-accuracy-v2.py` after the experiment to export
its separate panel evidence. This adds 42 candidates for 84 accuracy trials
across the two rounds. Even if the selected historical result reaches 60%,
the reused 2020–March 2024 comparison remains retrospective and does not
promote or calibrate a current live strategy.

`previsao/estrategias_alternativas_soja.py` adds 21 classical daily candidates
and eight separately labelled swing configurations. Export their evidence with
`python3 scripts/export-soybean-alternatives.py`. The daily selection scored
52.94%. A retrospective carry swing example recorded 66.49% profitable closed
trades after costs (191 trades, PF 1.25, Sharpe 0.60), but lost money in the
earlier validation (59.65%, PF 0.78, Sharpe −0.64). No swing configuration passed
validation. The panel displays both periods and all eight rules; swing win rates
never replace daily accuracy or current hit probabilities. Entries and exits
wait for the following close; the ten-session timeout signal fills one session
later. This is research using history ending in March 2024.

## Soybean RAG research on the website

## Fiagro prediction tape

`/fiagro-signals` is a dedicated page for predictions over time and publisher
headlines, linked from the Fiagro terminal and research navigation. Select any
of the 40 listed funds and 1-minute, 5-minute, 1-session or 5-session horizons.
The intraday display checks public provider snapshots every 15 seconds; it is
not exchange tick streaming, a market-making engine or HFT order execution.
Daily archive fallback uses the selected fund's own B3 COTAHIST file, including
when opening the static build without a market API. It never creates minute
history from daily data or transfers soybean accuracy to Fiagro shares.

`GET /api/fiagro/predictions?symbol=KNCA11&horizon=1d` validates the fund
whitelist, provider symbol and BRL currency, discards future/incomplete bars,
requires actual minute volume, and excludes minute session gaps from horizon
labels. The baseline uses 40–60 already-matured horizon returns. It shows a mean
price projection, empirical P10–P90 band and Dirichlet-smoothed up/down/no-change
frequencies. These frequencies are uncalibrated. The frequency leader determines
the class forecast; the mean price projection can point in another direction.
Prices are not adjusted for distributions or corporate actions, and prediction
hit rates are not trade profits. Flat predictions cannot inflate the separately
reported non-flat directional hit rate.

The timeline labels causal historical reconstructions separately from forecasts
captured while the page is visible and unpaused. Captures are saved locally on
the device (up to 1,000 total), preserve their issued values and receive outcomes
only after the target observations arrive. Daily capture additionally requires a
verified future session end; delayed/archive data cannot create prospective
captures. Scored captures stay fixed across provider revisions. A quote outage
retains last received observations with their original timestamps. Switching
funds/horizons cancels obsolete requests; CSV exports preserve provenance,
cutoffs, training count, probabilities and realized outcomes.

`GET /api/fiagro/news?symbol=KNCA11` reads Google News RSS publisher headlines
for that fund and the Fiagro sector, with a two-minute cache. Items retain their
publication timestamps and distinguish exact ticker mentions from sector
context. Headlines are not model inputs or generated news; an unavailable feed
is explicit, and last received items retain their original dates.

Run `node --test tests/fiagro-predictions.test.mjs` to check chronological
training, immutable captures, missing-bar exclusions, separate flat outcomes,
cache sharing, per-fund archives, request validation and news failure handling.

The soybean MVP is available at `/soybeans` and inside
`/fiagro-terminal#soybean-intelligence`. Both pages share the same signal
monitor, research lab, market pulse, source evidence and methodology. The
research lab filters 36 model/rule summaries and keeps daily direction separate
from eight swing configurations. Earlier validation remains visible beside
the retrospective comparison. The chart plots actual net benchmark P&L;
series can be toggled independently. Current signal CSVs include data mode,
quote state, cutoff, sample size and uncalibrated historical estimates.

Downloads under `/research/soybeans/` include all 105 daily candidates plus
three reference rules, all swing configurations, the 191-trade carry example,
exact daily benchmark returns, four reports and a ZIP evidence pack with source
hashes and original result/protocol JSON. Research remains readable if the
current feed fails or JavaScript is disabled. The separate agricultural
forecast sandbox is collapsed and explicitly labelled when it uses simulated
data; it never supplies the measured strategy scores.

After updating research outputs, refresh the exports, build, and check the MVP:

```sh
npm run export:soybean-research
npm run build
npm run check:soybean-mvp
npm test
```

The production Node server (`npm start`) serves CSV, Markdown and ZIP downloads
with the correct content types, and provides the market/research API. Opening
`dist` on a static-only host preserves historical evidence but cannot provide
current quotes or query the local research database. HTTP/browser verification
requires a runtime that permits localhost listening; three existing research
adapter integration tests bind a local test server.

The **Soybean Intelligence** panel is available at `/fiagro-terminal#soybean-intelligence`
and `/soybeans`. It queries the real `soja_rag` database through
`GET /api/agro/research`. Topic search, custom evidence queries, source links,
publication/capture/reference dates, historical cutoffs and CSV exports use the
same point-in-time retrieval as the research package. The browser checks stored
research every 30 seconds while visible; this does not collect news or invoke an LLM.

On the Fiagro page, **Follow replay date** uses 00:00 UTC at the start of the
selected session. It follows subsequent replay advances. Later captures remain
excluded even when they describe old reports. **Use latest** returns to current
research independently of the historical account. Archive totals describe the
full database; eligible documents respect the selected cutoff and seven-day
availability window. Empty results are never replaced by invented evidence.

The API launches the package's local `.venv/bin/python` in a bounded subprocess.
`SOJA_PYTHON` can select another installed Python interpreter. `SOJA_DATABASE_URL`
and other `SOJA_*` settings are inherited only on the server. SQLite connections
are opened in read-only mode. A local setup from the repository root is:

```sh
cd soja_rag
make setup
make migrate
.venv/bin/sojarag collect
.venv/bin/sojarag index
cd ..
npm run dev
```

An existing migrated/indexed database needs no recollection. Restart the running
development server after installing this API; hot reload of page components does
not necessarily reload server middleware. For a built Node deployment, run
`npm run build` and `npm start`. The server needs Python, the installed research
package and access to its persistent database; uploading only `dist/` to a static
host does not provide the API. Raw archives and the local database stay out of Git.

The AI interpretation panel displays only a completed, recent stored signal with
verified citations available at the signal's own cutoff. Failed runs, future data,
unsupported citations, expired signals and no-evidence abstentions are explicit.
Custom searches retrieve evidence without pretending to generate a new answer.
LLM confidence is labeled as uncalibrated. Retrieval works without an API key.

To generate actual interpretations, configure `ANTHROPIC_API_KEY`, a valid
`SOJA_LLM_MODEL`, its documented `SOJA_LLM_CUTOFF` and your call budget in the
runtime environment, then run the package's `signals` command separately.
Website polling never incurs model calls. New signal runs are picked up on
subsequent refreshes. There is no calibrated price forecast or demonstrated news
alpha implied by this panel. Existing quantitative forecasts remain separate.

Validation: `npm test` includes HTTP cache/concurrency/CSV/error checks for the
adapter; `cd soja_rag && make test` includes read-only access, temporal exclusion,
completed-run selection and citation validation for the website payload.

## Strategy Lab

Open `/strategy-lab` from Paper Trading to backtest Python or C++20 against local B3 COTAHIST daily candles for BOVA11 or PETR4. The backtest has its own R$100,000 balance and exports equity and fills as CSV.

With a local Docker engine running, build the image and enable the endpoint:

```sh
docker build -t eventline-strategy:local strategy-runner
STRATEGY_LAB_ENABLED=1 npm run dev
```

Upload a source file or a ZIP up to 2 MB with one `strategy.py` or `strategy.cpp` at the root or in a top-level folder. Python supports the standard library and local modules. C++ compiles the entry file and supports local headers. Starter strategies are linked in the tab. The strategy reads `date,open,high,low,close,volume` as CSV lines from stdin with no header. It must write and flush one target weight in `[0,1]` per line and send diagnostics to stderr. The target uses information through the current close and is applied at the next open, with fractional units and fees of 0.10% per fill. The last position is marked at the final close. Prices are from the historical files bundled with the project.

The endpoint is enabled by explicit configuration and accepts only loopback connections. It runs one job at a time in a non-root disposable container with networking disabled, bounded resources and no workspace mount. It is intended for local backtesting. Public multi-user execution would require a separate execution service and tenant isolation.
