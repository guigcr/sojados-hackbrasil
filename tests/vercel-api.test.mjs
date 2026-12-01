import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer, request } from 'node:http';
import { once } from 'node:events';
import handler from '../api/[...path].js';

async function serve(t) {
  const server = createServer(handler);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise(resolve => {
    server.closeAllConnections();
    server.close(resolve);
  }));
  return (path, method = 'GET') => new Promise((resolve, reject) => {
    const req = request({ hostname: '127.0.0.1', port: server.address().port, path, method }, res => {
      const chunks = [];
      res.on('data', chunk => chunks.push(chunk));
      res.on('end', () => resolve({
        status: res.statusCode, headers: res.headers, text: Buffer.concat(chunks).toString(),
      }));
      res.on('error', reject);
    });
    req.on('error', reject);
    req.end();
  });
}

test('Vercel entry point serves health, API errors and local-only capabilities over HTTP', async t => {
  const get = await serve(t);

  await t.test('health identifies the serverless entry point; missing APIs return JSON', async () => {
    const health = await get('/api/health');
    assert.equal(health.status, 200);
    assert.deepEqual(JSON.parse(health.text), { status: 'ok', service: 'Sojados', runtime: 'vercel-node' });
    const missing = await get('/api/does-not-exist');
    assert.equal(missing.status, 404);
    assert.match(missing.headers['content-type'], /application\/json/);
    assert.ok(JSON.parse(missing.text).error);
  });

  await t.test('awaits asynchronous market data and preserves query parameters', async t => {
    const time = Math.floor(Date.parse('2026-11-27T20:00:00Z') / 1000);
    const calls = [];
    t.mock.method(globalThis, 'fetch', async url => {
      calls.push(String(url));
      // Fulfill on a later event-loop turn, as a real provider would.
      await new Promise(resolve => setImmediate(resolve));
      return { ok: true, json: async () => ({ chart: { result: [{
        meta: { regularMarketPrice: 102, regularMarketTime: time, currency: 'BRL' },
        timestamp: [time - 86400, time],
        indicators: { quote: [{ close: [100, 102], open: [99, 101], high: [101, 103], low: [98, 100], volume: [1000, 2000] }] },
      }] } }) };
    });
    const response = await get('/api/markets/chart?symbol=KNCA11.SA&range=3mo');
    assert.equal(response.status, 200);
    const data = JSON.parse(response.text);
    assert.equal(data.symbol, 'KNCA11.SA');
    assert.equal(data.currency, 'BRL');
    assert.equal(data.points.length, 2);
    assert.equal(data.previous, 100);
    assert.ok(calls[0].includes('KNCA11.SA?range=3mo&interval=1d'));
  });

  await t.test('serves the selected fund archive when the provider is offline', async t => {
    t.mock.method(globalThis, 'fetch', async () => { throw new Error('offline'); });
    const response = await get('/api/fiagro/predictions?symbol=KNCA11&horizon=1d');
    assert.equal(response.status, 200);
    const data = JSON.parse(response.text);
    assert.equal(data.symbol, 'KNCA11');
    assert.equal(data.currency, 'BRL');
    assert.equal(data.mode, 'archive');
    assert.equal(data.captureEligible, false);
    assert.ok(data.points.length > 60);
    assert.ok(data.predictions.length > 0);
    assert.equal(data.quote, null);
  });

  await t.test('does not attempt local Python or accept public code uploads', async () => {
    const research = await get('/api/agro/research?theme=oferta_eua');
    assert.equal(research.status, 503);
    assert.equal(JSON.parse(research.text).code, 'LOCAL_RESEARCH_ONLY');
    const upload = await get('/api/strategy', 'POST');
    assert.equal(upload.status, 405);
    assert.equal(upload.headers.allow, 'GET');
  });

  await t.test('stream returns a finite snapshot status instead of a persistent connection', async () => {
    const stream = await get('/api/markets/stream?symbols=AAPL');
    assert.equal(stream.status, 200);
    assert.match(stream.headers['content-type'], /text\/event-stream/);
    assert.match(stream.text, /event: status/);
    const status = JSON.parse(stream.text.split('data: ')[1].trim());
    assert.equal(status.state, 'unconfigured');
  });

  await t.test('keeps the bundled moving-average backtest available without Docker', async () => {
    const response = await get('/api/strategy?symbol=BOVA11&preset=sma');
    assert.equal(response.status, 200);
    const result = JSON.parse(response.text);
    assert.equal(result.symbol, 'BOVA11');
    assert.equal(result.currency, 'BRL');
    assert.ok(result.bars.length > 20);
    assert.ok(Array.isArray(result.equity) && result.equity.length > 20);
  });
});
