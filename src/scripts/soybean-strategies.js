import { downloadCsv } from './market-csv.js';

const root = document.getElementById('soybean-strategies');
const el = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[character]));
const pct = value => Number.isFinite(value) ? (value * 100).toFixed(1) + '%' : '—';
const decimal = value => Number.isFinite(value) ? value.toFixed(2) : '—';
const interval = value => Array.isArray(value) && value.every(Number.isFinite) ? value.map(pct).join(' – ') : '—';
const stamp = value => Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString('en-GB', { timeZone: 'UTC', hour12: false }) + ' UTC' : 'No quote available';
const rules = { trend: '16/64, 32/128 and 64/256-day EWMA ensemble', carry: 'Smoothed price slope between named futures', trend_carry: 'Equal-weight trend and carry signals' };
let timer, busy = false, last;

function cards(data) {
 return data.strategies.map(row => {
  const p = row.probability, accuracy = row.accuracy;
  const archive = data.mode === 'archive' || data.mode === 'stale';
  const name = { long: 'Long', short: 'Short', flat: 'No position', unavailable: 'Unavailable' }[row.signal] || 'Unavailable';
  const estimateNote = row.signal === 'flat' ? 'No position · no hit probability'
   : Number.isFinite(p?.value) ? `${p.n} realized ${p.side > 0 ? 'long' : 'short'} signals · historical estimate`
    : p?.reason || row.reason || 'Insufficient same-side history';
  return `<article class="soy-strategy-card" data-featured="${row.id === 'trend_carry'}">
   <div class="soy-strategy-card-top"><h3>${esc(row.label)}</h3><span class="soy-strategy-signal" data-signal="${esc(row.signal)}">${archive ? 'Archived · ' : ''}${name}</span></div>
   <p class="soy-strategy-formula">${esc(rules[row.id] || '')}</p>
   <span class="soy-strategy-metric-label">${archive ? 'Archived' : 'Historical'} hit estimate</span><strong class="soy-strategy-probability">${pct(p?.value)}</strong>
   <p class="soy-strategy-probability-note">${esc(estimateNote)}<br/>Not a calibrated forecast probability</p>
   <div class="soy-strategy-accuracy"><span class="soy-strategy-metric-label">Assertividade direcional</span><strong>${pct(accuracy.rate)}</strong></div>
   <p class="soy-strategy-sample">${accuracy.wins} hits / ${accuracy.n} scored sessions<br/>95% interval ${interval(accuracy.interval95)}</p>
   <p class="soy-strategy-period">${accuracy.firstOutcome ? esc(accuracy.firstOutcome + ' to ' + accuracy.lastOutcome) : 'No realized outcomes yet'}</p>
   ${row.reason ? `<p class="soy-strategy-reason">${esc(row.reason)}</p>` : ''}
  </article>`;
 }).join('');
}

function render(data) {
 const modes = { snapshot: 'Provider snapshots', partial: 'Partial history', stale: 'Stale daily history', archive: 'Archived benchmark' };
 el('soy-strategy-state').textContent = modes[data.mode] || 'Unavailable';
 el('soy-strategy-state').dataset.state = data.mode;
 el('soy-strategy-contract').textContent = data.contract;
 el('soy-strategy-curve').textContent = 'Curve reference: ' + data.comparisonContract;
 el('soy-strategy-price').textContent = Number.isFinite(data.quote?.price) ? data.quote.price.toLocaleString('en-US', { maximumFractionDigits: 2 }) : '—';
 el('soy-strategy-quote-time').textContent = stamp(data.quote?.time) + (data.quoteState === 'last-known' ? ' · last received' : data.quoteState === 'delayed' ? ' · delayed / inactive' : '');
 el('soy-strategy-cutoff').textContent = data.cutoff;
 const warning = data.warning || (data.mode === 'partial' ? `The current contract has ${data.observations ?? 0} completed daily observations. Some rules need more history; unavailable estimates are left blank.` : null);
 el('soy-strategy-notice').textContent = warning || 'Quotes update automatically. Signals use completed daily bars; hit estimates use only realized outcomes from this named contract.';
 el('soy-strategy-notice').dataset.caution = String(Boolean(warning));
 el('soy-strategy-cards').innerHTML = cards(data);
 el('soy-strategy-cards').setAttribute('aria-busy', 'false');
 el('soy-benchmark-period').textContent = data.benchmark.start + ' to ' + data.benchmark.end;
 el('soy-strategy-benchmark').innerHTML = data.benchmark.strategies.map(row => `<tr><td>${esc(row.label)}</td><td>${pct(row.accuracy.rate)}</td><td>${row.accuracy.wins} / ${row.accuracy.n}</td><td>${decimal(row.metrics.sharpe)}</td><td>${pct(row.metrics.annual_return)}</td><td>${pct(row.metrics.max_drawdown)}</td></tr>`).join('');
 el('soy-strategy-check').textContent = 'Checked ' + stamp(data.checkedAt) + ' · 15s checks · ' + data.source;
}

