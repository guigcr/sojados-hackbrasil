import { synchronizeMarketRefresh } from './market-refresh.js';
import { enableTableDownloads, downloadCsv } from './market-csv.js';
const params = new URLSearchParams(location.search);
const view = ['recent', 'calendar', 'statistics', 'news'].includes(params.get('view')) ? params.get('view') : 'recent';
const currentMonth = new Intl.DateTimeFormat('sv-SE', {timeZone:'America/New_York',year:'numeric',month:'2-digit'}).format(new Date());
const month = /^(20\d{2})-(0[1-9]|1[0-2])$/.test(params.get('month')) ? params.get('month') : currentMonth;
const stages = { upcoming:'Expected', priced:'Priced', filed:'Filed', withdrawn:'Withdrawn' };
const stage = Object.hasOwn(stages, params.get('stage')) ? params.get('stage') : 'upcoming';
const results = document.querySelector('#ipo-results');
const statusMessage = document.querySelector('#ipo-status');
const controls = document.querySelector('#ipo-controls');
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
document.querySelector(`[data-ipo-tab="${view}"]`).setAttribute('aria-current','page');

function monthAt(offset) {
  const [year, monthNumber] = month.split('-').map(Number);
  return new Date(Date.UTC(year, monthNumber - 1 + offset, 1)).toISOString().slice(0,7);
}
async function request(path) {
  const response = await fetch('/api/ipos/' + path);
  if (response.status === 404) throw new Error('The local IPO API is missing. Restart the Eventline server.');
  if (!response.ok) throw new Error('Could not load Nasdaq data.');
  return response.json();
}
function updateParam(name, value) {
  params.set('view', view);
  params.set(name, value);
  location.search = params.toString();
}
function table(headers, rows) {
  return `<div class="panel"><div class="table-wrap"><table><thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div></div>`;
}
const empty = text => `<div class="panel empty">${text}</div>`;
const cell = value => `<td>${escapeHtml(value || '—')}</td>`;
const dollars = new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',notation:'compact',maximumFractionDigits:2});
function proceeds(rows) {
  const amounts = rows.map(row => String(row.proceeds || '').match(/^\$([\d,]+(?:\.\d+)?)$/)?.[1]).filter(Boolean);
  return amounts.length ? dollars.format(amounts.reduce((total, value) => total + Number(value.replaceAll(',','')),0)) : '—';
}

if (view === 'calendar' || view === 'statistics') {
  controls.innerHTML = `<label>${view === 'statistics' ? 'Period ending' : 'Month'}<input id="ipo-month" type="month" value="${month}" min="2000-01" max="2099-12"></label>`;
  controls.querySelector('input').onchange = event => {
    if (event.target.value && event.target.validity.valid) updateParam('month',event.target.value);
  };
}
if (view === 'calendar') {
  controls.insertAdjacentHTML('beforeend',`<label>Deal status<select id="ipo-stage">${Object.entries(stages).map(([key,label]) => `<option value="${key}" ${key===stage?'selected':''}>${label}</option>`).join('')}</select></label>`);
  controls.querySelector('select').onchange = event => updateParam('stage', event.target.value);
}
if (view !== 'statistics') controls.insertAdjacentHTML('beforeend','<label>Search<input id="ipo-search" type="search" placeholder="Filter results…"></label>');

const refreshButton = document.createElement('button');
refreshButton.textContent = 'Refresh data';
controls.append(refreshButton);

function freshness(entries) {
  const oldest = Math.min(...entries.map(entry => entry.time));
  const checked = new Date(oldest).toLocaleTimeString('en-US');
  const warning = entries.some(entry => entry.stale) ? ' · Cached data: Nasdaq did not respond.' : '';
  return ' · Oldest source check: ' + checked + warning;
}

const quotes = new Map();
let quoteQueue = Promise.resolve();

