import { readFile } from 'node:fs/promises';
import { getAgroLive } from './agro-live.mjs';

const IDS = ['trend', 'carry', 'trend_carry'];
const LABELS = { trend: 'Trend following', carry: 'Futures carry', trend_carry: 'Trend + carry' };
const MONTHS = 'FHKNQUX';
const MONTH_NUMBER = { F: 1, H: 3, K: 5, N: 7, Q: 8, U: 9, X: 11 };
const REFRESH_MS = 15_000;
const MIN_PROBABILITY_SAMPLE = 30;
const finite = value => typeof value === 'number' && Number.isFinite(value);
const sign = value => Math.abs(value) < 1e-12 ? 0 : Math.sign(value);

export function nextSoybeanContract(symbol) {
 const match = /^ZS([FHKNQUX])(\d{2})\.CBT$/.exec(symbol);
 if (!match) throw new Error('A named soybean contract is required.');
 const pos = MONTHS.indexOf(match[1]);
 const year = Number(match[2]) + Number(pos === MONTHS.length - 1);
 return `ZS${MONTHS[(pos + 1) % MONTHS.length]}${String(year % 100).padStart(2, '0')}.CBT`;
}

function tenor(front, back) {
 const value = symbol => 2000 + Number(symbol.slice(3, 5)) + MONTH_NUMBER[symbol[2]] / 12;
 return value(back) - value(front);
}

export function completedDailyBars(chart, symbol, now = Date.now()) {
 if (chart?.meta?.symbol !== symbol) throw new Error('Provider contract mismatch.');
 const formatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: chart.meta.exchangeTimezoneName || 'America/Chicago', year: 'numeric', month: '2-digit', day: '2-digit',
 });
 const today = formatter.format(new Date(now));
 const closes = chart.indicators?.quote?.[0]?.close || [];
 const unique = new Map();
 for (const [i, time] of (chart.timestamp || []).entries()) {
  if (!finite(time) || time <= 0 || time * 1000 > now || !finite(closes[i]) || closes[i] <= 0) continue;
  const date = formatter.format(new Date(time * 1000));
  if (date >= today) continue;
  const previous = unique.get(date);
  if (!previous || time > previous.time) unique.set(date, { date, time, close: closes[i] });
 }
 return [...unique.values()].sort((a, b) => a.time - b.time);
}

// pandas-compatible adjusted EWMA; gaps never become invented curve quotes.
export function ewma(values, span, minimum) {
 const decay = 1 - 2 / (span + 1);
 let numerator = 0, denominator = 0, count = 0;
 return values.map(value => {
  numerator *= decay; denominator *= decay;
  if (finite(value)) { numerator += value; denominator += 1; count++; }
  return count >= minimum && denominator > 0 ? numerator / denominator : null;
 });
}

export function strategySeries(front, back, frontSymbol, backSymbol) {
 const prices = front.map(bar => bar.close);
 const components = [16, 32, 64].map(fast => {
  const f = ewma(prices, fast, fast), slow = ewma(prices, fast * 4, fast * 4);
  return f.map((value, i) => finite(value) && finite(slow[i]) ? sign(value - slow[i]) : null);
 });
 const trend = front.map((_, i) => {
  const ready = components.map(series => series[i]).filter(finite);
  return ready.length ? ready.reduce((a, b) => a + b, 0) / ready.length : null;
 });
 const byDate = new Map(back.map(bar => [bar.date, bar.close]));
 const years = tenor(frontSymbol, backSymbol);
 const rawCarry = front.map(bar => {
  const far = byDate.get(bar.date);
  return finite(far) && years > 0 ? (bar.close - far) / years / bar.close : null;
 });
 const smoothCarry = ewma(rawCarry, 90, 63);
 const carry = smoothCarry.map((value, i) => finite(value) && finite(rawCarry[i]) ? sign(value) : null);
 const combined = trend.map((value, i) => finite(value) && finite(carry[i]) ? (value + carry[i]) / 2 : null);
 // Require the complete ensemble before publishing or scoring trend decisions.
 const warmup = 255;
 for (let i = 0; i < Math.min(warmup, front.length); i++) { trend[i] = null; combined[i] = null; }
 return { trend, carry, trend_carry: combined };
}

export function scoreDirections(bars, signals) {
 const records = [];
 for (let i = 0; i + 2 < bars.length; i++) {
  if (!finite(signals[i]) || sign(signals[i]) === 0) continue;
  const entryGap = Date.parse(bars[i + 1].date) - Date.parse(bars[i].date);
  const outcomeGap = Date.parse(bars[i + 2].date) - Date.parse(bars[i + 1].date);
  // A sparse far-dated contract must not turn a multi-week move into a daily hit.
  if (entryGap <= 0 || outcomeGap <= 0 || entryGap > 4 * 86400_000 || outcomeGap > 4 * 86400_000) continue;
  const side = sign(signals[i]);
  const move = bars[i + 2].close - bars[i + 1].close;
  records.push({ signalDate: bars[i].date, outcomeDate: bars[i + 2].date,
   side, correct: side * move > 0, flatPrice: move === 0 });
 }
 return records;
}