async function refresh() {
 if (!root || busy || document.hidden) return;
 busy = true; el('soy-strategy-refresh').disabled = true;
 try {
  const response = await fetch('/api/agro/strategies', { signal: AbortSignal.timeout(25000) });
  if (!(response.headers.get('content-type') || '').includes('application/json')) throw new Error('The strategy API is not available on this server.');
  const data = await response.json();
  if (!response.ok || data.version !== 1 || !Array.isArray(data.strategies)) throw new Error(data.error || 'Strategy evidence is unavailable.');
  render(data); last = data; el('soy-strategy-export').disabled = false;
 } catch (error) {
  el('soy-strategy-state').textContent = 'Connection unavailable';
  el('soy-strategy-state').dataset.state = 'error';
  el('soy-strategy-notice').textContent = error.message + (last ? ' Previously displayed signals are not refreshed; their cutoff dates remain unchanged.' : ' Retrying automatically.');
  el('soy-strategy-notice').dataset.caution = 'true';
  el('soy-strategy-export').disabled = true;
  if (last) for (const badge of root.querySelectorAll('.soy-strategy-signal')) badge.textContent = 'Last received · ' + (['archive', 'stale'].includes(last.mode) ? 'Archived · ' : '') + ({ long: 'Long', short: 'Short', flat: 'No position', unavailable: 'Unavailable' }[badge.dataset.signal] || 'Unavailable');
  else el('soy-strategy-cards').innerHTML = ["Seguimento de tendência", "Carry de futuros", "Tendência + carry"].map(label => `<article class="soy-strategy-card"><h3>${label}</h3><p class="soy-strategy-reason">Current signal unavailable.</p><p class="soy-strategy-muted">The dated benchmark and historical hit rates remain visible below.</p></article>`).join('');
  el('soy-strategy-cards').setAttribute('aria-busy', 'false');
 } finally { busy = false; el('soy-strategy-refresh').disabled = false; }
}

function schedule() {
 clearInterval(timer);
 if (document.hidden) return;
 void refresh(); timer = setInterval(() => void refresh(), 15000);
}
if (root) {
 el('soy-strategy-refresh').addEventListener('click', () => void refresh());
 el('soy-strategy-export').addEventListener('click', () => {
  if (!last || el('soy-strategy-export').disabled) return;
  downloadCsv('soybean-signals-' + last.cutoff, [
   ['contract','comparison_contract','data_mode','quote_state','checked_at','signal_cutoff','strategy','signal',
    'historical_hit_estimate','estimate_is_calibrated','same_side_sample','directional_hit_rate','correct_decisions',
    'scored_decisions','accuracy_start','accuracy_end','interval95_lower','interval95_upper'],
   ...last.strategies.map(row => [last.contract,last.comparisonContract,last.mode,last.quoteState || 'missing',
    last.checkedAt,row.cutoff,row.label,row.signal,row.probability?.value ?? null,false,row.probability?.n ?? 0,
    row.accuracy.rate,row.accuracy.wins,row.accuracy.n,row.accuracy.firstOutcome,row.accuracy.lastOutcome,
    row.accuracy.interval95?.[0] ?? null,row.accuracy.interval95?.[1] ?? null]),
  ]);
 });
 document.addEventListener('visibilitychange', schedule);
 window.addEventListener('pagehide', () => clearInterval(timer));
 window.addEventListener('pageshow', schedule);
 schedule();
}

