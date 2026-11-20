import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { completedDailyBars, createSoybeanStrategyMiddleware, createSoybeanStrategyService,
 historicalEstimate, nextSoybeanContract, prequentialCheck, scoreDirections, strategySeries, wilson } from '../server/soybean-strategies.mjs';

const NOW = Date.parse('2026-11-20T12:00:00Z');
const symbols = ['ZSF27.CBT', 'ZSH27.CBT'];
const fixture = JSON.parse(await readFile(new URL('../public/soybean-strategy-benchmark.json', import.meta.url), 'utf8'));
const day = i => new Date(Date.UTC(2020, 0, 1 + i)).toISOString().slice(0, 10);
function chart(symbol, length = 600, offset = 0) {
 const timestamp = Array.from({ length }, (_, i) => Date.UTC(2025, 0, 1 + i, 18) / 1000);
 return { meta: { symbol, exchangeTimezoneName: 'America/Chicago', regularMarketTime: NOW / 1000 - 900, regularMarketPrice: 1200 },
  timestamp, indicators: { quote: [{ close: timestamp.map((_, i) => 900 + .2 * i + Math.sin(i / 5) * 10 + offset) }] } };
}

test('named futures roll to the next listed month and reject arbitrary URLs', () => {
 assert.equal(nextSoybeanContract('ZSX26.CBT'), 'ZSF27.CBT');
 assert.equal(nextSoybeanContract('ZSF27.CBT'), 'ZSH27.CBT');
 assert.throws(() => nextSoybeanContract('ZS=F'));
 assert.throws(() => nextSoybeanContract('https://private/'));
});

test('incomplete exchange-day bars, future observations and contract mismatches cannot train signals', () => {
 const value = chart(symbols[0], 1);
 value.timestamp = [Date.parse('2026-11-19T18:00:00Z') / 1000, Date.parse('2026-11-20T10:00:00Z') / 1000, NOW / 1000 + 86400];
 value.indicators.quote[0].close = [1100, 1200, 1300];
 const completed = completedDailyBars(value, symbols[0], NOW);
 assert.deepEqual(completed.map(row => row.close), [1100]);
 assert.throws(() => completedDailyBars(value, symbols[1], NOW));
});

test('hit scoring waits a session for entry and ignores unobserved outcomes', () => {
 const bars = [100, 110, 105, 105].map((close, i) => ({ date: day(i), close }));
 const scored = scoreDirections(bars, [1, -1, 1, 1]);
 assert.equal(scored.length, 2);
 assert.equal(scored[0].correct, false); // The t→t+2 move is positive, but the held session loses.
 assert.equal(scored[1].flatPrice, true);
 assert.equal(scored[1].correct, false);
 assert.equal(scoreDirections(bars, [0, 0, 1, 1]).length, 0);
});

test('same-side probability requires enough realized observations and never comes from Sharpe', () => {
 const records = Array.from({ length: 40 }, (_, i) => ({ side: 1, correct: i < 24 }));
 const p = historicalEstimate(records, 1);
 assert.equal(p.value, 25 / 42);
 assert.equal(p.calibrated, false);
 assert.equal(historicalEstimate(records, -1).value, null);
 assert.equal(historicalEstimate(records.slice(0, 29), 1).value, null);
 assert.equal(historicalEstimate(records, 0).value, null);
 assert.ok(p.interval95[0] < 24 / 40 && p.interval95[1] > 24 / 40);
 assert.equal(wilson(0, 0), null);
});

test('sparse multi-week contract observations are not scored as daily hits', () => {
 const bars=[{date:'2026-01-01',close:100},{date:'2026-01-12',close:101},{date:'2026-01-13',close:102}];
 assert.equal(scoreDirections(bars,[1,1,1]).length,0);
});

test('prequential probability checks cannot use labels that have not matured', () => {
 const records = Array.from({ length: 100 }, (_, i) => ({ signalDate: day(i), outcomeDate: day(i + 2), side: 1, correct: true }));
 const result = prequentialCheck(records);
 assert.equal(result.n, 69); // 30 complete prior labels first exist at decision 31.
 assert.ok(result.brier < .01);
});

test('future price mutations do not rewrite earlier trend or carry signals', () => {
 const front = Array.from({ length: 400 }, (_, i) => ({ date: day(i), close: 1000 + i + Math.sin(i) }));
 const back = front.map(row => ({ ...row, close: row.close - 10 }));
 const first = strategySeries(front, back, ...symbols);
 const changedFront = front.map((row, i) => i >= 350 ? { ...row, close: row.close * 10 } : row);
 const second = strategySeries(changedFront, back, ...symbols);
 for (const key of ['trend', 'carry', 'trend_carry']) assert.deepEqual(first[key].slice(0, 350), second[key].slice(0, 350));
 assert.equal(first.trend[254], null);
 assert.ok(Number.isFinite(first.trend[255]));
 assert.equal(first.carry[61], null);
 assert.equal(first.carry[62], 1);
});