export function wilson(wins, n) {
 if (!n) return null;
 const z = 1.959963984540054, p = wins / n, denominator = 1 + z * z / n;
 const center = (p + z * z / (2 * n)) / denominator;
 const radius = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator;
 return [Math.max(0, center - radius), Math.min(1, center + radius)];
}

function summary(records) {
 const wins = records.filter(record => record.correct).length;
 return { n: records.length, wins, rate: records.length ? wins / records.length : null,
  interval95: wilson(wins, records.length), flatPrices: records.filter(record => record.flatPrice).length,
  firstOutcome: records[0]?.outcomeDate || null, lastOutcome: records.at(-1)?.outcomeDate || null };
}

export function historicalEstimate(records, side) {
 const matched = records.filter(record => record.side === side);
 const stats = summary(matched);
 return { value: side !== 0 && stats.n >= MIN_PROBABILITY_SAMPLE ? (stats.wins + 1) / (stats.n + 2) : null,
  n: stats.n, wins: stats.wins, interval95: stats.interval95, side, calibrated: false,
  method: 'Beta(1,1) smoothed historical hit frequency for the same side',
  reason: side === 0 ? 'No position: no directional outcome to predict.'
   : stats.n < MIN_PROBABILITY_SAMPLE ? 'At least 30 realized same-side decisions are required.' : null };
}

export function prequentialCheck(records) {
 const counts = { '-1': { n: 0, wins: 0 }, '1': { n: 0, wins: 0 } };
 let available = 0, squaredError = 0, n = 0;
 for (let i = 0; i < records.length; i++) {
  const record = records[i];
  while (available < i && records[available].outcomeDate <= record.signalDate) {
   const known = records[available++];
   counts[known.side].n++; counts[known.side].wins += Number(known.correct);
  }
  const past = counts[record.side];
  if (past.n < MIN_PROBABILITY_SAMPLE) continue;
  const p = (past.wins + 1) / (past.n + 2);
  squaredError += (p - Number(record.correct)) ** 2; n++;
 }
 return { n, brier: n ? squaredError / n : null, halfProbabilityBrier: n ? .25 : null,
  method: 'Chronological check; each estimate uses only outcomes already realized at that decision.' };
}

function card(id, value, records, cutoff, reason = null) {
 const side = finite(value) ? sign(value) : null;
 return { id, label: LABELS[id], side, strength: finite(value) ? value : null,
  signal: side === null ? 'unavailable' : side > 0 ? 'long' : side < 0 ? 'short' : 'flat',
  cutoff, reason, accuracy: summary(records),
  probability: side === null ? null : historicalEstimate(records, side),
  probabilityCheck: prequentialCheck(records) };
}

const chartCache = new Map(), chartPending = new Map();
async function providerChart(symbol) {
 const hit = chartCache.get(symbol);
 if (hit && Date.now() - hit.time < 300_000) return hit.data;
 if (!chartPending.has(symbol)) chartPending.set(symbol, (async () => {
  const response = await fetch('https://query1.finance.yahoo.com/v8/finance/chart/' + encodeURIComponent(symbol) + '?range=5y&interval=1d', { signal: AbortSignal.timeout(8000) });
  if (!response.ok) throw new Error('Daily contract history unavailable.');
  const result = (await response.json()).chart?.result?.[0];
  if (!result) throw new Error('Missing daily history.');
  if (chartCache.size >= 6) chartCache.delete(chartCache.keys().next().value);
  chartCache.set(symbol, { data: result, time: Date.now() }); return result;
 })().finally(() => chartPending.delete(symbol)));
 return chartPending.get(symbol);
}

const loadBenchmark = async () => JSON.parse(await readFile(new URL('../public/soybean-strategy-benchmark.json', import.meta.url), 'utf8'));

