import { agroLiveMiddleware } from './agro-live.mjs';
import { agroResearchMiddleware } from './agro-research.mjs';
import { soybeanStrategyMiddleware } from './soybean-strategies.mjs';
import { fiagroPredictionMiddleware } from './fiagro-predictions.mjs';
import { fiagroNewsMiddleware } from './fiagro-news.mjs';
import { strategyApi } from './strategy-api.mjs';
import { researchFeeds } from './research-feeds.mjs';
import { fixedIncomeMiddleware } from './fixed-income.mjs';
import { ipoMiddleware } from './ipo-api.mjs';
import { stockStreamMiddleware } from './stock-stream.mjs';
const cache = new Map();
const pending = new Map();
const ranges = new Set(['1mo', '3mo', '6mo', '1y', '5y']);
export const financialTypes = ['TotalRevenue', 'NetIncome', 'DilutedEPS', 'GrossProfit', 'OperatingIncome', 'TotalAssets', 'TotalLiabilitiesNetMinorityInterest', 'StockholdersEquity', 'TotalDebt', 'OperatingCashFlow', 'CapitalExpenditure', 'FreeCashFlow'];

async function retrieve(url, ttl) {
  const hit = cache.get(url);
  if (hit && Date.now() - hit.time < ttl) return hit.value;
  if (pending.has(url)) return pending.get(url);
  const task = (async () => {
    const response = await fetch(url, { signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new Error(`Data provider returned ${response.status}. Please retry later.`);
    const value = await response.json();
    if (cache.size > 1000) cache.clear();
    cache.set(url, { value, time: Date.now() });
    return value;
  })();
  pending.set(url, task);
  try { return await task; } finally { pending.delete(url); }
}

export async function getMarketData(kind, symbol, range = '1y') {
  if (kind === 'trending') {
    const raw = await retrieve('https://query1.finance.yahoo.com/v1/finance/trending/US?count=30', 300000);
    const result = raw.finance?.result?.[0];
    if (!Array.isArray(result?.quotes)) throw new Error('Trending data is currently unavailable.');
    const seen = new Set();
    const items = result.quotes.flatMap((item, index) => {
      if (typeof item.symbol !== 'string' || !/^[A-Z0-9][A-Z0-9.\-^=]{0,14}$/.test(item.symbol) || seen.has(item.symbol)) return [];
      seen.add(item.symbol);
      return [{ symbol: item.symbol, rank: index + 1 }];
    });
    return { items, updatedAt: Number.isFinite(result.jobTimestamp) ? new Date(result.jobTimestamp).toISOString() : null, fetchedAt: new Date().toISOString(), source: 'Yahoo Finance US trending', cacheSeconds: 300 };
  }
  if (!/^[A-Z0-9][A-Z0-9.\-^=]{0,14}$/.test(symbol)) throw new Error('Invalid ticker.');
  const ticker = encodeURIComponent(symbol.endsWith('.SA') ? symbol : symbol.replaceAll('.', '-'));
  if (kind === 'chart') {
    if (!ranges.has(range)) throw new Error('Unsupported chart range.');
    const raw = await retrieve(`https://query1.finance.yahoo.com/v8/finance/chart/${ticker}?range=${range}&interval=1d`, 60000);
    const data = raw.chart?.result?.[0];
    if (!data) throw new Error('Price data is unavailable for this symbol.');
    const m = data.meta;
    const q = data.indicators.quote[0];
    const points = (data.timestamp || []).map((time, i) => ({ time, close: q.close[i], volume: q.volume[i], open: q.open[i], high: q.high[i], low: q.low[i] })).filter(p => Number.isFinite(p.close));
    // Previous daily bar, never the range's chartPreviousClose baseline.
    const today = new Date(m.regularMarketTime * 1000).toISOString().slice(0, 10);
    const previous = points.filter(p => new Date(p.time * 1000).toISOString().slice(0, 10) < today).at(-1)?.close ?? null;
    return { symbol, name: m.longName || m.shortName || symbol, currency: m.currency, exchange: m.fullExchangeName, price: m.regularMarketPrice, time: m.regularMarketTime, previous, change: previous ? (m.regularMarketPrice / previous - 1) * 100 : null, high: m.regularMarketDayHigh, low: m.regularMarketDayLow, high52: m.fiftyTwoWeekHigh, low52: m.fiftyTwoWeekLow, volume: m.regularMarketVolume, points, source: 'Yahoo Finance · unofficial public endpoint', fetchedAt: new Date().toISOString() };
  }
  if (kind === 'financials') {
    const types = financialTypes.map(t => `annual${t}`).join(',');
    const raw = await retrieve(`https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/${ticker}?type=${types}&period1=1546300800&period2=${Math.floor(Date.now()/1000)}`, 3600000);
    const records = {};
    for (const series of raw.timeseries?.result || []) {
      const type = series.meta.type[0];
      records[type.replace('annual', '')] = (series[type] || []).map(r => ({ date: r.asOfDate, value: r.reportedValue?.raw, currency: r.currencyCode })).filter(r => Number.isFinite(r.value));
    }
    if (!Object.values(records).some(r => r.length)) throw new Error('Financial statements are unavailable for this company.');
    return { records, source: 'Yahoo Finance · annual reported financials', fetchedAt: new Date().toISOString() };
  }
  throw new Error('Unknown data request.');
}

export function marketApiMiddleware(req, res, next) {
  if (req.url?.startsWith('/api/ipos/')) return void ipoMiddleware(req, res);
  if ((req.url || '').split('?')[0] === '/api/markets/stream') return stockStreamMiddleware(req, res, next);
  const url = new URL(req.url || '/', 'http://localhost');
  if (url.pathname === '/api/health') {
    res.writeHead(req.method === 'GET' ? 200 : 405, {
      'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'Allow': 'GET',
    });
    return res.end(JSON.stringify(req.method === 'GET'
      ? { status: 'ok', service: 'Sojados', runtime: 'node' }
      : { error: 'Method not allowed' }));
  }
  if (url.pathname === '/api/agro/live') return void agroLiveMiddleware(req,res);
  if (url.pathname === '/api/agro/research') return void agroResearchMiddleware(req,res);
  if (url.pathname === '/api/agro/strategies') return void soybeanStrategyMiddleware(req,res);
  if (url.pathname === '/api/fiagro/predictions') return void fiagroPredictionMiddleware(req,res);
  if (url.pathname === '/api/fiagro/news') return void fiagroNewsMiddleware(req,res);
  if (url.pathname.startsWith('/api/fixed-income/')) return void fixedIncomeMiddleware(req,res,url.pathname.split('/').at(-1));
  if (url.pathname.startsWith('/api/research/')) return void researchFeeds(req,res,url.pathname);
  if (url.pathname === '/api/strategy') return void strategyApi(req,res,url);
  if (!url.pathname.startsWith('/api/markets/')) return next();
  if (req.method !== 'GET') { res.writeHead(405); return res.end(); }
  const kind = url.pathname.split('/').at(-1);
  const symbol = (url.searchParams.get('symbol') || '').toUpperCase();
  getMarketData(kind, symbol, url.searchParams.get('range') || '1y').then(data => {
    res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify(data));
  }).catch(error => {
    res.writeHead(502, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: error.message || 'The data provider is unavailable.' }));
  });
}

export function marketApiPlugin() {
  return { name: 'eventline-market-api', configureServer(server) { server.middlewares.use(marketApiMiddleware); }, configurePreviewServer(server) { server.middlewares.use(marketApiMiddleware); } };
}