function renderQuotes(rows) {
  const visible = () => rows.filter(row => /^[A-Z][A-Z0-9.-]{0,14}$/.test(row.symbol));
  const paint = row => {
    const quote = quotes.get(row.symbol)?.quote;
    const offer = Number(String(row.price || '').replace(/[$,]/g,''));
    for (const el of results.querySelectorAll('[data-ipo-quote="' + row.symbol + '"]')) {
      if (!quote || !Number.isFinite(quote.price) || quote.currency !== 'USD') continue;
      el.textContent = el.dataset.metric === 'return'
        ? (offer > 0 ? ((quote.price / offer - 1) * 100).toFixed(2) + '%' : '—')
        : '$' + quote.price.toFixed(2);
      el.title = 'Yahoo Finance · ' + new Date(quote.time * 1000).toLocaleString() + ' · delays may apply';
    }
  };
  const selected = visible();
  selected.forEach(paint);
  quoteQueue = quoteQueue.then(async () => {
    const needed = [...new Map(selected.map(row => [row.symbol,row])).values()]
      .filter(row => Date.now() - (quotes.get(row.symbol)?.checked || 0) >= 60000);
    for (let index = 0; index < needed.length; index += 4) {
      await Promise.all(needed.slice(index,index+4).map(async row => {
        if (!results.querySelector('[data-ipo-quote="' + row.symbol + '"]')) return;
        try {
          const response = await fetch('/api/markets/chart?range=1mo&symbol=' + encodeURIComponent(row.symbol), {signal:AbortSignal.timeout(15000)});
          if (response.ok) quotes.set(row.symbol,{quote:await response.json(),checked:Date.now()});
        } catch {}
        if (!quotes.has(row.symbol)) quotes.set(row.symbol,{checked:Date.now()});
        paint(row);
      }));
    }
  });
}