export function createSoybeanStrategyService({ liveLoader = getAgroLive, chartLoader = providerChart,
 benchmarkLoader = loadBenchmark, clock = Date.now } = {}) {
 let cached, pending;
 async function refresh() {
  const now = clock(), checkedAt = new Date(now).toISOString();
  const benchmark = await benchmarkLoader();
  if (benchmark.version !== 1 || !IDS.every(id => benchmark.strategies.some(row => row.id === id))) throw new Error('Missing strategy benchmark.');
  const history = { start: benchmark.start, end: benchmark.end, source: benchmark.source,
   definition: benchmark.definition, strategies: benchmark.strategies.map(row => ({
    id: row.id, label: LABELS[row.id], accuracy: summary(row.records), metrics: row.metrics,
   })) };
  let live;
  try { live = await liveLoader(); } catch { /* The dated benchmark remains available. */ }
  const requestedContract = live?.contract || null;
  let frontSymbol = requestedContract, backSymbol, front, back = [], chart;
  let curveError = null;
  try {
   backSymbol = nextSoybeanContract(frontSymbol);
   const expirationMonth = 2000 + Number(frontSymbol.slice(3, 5)) + (MONTH_NUMBER[frontSymbol[2]] - 1) / 12;
   const today = new Date(now);
   if (expirationMonth < today.getUTCFullYear() + today.getUTCMonth() / 12) throw new Error('Expired requested contract.');
   const [first, second] = await Promise.allSettled([chartLoader(frontSymbol), chartLoader(backSymbol)]);
   if (first.status !== 'fulfilled') throw new Error('Current contract history unavailable.');
   chart = first.value;
   if (finite(chart.meta?.expireDate) && chart.meta.expireDate * 1000 <= now) throw new Error('Expired requested contract.');
   front = completedDailyBars(chart, frontSymbol, now);
   if (!front.length) throw new Error('No completed daily bars.');
   if (second.status === 'fulfilled') {
    try { back = completedDailyBars(second.value, backSymbol, now); }
    catch { curveError = 'The second contract could not be verified.'; }
   } else curveError = 'The second contract is unavailable. Carry cannot be computed.';
  } catch {
   return { version: 1, mode: 'archive', checkedAt, refreshSeconds: 15,
    contract: benchmark.contract, comparisonContract: benchmark.comparisonContract,
    requestedContract, quote: null, cutoff: benchmark.end, source: benchmark.source,
    warning: 'Current named-contract history is unavailable. These are archived signals, not current trading signals.',
    strategies: benchmark.strategies.map(row => card(row.id, row.side, row.records, benchmark.end)), benchmark: history };
  }
  const series = strategySeries(front, back, frontSymbol, backSymbol);
  const cutoff = front.at(-1).date;
  const old = now - Date.parse(cutoff + 'T00:00:00Z') > 7 * 86400_000;
  const rows = IDS.map(id => {
   const value = series[id].at(-1);
   const reason = !finite(value) ? id === 'trend' ? 'Needs 256 completed daily bars for the full trend ensemble.'
    : curveError || 'Needs at least 63 same-date curve observations and the full trend ensemble for the combination.' : null;
   return card(id, value, scoreDirections(front, series[id]), cutoff, reason);
  });
  let quote = live?.quote;
  if (!quote && finite(chart.meta?.regularMarketPrice) && finite(chart.meta?.regularMarketTime)) {
   quote = { price: chart.meta.regularMarketPrice, time: new Date(chart.meta.regularMarketTime * 1000).toISOString() };
  }
  if (!finite(quote?.price) || quote.price <= 0 || !Number.isFinite(Date.parse(quote?.time)) || Date.parse(quote.time) > now + 60_000) quote = null;
  const quoteAgeSeconds = quote ? Math.max(0, Math.floor((now - Date.parse(quote.time)) / 1000)) : null;
  const quoteState = !quote ? 'missing' : live?.mode === 'last-known' ? 'last-known' : quoteAgeSeconds > 900 ? 'delayed' : 'snapshot';
  return { version: 1, mode: old ? 'stale' : rows.some(row => row.side === null) ? 'partial' : 'snapshot',
   checkedAt, refreshSeconds: 15, contract: frontSymbol, comparisonContract: backSymbol,
   requestedContract, quote, quoteAgeSeconds, quoteState, cutoff, source: 'Yahoo Finance · named contracts · unofficial, provider delay may apply',
   warning: old ? 'Daily observations are more than seven days old. These are not current trading signals.' : curveError,
   observations: front.length, strategies: rows, benchmark: history,
   probabilityScope: 'Same named-contract history only. Historical frequencies are not calibrated predictive probabilities. Benchmark accuracy is shown separately.' };
 }
 return async function get() {
  if (cached && clock() - cached.time < REFRESH_MS) return cached.data;
  if (!pending) pending = refresh().then(data => { cached = { time: clock(), data }; return data; }).finally(() => { pending = undefined; });
  return pending;
 };
}

export function createSoybeanStrategyMiddleware(service = createSoybeanStrategyService()) {
 return async (req, res) => {
  const headers = { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' };
  if (req.method !== 'GET') { res.writeHead(405, { ...headers, Allow: 'GET' }); return res.end(JSON.stringify({ error: 'Strategy signals support GET only.' })); }
  try { const result = await service(); res.writeHead(200, headers); res.end(JSON.stringify(result)); }
  catch { res.writeHead(503, headers); res.end(JSON.stringify({ error: 'Soybean strategy evidence is unavailable. Please retry.' })); }
 };
}

export const soybeanStrategyMiddleware = createSoybeanStrategyMiddleware();