test('missing second-leg dates do not get forward-filled into a carry quote', () => {
 const front = Array.from({ length: 300 }, (_, i) => ({ date: day(i), close: 1000 + i }));
 const back = front.slice(0, -1).map(row => ({ ...row, close: row.close - 10 }));
 const series = strategySeries(front, back, ...symbols);
 assert.equal(series.carry.at(-1), null);
 assert.equal(series.trend_carry.at(-1), null);
 assert.ok(Number.isFinite(series.trend.at(-1)));
});

test('a provider failure yields a visibly dated benchmark, never a fabricated live signal', async () => {
 const service = createSoybeanStrategyService({ clock: () => NOW, benchmarkLoader: async () => fixture,
  liveLoader: async () => ({ contract: symbols[0] }), chartLoader: async () => { throw new Error('provider secret'); } });
 const value = await service();
 assert.equal(value.mode, 'archive');
 assert.equal(value.cutoff, '2024-03-28');
 assert.equal(value.quote, null);
 assert.equal(value.requestedContract, symbols[0]);
 assert.equal(value.strategies.length, 3);
 assert.ok(value.strategies.every(row => row.accuracy.n > 0));
 assert.doesNotMatch(JSON.stringify(value), /provider secret/);
});

test('current named-contract statistics stay separate from the archived benchmark', async () => {
 const service = createSoybeanStrategyService({ clock: () => NOW, benchmarkLoader: async () => fixture,
  liveLoader: async () => ({ contract: symbols[0] }), chartLoader: async symbol => chart(symbol, 688, symbol === symbols[1] ? -10 : 0) });
 const value = await service();
 assert.equal(value.mode, 'snapshot');
 assert.equal(value.contract, symbols[0]);
 assert.equal(value.benchmark.end, '2024-03-28');
 assert.ok(value.strategies.every(row => row.cutoff > '2026-01-01'));
 assert.ok(value.strategies.every(row => row.accuracy.lastOutcome > '2026-01-01'));
 assert.ok(value.strategies.every(row => row.probability.calibrated === false));
});

test('unverified second contract disables carry but preserves the independent trend', async () => {
 const service = createSoybeanStrategyService({ clock: () => NOW, benchmarkLoader: async () => fixture,
  liveLoader: async () => ({ contract: symbols[0] }), chartLoader: async () => chart(symbols[0], 688) });
 const value = await service();
 assert.equal(value.mode, 'partial');
 assert.notEqual(value.strategies[0].side, null);
 assert.equal(value.strategies[1].signal, 'unavailable');
 assert.equal(value.strategies[2].probability, null);
});

test('short named-contract histories cannot inherit the archived probability', async () => {
 const recentChart = symbol => {
  const data = chart(symbol, 17);
  data.timestamp = data.timestamp.map((_, i) => Date.parse(`2026-11-${String(i + 1).padStart(2, '0')}T18:00:00Z`) / 1000);
  return data;
 };
 const service = createSoybeanStrategyService({ clock: () => NOW, benchmarkLoader: async () => fixture,
  liveLoader: async () => ({ contract: symbols[0] }), chartLoader: async symbol => recentChart(symbol) });
 const value = await service();
 assert.equal(value.mode, 'partial');
 assert.ok(value.strategies.every(row => row.probability === null && row.accuracy.n === 0));
 assert.ok(value.benchmark.strategies.every(row => row.accuracy.n > 0));
});

test('concurrent page polls share the same bounded refresh', async () => {
 let calls = 0;
 const service = createSoybeanStrategyService({ clock: () => NOW, benchmarkLoader: async () => { calls++; return fixture; },
  liveLoader: async () => { throw new Error('offline'); } });
 const [a, b] = await Promise.all([service(), service()]);
 assert.deepEqual(a, b); await service(); assert.equal(calls, 1);
});

test('HTTP handler rejects mutations and does not expose backend errors', async () => {
 const handler = createSoybeanStrategyMiddleware(async () => { throw new Error('private-token'); });
 const response = () => ({ status: null, headers: null, body: '',
  writeHead(status, headers) { this.status = status; this.headers = headers; },
  end(body) { this.body = body; } });
 const post = response(); await handler({ method: 'POST' }, post);
 assert.equal(post.status, 405); assert.equal(post.headers.Allow, 'GET');
 const get = response(); await handler({ method: 'GET' }, get);
 assert.equal(get.status, 503); assert.equal(get.headers['Cache-Control'], 'no-store');
 assert.doesNotMatch(get.body, /private-token/);
});