async function load() {
  if (refreshButton.disabled) return;
  refreshButton.disabled = true;
  if (!results.innerHTML) statusMessage.textContent = 'Loading Nasdaq data…';
  try {
    if (view === 'news') {
      const entry = await request('news');
      const items = entry.data;
      const draw = () => {
        const query = document.querySelector('#ipo-search').value.trim().toLowerCase();
        const matches = items.filter(item => (item.title+' '+item.publisher).toLowerCase().includes(query));
        results.innerHTML = matches.length ? `<div class="panel">${matches.map(item => `<article class="ipo-news"><h2><a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)} ↗</a></h2><p class="muted">${escapeHtml(item.publisher)} · ${escapeHtml(new Date(item.date).toLocaleDateString('en-US'))}</p></article>`).join('')}</div>` : empty('No matching headlines.');
        if (matches.length) {
          const exportButton=document.createElement('button');
          exportButton.className='table-csv';
          exportButton.textContent='Download news CSV';
          exportButton.onclick=()=>downloadCsv('eventline-ipo-news',[
            ['Title','Publisher','Published','URL'],...matches.map(item=>[item.title,item.publisher,item.date,item.url]),
          ]);
          results.prepend(exportButton);
        }
      };
      document.querySelector('#ipo-search').oninput = draw;
      draw();
      statusMessage.textContent = 'Headlines from the Nasdaq IPO feed.' + freshness([entry]);
      return;
    }
    const offsets = view === 'statistics' ? [-5,-4,-3,-2,-1,0] : view === 'recent' ? [-2,-1,0] : [0];
    const months = offsets.map(monthAt);
    const records = await Promise.allSettled(months.map(async key => ({key, ...await request('calendar?month='+key)})));
    const data = records.flatMap(record => record.status === 'fulfilled' ? [record.value] : []);
    if (!data.length) throw records[0].reason;
    const checked = freshness(data);
    for (const entry of data) Object.assign(entry, entry.data);
    const incomplete = data.length < months.length ? ' Some months are unavailable.' : '';
    if (view === 'statistics') {
      const priced = data.flatMap(item => item.priced);
      const max = Math.max(1,...data.map(item=>item.priced.length));
      results.innerHTML = `<div class="ipo-stats"><div class="panel ipo-stat">Priced deals<strong>${priced.length}</strong></div><div class="panel ipo-stat">Reported offer amount<strong>${proceeds(priced)}</strong></div><div class="panel ipo-stat">Months covered<strong>${data.length} / 6</strong></div></div>` +
        table(['Month','Priced','Activity','Reported offer amount'],months.map(key=>{
          const item = data.find(record=>record.key===key);
          if (!item) return '<tr>'+cell(key)+cell('Unavailable')+cell('—')+cell('—')+'</tr>';
          return '<tr>'+cell(key)+cell(String(item.priced.length))+`<td><progress class="ipo-chart" aria-label="Priced deals in ${key}" value="${item.priced.length}" max="${max}"></progress></td>`+cell(proceeds(item.priced))+'</tr>';
        }));
      statusMessage.textContent = 'Six-month view of Nasdaq calendar records. Totals use available months and reported USD offer amounts.'+incomplete+checked;
      return;
    }
    const rows = data.flatMap(item => item[view==='recent'?'priced':stage]);
    const expected = view==='calendar' && stage==='upcoming';
    rows.sort((a,b) => expected ? (a.date || '9999').localeCompare(b.date || '9999') : b.date.localeCompare(a.date));
    const draw = () => {
      const query = document.querySelector('#ipo-search').value.trim().toLowerCase();
      const matches = rows.filter(row => [row.company,row.symbol,row.exchange].some(value => String(value || '').toLowerCase().includes(query)));
      const dateLabel = view === 'recent' || stage === 'priced' ? 'Pricing date' : expected ? 'Expected pricing' : 'Date';
      const recent = view === 'recent';
      const shown = recent ? matches.slice(0,20) : matches;
      const headers = ['Company','Symbol','Exchange',dateLabel,'Offer price','Shares','Offer amount'];
      if (recent) headers.push('Last price','Return vs. offer');
      results.innerHTML = shown.length ? table(headers, shown.map(row => {
        const cells = [row.company,row.symbol,row.exchange,row.date,row.price,row.shares,row.proceeds].map(cell).join('');
        const quoteCells = recent ? ['price','return'].map(metric => '<td data-ipo-quote="' + escapeHtml(row.symbol) + '" data-metric="' + metric + '">—</td>').join('') : '';
        return '<tr>' + cells + quoteCells + '</tr>';
      })) : empty('No matching IPOs for this selection.');
      if (recent) {
        if (matches.length > shown.length) results.insertAdjacentHTML('beforeend','<p class="muted">Showing the latest 20 matches. Search to find other offerings.</p>');
        if (matches.length) {
          const exportButton = document.createElement('button');
          exportButton.className='table-csv';
          exportButton.textContent='Download all filtered IPOs CSV';
          exportButton.onclick=()=>downloadCsv('eventline-recent-ipos',[
            [...headers,'Quote timestamp'],
            ...matches.map(row=>{
              const q=quotes.get(row.symbol)?.quote;
              const offer=Number(String(row.price || '').replace(/[$,]/g,''));
              return [row.company,row.symbol,row.exchange,row.date,row.price,row.shares,row.proceeds,q?.price,
                q?.price && offer>0 ? (q.price/offer-1)*100 : null,
                Number.isFinite(q?.time)?new Date(q.time*1000).toISOString():null];
            }),
          ]);
          results.prepend(exportButton);
        }
        renderQuotes(shown);
      }
    };
    document.querySelector('#ipo-search').oninput = draw;
    draw();
    statusMessage.textContent = (view==='recent' ? 'Priced deals from the current and previous two calendar months. Quotes from Yahoo Finance may be delayed.' : expected ? 'Expected pricing dates are estimates and may change.' : 'Deals reported by the Nasdaq IPO calendar.') + incomplete + checked;
  } catch (error) {
    statusMessage.textContent = error.message + (results.innerHTML ? ' Previously loaded results are still shown.' : '');
  } finally {
    refreshButton.disabled = false;
  }
}
refreshButton.onclick = load;
synchronizeMarketRefresh(load);
load();

enableTableDownloads(document.querySelector('#ipo-results'));
