import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { initResearchLab, matchesResearchRow } from '../src/scripts/soybean-research-lab.js';

const rootUrl = new URL('../', import.meta.url);
const readJson = async path => JSON.parse(await readFile(new URL(path, rootUrl), 'utf8'));

test('research exports preserve metric definitions, samples and failed swing validation', async () => {
 const research = await readJson('public/research/soybeans/research.json');
 assert.equal(research.dailyCandidates.length, 105);
 assert.equal(research.representatives.length, 36);
 assert.equal(research.swingModels.length, 8);
 assert.equal(research.livePromoted, false);
 assert.equal(research.prospectiveConfirmed, false);
 assert.equal(research.dailyTargetConfirmed, false);
 for (const source of research.sources) {
  const bytes = await readFile(new URL(`previsao/saidas/${source.study}/resultado.json`, rootUrl));
  assert.equal(source.sha256, createHash('sha256').update(bytes).digest('hex'));
 }
 for (const row of research.dailyCandidates) {
  for (const sample of [row.validation, row.comparison]) {
   assert.equal(sample.rate, sample.n ? sample.wins / sample.n : null);
   assert.ok(sample.coverage >= 0 && sample.coverage <= 1);
  }
 }
 for (const row of research.swingModels) {
  assert.ok(row.validation.profitFactor < 1);
  assert.ok(row.validation.netSharpe < 0);
  assert.equal(row.comparison.roundTripWinRate, row.comparison.wins / row.comparison.trades);
 }
 const example = research.swingModels.find(row => row.comparison.id === 'carry_tp0.5_sl2.5');
 assert.equal(example.comparison.wins, 127);
 assert.equal(example.comparison.trades, 191);
 assert.ok(example.comparison.blockInterval95[0] < .6);
});

test('benchmark chart endpoints reconcile with original measured net P&L', async () => {
 const research = await readJson('public/research/soybeans/research.json');
 const benchmark = await readJson('previsao/saidas/benchmark_soja/resultado.json');
 for (const curve of research.curves) {
  const metrics = benchmark.metrics.find(row => row.period === 'holdout' && row.strategy === curve.id);
  assert.ok(Math.abs(curve.points.at(-1).pnl - metrics.total_return) < 1e-10);
  assert.equal(curve.points[0].date, '2020-01-02');
  assert.equal(curve.points.at(-1).date, research.comparisonPeriod[1]);
  assert.ok(curve.points.every(point => Number.isFinite(point.pnl)));
 }
});

test('research filters combine a literal case-insensitive query and selected family', () => {
 const row = {search:'Carry + trend agreement', family:'classical'};
 assert.equal(matchesResearchRow(row, ' CARRY ', 'classical'), true);
 assert.equal(matchesResearchRow(row, 'carry', 'advanced'), false);
 assert.equal(matchesResearchRow(row, '<script>'), false);
 assert.equal(matchesResearchRow(row, 'nonexistent'), false);
 assert.equal(matchesResearchRow(row), true);
});

class Element {
 constructor(dataset = {}) { this.dataset = dataset; this.attrs = {}; this.events = {}; this.value = ''; this.hidden = false; this.disabled = true; this.style = {}; }
 addEventListener(event, fn) { this.events[event] = fn; }
 setAttribute(name, value) { this.attrs[name] = value; }
 getAttribute(name) { return this.attrs[name]; }
 trigger(event) { this.events[event]?.(); }
}

test('workspace controls switch metric scope, filter empty results and toggle chart series', () => {
 const ids = Object.fromEntries(['soy-lab-search','soy-lab-family','soy-lab-count','soy-lab-swing-count',
  'soy-lab-daily-empty','soy-lab-swing-empty','soy-lab-daily','soy-lab-swing','soy-lab-family-label']
  .map(id => [id, new Element()]));
 ids['soy-lab-family'].value = 'all';
 const views = ['daily','swing'].map(labView => new Element({labView}));
 const daily = [new Element({family:'baseline',search:'Futures carry'}),new Element({family:'advanced',search:'Recurrent memory'})];
 const swing = [new Element({search:'futures carry 0.5 2.5'}),new Element({search:'trend following 0.5 2.5'})];
 const curveButton = new Element({curve:'carry'}); curveButton.attrs['aria-pressed'] = 'true';
 const path = new Element();
 const root = {querySelector: selector => selector === '[data-series="carry"]' ? path : ids[selector.slice(1)],
  querySelectorAll: selector => ({'[data-lab-view]':views,'[data-lab-row]':daily,'[data-swing-row]':swing,'[data-curve]':[curveButton]})[selector],
  contains: () => false};
 const saved = Object.fromEntries(['document','window','location','HTMLDetailsElement'].map(key => [key, Object.getOwnPropertyDescriptor(globalThis,key)]));
 try {
  Object.defineProperties(globalThis, {
   document:{value:{getElementById:()=>null},configurable:true},
   window:{value:{addEventListener(){}},configurable:true},
   location:{value:{hash:''},configurable:true},
   HTMLDetailsElement:{value:class {},configurable:true},
  });
  initResearchLab(root);
  assert.equal(ids['soy-lab-swing'].hidden, true);
  assert.equal(views[0].disabled, false);
  ids['soy-lab-family'].value = 'advanced'; ids['soy-lab-family'].trigger('change');
  assert.equal(daily[0].hidden, true); assert.equal(daily[1].hidden, false);
  views[1].trigger('click');
  assert.equal(ids['soy-lab-daily'].hidden, true);
  assert.equal(ids['soy-lab-family-label'].hidden, true);
  assert.equal(views[1].getAttribute('aria-pressed'), 'true');
  ids['soy-lab-search'].value = 'carry'; ids['soy-lab-search'].trigger('input');
  assert.equal(swing[0].hidden, false); assert.equal(swing[1].hidden, true);
  ids['soy-lab-search'].value = 'missing'; ids['soy-lab-search'].trigger('input');
  assert.equal(ids['soy-lab-swing-empty'].hidden, false);
  curveButton.trigger('click'); assert.equal(path.style.display, 'none');
  curveButton.trigger('click'); assert.equal(path.style.display, '');
 } finally {
  for (const [key,descriptor] of Object.entries(saved)) {
   if (descriptor) Object.defineProperty(globalThis,key,descriptor); else delete globalThis[key];
  }
 }
});
