import { synchronizeMarketRefresh } from './market-refresh.js';
import { enableTableDownloads, downloadCsv } from './market-csv.js';
import brazilLogos from '../data/b3-logos.json';
const brazilLogoSet = new Set(brazilLogos);
import { HISTORY_KEY, cleanHistory, recordVisit, rankVisits } from '../lib/research-history.js';
import stocks from '../data/stocks.json';
import brazil from '../data/brazil-stocks.json';
const brazilPage = /^\/brazil\/?$/.test(location.pathname);
const brazilGroups = {
 etf: { title: 'ETFs', label: 'exchange-traded funds', rows: brazil.etfs },
 stocks: { title: "Ações brasileiras", label: 'stocks and units', rows: brazil.stocks },
 fii: { title: "Fundos imobiliários (FIIs)", label: 'real estate funds', rows: brazil.funds },
 infra: { title: "Fundos de infraestrutura (FI-Infra)", label: 'infrastructure funds', rows: brazil.infrastructure },
 fiagro: { title: "Fundos do agronegócio (Fiagros)", label: 'agribusiness funds', rows: brazil.agribusiness },
};
const brazilListings = Object.values(brazilGroups).flatMap(group => group.rows);
const assetOf = listing => ({ETF:'etf', FII:'fii', 'FI-Infra':'infra', Fiagro:'fiagro'})[listing?.sector] || 'stocks';
const directory = [...stocks, ...brazilListings];
const brazilAsset = () => Object.hasOwn(brazilGroups,state().get("asset")) ? state().get("asset") : "stocks";
const isBrazil = () => brazilPage || state().get('market') === 'br';
const marketDate = date => date.replace(/^(....)(..)(..)$/, '$1-$2-$3');
const $ = s => document.querySelector(s);
const page = $('#page');
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = (v, digits = 2) => Number.isFinite(v) ? v.toLocaleString('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits}) : '—';
const compact = v => Number.isFinite(v) ? Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2}).format(v) : '—';
const pct = v => Number.isFinite(v) ? `${v >= 0 ? '+' : ''}${num(v)}%` : '—';
const cls = v => v == null ? '' : v >= 0 ? 'up' : 'down';
const href = s => `${s.endsWith(".SA")?"/brazil":"/markets"}?view=company&symbol=${encodeURIComponent(s)}`;
const company = s => directory.find(x=>x.symbol===s || x.ticker===s);
let historyAvailable = true;
function readHistory(){try{return cleanHistory(JSON.parse(localStorage.getItem(HISTORY_KEY)||'[]'));}catch{historyAvailable=false;return [];}}
let researchHistory = readHistory();
function rememberCompany(symbol){researchHistory=recordVisit(readHistory(),symbol);try{localStorage.setItem(HISTORY_KEY,JSON.stringify(researchHistory));}catch{historyAvailable=false;}}
let saved;
try { const value=JSON.parse(localStorage.getItem('eventline-research-watchlist-v2') || '["AAPL","MSFT","NVDA","AMZN"]'); saved = new Set(Array.isArray(value) ? value.filter(s=>company(s)) : []); } catch { saved = new Set(); }
let version = 0, query = '', sector = '', sort = 'symbol', descending = false, offset = 0, tab = 'overview', range = '1y';
const quotes = new Map(brazilListings.map(stock => [stock.symbol, {
 price: stock.price, change: stock.change, volume: stock.volume, currency: 'BRL',
 time: Date.parse(marketDate(stock.date))/1000, source: 'B3 historical close',
}])), responses = new Map(), tasks = [];
let active = 0;
const sectors = [...new Set(stocks.map(s=>s.sector))].sort();
const state = () => new URLSearchParams(location.search);
function queue(work) { return new Promise((resolve,reject)=>{tasks.push({work,resolve,reject}); pump();}); }
function pump(){while(active<4 && tasks.length){const job=tasks.shift();active++;job.work().then(job.resolve,job.reject).finally(()=>{active--;pump();});}}
async function api(kind,symbol,r='1y') {
 const key=`${kind}:${symbol}:${r}`; const hit=responses.get(key); if(hit && Date.now()-hit.time<60000)return hit.promise;
 const promise=queue(async()=>{const response=await fetch(`/api/markets/${kind}?symbol=${encodeURIComponent(symbol)}&range=${r}`);const data=await response.json();if(!response.ok)throw new Error(data.error || 'Data unavailable');if(kind==='chart')quotes.set(symbol,data);return data;});
 responses.set(key,{time:Date.now(),promise});try{return await promise;}catch(e){responses.delete(key);throw e;}
}
function go(params) {
 const targetBrazil = params.symbol ? params.symbol.endsWith('.SA') : params.market ? params.market === 'br' : brazilPage;
 const destination = targetBrazil ? '/brazil' : '/markets';
 const url = destination + '?' + new URLSearchParams(params);
 if (targetBrazil !== brazilPage) {
  location.assign(url);
  return;
 }
 history.pushState({}, '', url);
 offset=0;
 render();
 window.scrollTo({top:0});
}
function star(s){return `<button class="star ${saved.has(s)?'saved':''}" data-save="${esc(s)}" aria-label="${saved.has(s)?'Remove':'Add'} ${esc(s)} ${saved.has(s)?'from':'to'} watchlist" aria-pressed="${saved.has(s)}">${saved.has(s)?'★':'☆'}</button>`;}
function stockLogo(s, large = false) { return `<span class="company-icon stock-logo ${large?'large':''}" title="${esc(s.name)}"><span aria-hidden="true">${esc(s.symbol.slice(0,2))}</span>${s.ticker&&!brazilLogoSet.has(s.ticker)?'':`<img src="${s.ticker?'/b3-logos/'+encodeURIComponent(s.ticker)+'.svg':'/stock-logos/'+encodeURIComponent(s.symbol)+'.png'}" alt="${esc(s.name)} logo" width="${large?52:32}" height="${large?52:32}" loading="lazy" decoding="async" referrerpolicy="no-referrer" />`}</span>`; }
document.addEventListener('error',event=>{const img=event.target;if(img instanceof HTMLImageElement && img.closest('.stock-logo')){img.hidden=true;img.parentElement.title+=' · logo unavailable';}},true);
function nameCell(s){return `<a class="company-link" href="${href(s.symbol)}">${stockLogo(s)}<span class="company-name"><b>${esc(s.ticker || s.symbol)}</b><small>${esc(s.name)}</small></span></a>`;}
function row(s){const q=quotes.get(s.symbol);const label=q?.source==='B3 historical close'?'B3 close · '+marketDate(s.date):'';return `<tr><td>${nameCell(s)}</td><td>${esc(s.sector)}</td><td data-price="${esc(s.symbol)}" title="${esc(label)}">${q?num(q.price):'—'}</td><td data-change="${esc(s.symbol)}" class="${cls(q?.change)}">${pct(q?.change)}</td><td data-volume="${esc(s.symbol)}">${compact(q?.volume)}</td><td>${star(s.symbol)}</td></tr>`;}
function table(items){return `<div class="table-wrap"><table><thead><tr><th><button data-sort="symbol">Company ↕</button></th><th><button data-sort="sector">Sector ↕</button></th><th>Price · ${isBrazil()?'BRL':state().get('view')==='watchlist'?'local currency':'USD'}</th><th>Day change</th><th>Volume</th><th><span class="sr-only">Watchlist</span>☆</th></tr></thead><tbody>${items.map(row).join('') || '<tr><td colspan="6" class="empty">No companies found. Try another search or sector.</td></tr>'}</tbody></table></div>`;}
async function hydrate(items, token){await Promise.all(items.map(async s=>{try{const q=await api('chart',s.symbol);if(token!==version)return;for(const [field,value] of [['price',num(q.price)],['change',pct(q.change)],['volume',compact(q.volume)]]){document.querySelectorAll(`[data-${field}="${s.symbol}"]`).forEach(el=>{el.textContent=value;el.title=`${q.source} · ${new Date(q.time*1000).toLocaleString()} · ${q.currency}`;if(field==='change'){el.classList.remove('up','down');if(cls(q.change))el.classList.add(cls(q.change));}});}}catch{if(token===version)document.querySelectorAll(`[data-price="${s.symbol}"]`).forEach(el=>{const last=quotes.get(s.symbol);
 if(last){el.textContent=num(last.price);el.title=last.source+' · '+(last.source==='B3 historical close'?marketDate(s.date):new Date(last.time*1000).toLocaleString());}
 else{el.textContent='Unavailable';el.title="Provider request failed. Atualizar to retry.";}});}}));}
function heading(title,sub,extra=''){return `<div class="heading"><div><p class="eyebrow">SOJADOS PESQUISA</p><h1>${title}</h1><p class="subtitle">${sub}</p></div>${extra}</div>`;}
function overview(token){const featured=['AAPL','MSFT','NVDA','AMZN'].map(company);const popular=['AAPL','NVDA','MSFT','AMZN','GOOGL','META','TSLA','JPM'].map(company).filter(Boolean);
 page.innerHTML=heading('A clearer view of the market.','Explore companies. Understand the numbers. Build your own perspective.','<span class="badge">US equities · S&P 500 universe</span>')+`<div class="cards">${featured.map(s=>`<a class="quote-card" href="${href(s.symbol)}">${stockLogo(s)}<span class="ticker">${s.symbol}</span><small> / ${esc(s.name)}</small><div class="quote"><span data-price="${s.symbol}">${num(quotes.get(s.symbol)?.price)}</span><span class="change" data-change="${s.symbol}">${pct(quotes.get(s.symbol)?.change)}</span></div><small>USD · latest available quote</small></a>`).join('')}</div><div class="two-col"><section class="panel"><div class="panel-top"><div><h2>Companies to explore</h2><p>A curated starting point for your research</p></div><a href="?view=screener">All ${stocks.length} stocks →</a></div>${table(popular)}</section><section class="panel"><div class="panel-top"><div><h2>The stock universe</h2><p>Constituent count by sector · not performance</p></div></div><div class="bar-list">${sectors.map(s=>{const n=stocks.filter(x=>x.sector===s).length;return `<a class="sector-row" href="?view=screener&sector=${encodeURIComponent(s)}"><div><span>${esc(s)}</span><b>${n}</b></div><div class="bar"><i style="width:${n/Math.max(...sectors.map(sector=>stocks.filter(x=>x.sector===sector).length))*100}%"></i></div></a>`;}).join('')}</div></section></div>`;hydrate(popular,token);
}
function screener(token,isWatch=false){
 const brazilView = !isWatch && isBrazil();
 const universe = isWatch ? directory : brazilView ? brazilGroups[brazilAsset()].rows : stocks;
 const filters = brazilView ? [...new Set(universe.map(stock => stock.sector))].sort() : isWatch ? [...new Set(directory.map(stock => stock.sector))].sort() : sectors;
 sector=state().get('sector')||'';
 let items=universe.filter(s=>(!isWatch||saved.has(s.symbol))&&(!sector||s.sector===sector)&&`${s.symbol} ${s.name} ${s.industry}`.toLowerCase().includes(query.toLowerCase()));items.sort((a,b)=>a[sort].localeCompare(b[sort])*(descending?-1:1));if(offset>=items.length)offset=0;const visible=items.slice(offset,offset+20);
 page.innerHTML=heading(isWatch?'Your watchlist.':brazilView?brazilGroups[brazilAsset()].title:'Find your next research idea.',isWatch?'Your saved companies, kept in this browser.':brazilView?`${universe.length} ${brazilGroups[brazilAsset()].label} · traded within 90 days of ${marketDate(brazil.asOf)}.`:'Search S&P 500 listings by company, ticker or sector.',`<button id="export">Export ${isWatch?'watchlist':'results'} ↓</button>`)+`<section class="panel"><div class="filters">${isWatch||brazilPage?'':'<label>MARKET<select id="stock-market"><option value="us">United States · S&P 500</option><option value="br" '+(brazilView?'selected':'')+">Brasil · B3</option></select></label>"}<label>COMPANY OR SYMBOL<input id="filter-search" placeholder="e.g. Apple, NVDA, semiconductor" value="${esc(query)}" /></label><label>${brazilView?'SHARE CLASS':'SECTOR / SHARE CLASS'}<select id="sector-filter"><option value="">All</option>${filters.map(s=>`<option ${sector===s?'selected':''}>${esc(s)}</option>`).join('')}</select></label><label>ORDER<select id="order"><option value="asc" ${!descending?'selected':''}>A → Z</option><option value="desc" ${descending?'selected':''}>Z → A</option></select></label><button id="clear-filters">Reset filters</button></div>${table(visible)}<div class="table-foot"><span>${items.length?offset+1:0}–${Math.min(offset+20,items.length)} of ${items.length} companies</span><div><button id="prev" ${offset===0?'disabled':''}>← Previous</button> <button id="next" ${offset+20>=items.length?'disabled':''}>Next →</button></div></div><p class="note">Prices load for the current page. Hover a price to see its timestamp. Missing data is shown as —. Prices are not used as a complete-universe screening filter.</p></section>`;
 const marketSelect = $('#stock-market');
 if(marketSelect) marketSelect.onchange = () => { query=''; go({view:'screener',market:marketSelect.value}); };
 $('#filter-search').oninput=e=>{query=e.target.value;offset=0;const pos=e.target.selectionStart;screener(++version,isWatch);$('#filter-search').focus();$('#filter-search').setSelectionRange(pos,pos);};$('#sector-filter').onchange=e=>{sector=e.target.value;history.replaceState({},'',`?view=${isWatch?'watchlist':'screener'}&market=${brazilView?'br':'us'}&asset=${brazilAsset()}&sector=${encodeURIComponent(sector)}`);offset=0;screener(++version,isWatch);};$('#order').onchange=e=>{descending=e.target.value==='desc';screener(++version,isWatch);};$('#clear-filters').onclick=()=>{query='';sector='';sort='symbol';descending=false;go({view:isWatch?'watchlist':'screener',market:brazilView?'br':'us',asset:brazilAsset()});};$('#prev').onclick=()=>{offset=Math.max(0,offset-20);screener(++version,isWatch);};$('#next').onclick=()=>{offset+=20;screener(++version,isWatch);};$('#export').onclick=()=>exportCsv(items);hydrate(visible,token);
}
function exportCsv(items) {
 downloadCsv('eventline-market-results', [
  ['Symbol','Company','Sector','Price','Currency','Change (%)','Volume','Quote timestamp',"Fonte"],
  ...items.map(stock=>{
   const quote=quotes.get(stock.symbol);
   return [stock.symbol,stock.name,stock.sector,quote?.price,quote?.currency,
    quote?.change,quote?.volume,Number.isFinite(quote?.time)?new Date(quote.time*1000).toISOString():'',quote?.source];
  }),
 ]);
}

function sectorsView(){page.innerHTML=heading('Explore the economy.','Browse the industries behind the companies in your research universe.')+`<div class="sector-grid">${sectors.map(s=>{const list=stocks.filter(x=>x.sector===s);return `<a class="sector-card" href="?view=screener&sector=${encodeURIComponent(s)}"><p class="eyebrow">SECTOR</p><h2>${esc(s)}</h2><strong>${list.length}</strong><p>listings · ${new Set(list.map(x=>x.industry)).size} industries</p><span class="up">Explore companies →</span></a>`;}).join('')}</div>`;}
function chartMarkup(data){const pts=data.points;if(pts.length<2)return '<div class="empty">Not enough observations to draw this chart.</div>';const values=pts.map(p=>p.close);let min=Math.min(...values),max=Math.max(...values);const pad=(max-min)*.12||1;min-=pad;max+=pad;const x=i=>i/(pts.length-1)*900;const y=v=>210-(v-min)/(max-min)*190;const path=pts.map((p,i)=>`${i?'L':'M'}${x(i).toFixed(2)},${y(p.close).toFixed(2)}`).join(' ');return `<div class="chart-container"><svg id="price-chart" viewBox="0 0 970 230" role="img" aria-label="${esc(data.symbol)} daily closing price chart in ${esc(data.currency)}">${[0,1,2,3].map(i=>{const value=min+(max-min)*i/3;return `<line x1="0" x2="900" y1="${y(value)}" y2="${y(value)}" stroke="#edf0f4"/><text x="913" y="${y(value)+4}" fill="#8b97a5" font-size="10">${num(value)}</text>`;}).join('')}<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#309675" stop-opacity=".16"/><stop offset="1" stop-color="#309675" stop-opacity="0"/></linearGradient></defs><path d="${path} L900,220 L0,220 Z" fill="url(#fill)"/><path d="${path}" fill="none" stroke="#22866b" stroke-width="2"/><line id="crosshair" x1="0" x2="0" y1="15" y2="220" stroke="#8eb7a9" stroke-dasharray="4" visibility="hidden"/></svg><div class="chart-dates"><span>${new Date(pts[0].time*1000).toLocaleDateString()}</span><span>${new Date(pts.at(-1).time*1000).toLocaleDateString()}</span></div></div><button class="table-csv" id="download-ohlc">Download OHLC CSV</button><div class="chart-caption" id="chart-caption">Daily close · ${pts.length} observations · ${esc(data.currency)} · not adjusted total return</div>`;}
async function companyChart(stock) {
 try {
  const quote = await api('chart',stock.symbol,range);
  if (!stock.ticker || quote.currency==='BRL' && Number.isFinite(quote.price) && quote.points.length) return quote;
  throw new Error('Incomplete quote');
 } catch (error) {
  if (!stock.ticker) throw error;
  const response = await fetch('/b3-history/'+encodeURIComponent(stock.ticker)+'.json');
  if (!response.ok) throw error;
  const archive = (await response.json()).map(([date,open,high,low,close,volume]) => ({
   time: Date.parse(marketDate(date))/1000, open, high, low, close, volume,
  }));
  const last = archive.at(-1);
  if (!last) throw error;
  const months = Number(range.replace(/[^0-9]/g,'')) * (range.endsWith('y') ? 12 : 1);
  const cutoff = new Date(last.time*1000);
  cutoff.setUTCMonth(cutoff.getUTCMonth()-months);
  return {
   ...last, symbol:stock.symbol, currency:'BRL', exchange:'B3', price:last.close,
   previous:archive.at(-2)?.close, change:stock.change, archive:true,
   points:archive.filter(point=>point.time>=cutoff.getTime()/1000),
  };
 }
}
async function companyView(token){const requested=(state().get('symbol')||'AAPL').toUpperCase();const s=company(requested);const symbol=s?.symbol || requested;if(!s){page.innerHTML=heading('Company not in this directory.','Search for a company in the US or Brazil directory.')+'<a href="?view=screener">Browse stocks →</a>';return;}
 tab=state().get('tab')||'overview';page.innerHTML=`<div class="heading research-heading"><div><p class="eyebrow"><a href="?view=screener${s.ticker?'&asset='+assetOf(s):''}">${s.ticker?esc(brazilGroups[assetOf(s)].title):'STOCKS'}</a> / ${esc(symbol)}</p><h1 class="company-title">${stockLogo(s,true)}${esc(s.name)} <span class="muted">(${esc(s.ticker || symbol)})</span></h1><p class="subtitle">${esc(s.sector)} · ${esc(s.industry)}</p></div><div>${star(symbol)}${s.ticker?'':`<a class="badge" href="?view=compare&a=${symbol}">Compare ⇄</a>`}</div></div><div id="company-quote"><div class="stock-price">—</div><p class="timestamp">Loading latest available quote…</p></div><div class="tabs">${['overview','financials','statistics','history','profile'].map(t=>`<button data-tab="${t}" class="${tab===t?'active':''}">${t[0].toUpperCase()+t.slice(1)}</button>`).join('')}</div><div id="company-body"><div class="panel empty">Loading company data…</div></div>`;
 if(tab==='profile')profile(s);
 if(tab==='financials')financials(symbol,token);
 try{const q=await companyChart(s);if(token!==version)return;$('#company-quote').innerHTML=`<div class="stock-price"><span data-price="${esc(q.symbol)}">${num(q.price)}</span> <span class="${cls(q.change)}">${pct(q.change)}</span></div><p class="timestamp">${esc(q.exchange)} · ${esc(q.currency)} · ${q.archive?`Historical close · ${new Date(q.time*1000).toISOString().slice(0,10)} · B3 COTAHIST · 2026 archive`:`Quote: ${new Date(q.time*1000).toLocaleString()} · Yahoo Finance · delay may apply`}</p>`;
 if(tab==='overview'){ $('#company-body').innerHTML=`<div class="two-col"><section class="panel"><div class="panel-top"><h2>Price history</h2><div class="ranges">${['1mo','3mo','6mo','1y','5y'].map(r=>`<button data-range="${r}" class="${range===r?'active':''}">${r.toUpperCase().replace('MO','M')}</button>`).join('')}</div></div>${chartMarkup(q)}</section><section class="panel"><div class="panel-top"><h2>Trading snapshot</h2></div>${stats(q)}</section></div><section class="panel"><div class="panel-top"><h2>Company at a glance</h2><button data-tab="financials">View financials →</button></div><div class="profile">${esc(s.name)} is listed in the <strong>${esc(s.industry)}</strong> industry. Headquarters: ${esc(s.headquarters)}. Founded: ${esc(s.founded)}. <a class="up" href="?view=company&symbol=${symbol}&tab=profile">Company profile →</a></div></section>`;wireChart(q);}
 if(tab==='statistics')$('#company-body').innerHTML=`<section class="panel"><div class="panel-top"><h2>Price & trading statistics</h2><span class="badge">${esc(q.currency)}</span></div>${stats(q)}<p class="note">Market capitalization, valuation ratios and analyst targets are not supplied by this endpoint. They are intentionally omitted.</p></section>`;
 if(tab==='history')$('#company-body').innerHTML=`<section class="panel"><div class="panel-top"><div><h2>Historical prices</h2><p>Daily OHLC · ${q.archive?'B3 archive · available dates':range.toUpperCase()} · ${esc(q.currency)} · provider series, not total return</p></div></div><div class="table-wrap"><table><thead><tr>${['Date','Open','High','Low','Close','Volume'].map(t=>`<th>${t}</th>`).join('')}</tr></thead><tbody>${[...q.points].reverse().map(p=>`<tr><td>${new Date(p.time*1000).toISOString().slice(0,10)}</td><td>${num(p.open)}</td><td>${num(p.high)}</td><td>${num(p.low)}</td><td>${num(p.close)}</td><td>${compact(p.volume)}</td></tr>`).join('')}</tbody></table></div></section>`;
 }catch(e){if(token!==version)return;$('#company-quote').innerHTML=`<p class="timestamp">${s.ticker?`B3 close: R$ ${num(s.price)} · ${marketDate(s.date)}. `:''}Quote unavailable: ${esc(e.message)} <button id="retry">Retry</button></p>`;$('#retry').onclick=render;if(!['financials','profile'].includes(tab))$('#company-body').innerHTML='<div class="panel empty">No price data available. Try again shortly. Company profile remains available.</div>';}}
function stats(q){return `<dl class="stats">${[['Previous close',num(q.previous)],['Day range',`${num(q.low)} – ${num(q.high)}`],['52-week range',`${num(q.low52)} – ${num(q.high52)}`],['Volume',compact(q.volume)],['Exchange',esc(q.exchange)],['Currency',esc(q.currency)]].map(([a,b])=>`<div><dt>${a}</dt><dd>${b}</dd></div>`).join('')}</dl>`;}
function wireChart(q){const download=$('#download-ohlc');if(download)download.onclick=()=>downloadCsv(q.symbol+'-ohlc',[['Date','Open','High','Low','Close','Volume','Currency',"Fonte"],...q.points.map(p=>[new Date(p.time*1000).toISOString().slice(0,10),p.open,p.high,p.low,p.close,p.volume,q.currency,q.archive?'B3 COTAHIST':q.source])]);const svg=$('#price-chart');if(!svg)return;svg.onpointermove=e=>{const box=svg.getBoundingClientRect();const x=(e.clientX-box.left)/box.width*970;const i=Math.max(0,Math.min(q.points.length-1,Math.round(x/900*(q.points.length-1))));const p=q.points[i];const line=$('#crosshair');line.setAttribute('x1',String(i/(q.points.length-1)*900));line.setAttribute('x2',String(i/(q.points.length-1)*900));line.setAttribute('visibility','visible');$('#chart-caption').textContent=`${new Date(p.time*1000).toLocaleDateString()} · Close ${num(p.close)} ${q.currency} · Volume ${compact(p.volume)}`;};}
function profile(s){
 if(s.ticker){
  $('#company-body').innerHTML = `<section class="panel"><div class="panel-top"><h2>B3 listing</h2></div><dl class="stats"><div><dt>Symbol</dt><dd>${esc(s.ticker)}</dd></div><div><dt>Class</dt><dd>${esc(s.sector)}</dd></div><div><dt>ISIN</dt><dd>${esc(s.isin)}</dd></div><div><dt>Last trade in B3 archive</dt><dd>${marketDate(s.date)}</dd></div></dl></section>`;
  return;
 }$('#company-body').innerHTML=`<section class="panel"><div class="panel-top"><h2>Company profile</h2></div><div class="profile"><h3 class="company-title">${stockLogo(s,true)}${esc(s.name)}</h3><p>${esc(s.industry)} · ${esc(s.sector)}</p><dl class="stats">${[['Symbol',s.symbol],['Headquarters',s.headquarters],['Founded',s.founded],['SEC CIK',s.cik],['Universe','S&P 500 constituent directory']].map(([a,b])=>`<div><dt>${a}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl><a class="up" href="https://www.sec.gov/edgar/browse/?CIK=${encodeURIComponent(s.cik)}" target="_blank" rel="noopener noreferrer">Read official SEC filings ↗</a></div></section>`;}
async function financials(symbol,token){try{const d=await api('financials',symbol);if(token!==version)return;const dates=[...new Set(Object.values(d.records).flat().map(r=>r.date))].sort().reverse();const groups=[['Income statement',['TotalRevenue','GrossProfit','OperatingIncome','NetIncome','DilutedEPS']],['Balance sheet',['TotalAssets','TotalLiabilitiesNetMinorityInterest','StockholdersEquity','TotalDebt']],['Cash flow',['OperatingCashFlow','CapitalExpenditure','FreeCashFlow']]];$('#company-body').innerHTML=groups.map(([title,keys])=>`<section class="panel financials"><div class="panel-top"><div><h2>${title}</h2><p>Annual reported figures · abbreviated amounts · per-share EPS unscaled · currency shown per value</p></div></div><div class="table-wrap"><table><thead><tr><th>Fiscal period end</th>${dates.map(date=>`<th>${date}</th>`).join('')}</tr></thead><tbody>${keys.map(key=>`<tr><td>${key.replace(/([a-z])([A-Z])/g,'$1 $2')}</td>${dates.map(date=>{const r=d.records[key]?.find(x=>x.date===date);return `<td title="${r?esc(num(r.value)):''}">${r?`${key==='DilutedEPS'?num(r.value):compact(r.value)} <small class="muted">${esc(r.currency)}</small>`:'—'}</td>`;}).join('')}</tr>`).join('')}</tbody></table></div></section>`).join('')+`<p class="note">${esc(d.source)} · Retrieved ${new Date(d.fetchedAt).toLocaleString()}. Missing metrics are not zero. Fiscal years may differ from calendar years. Verify material figures against company filings.</p>`;}catch(e){if(token===version)$('#company-body').innerHTML=`<section class="panel empty">${esc(e.message)}<br/><button id="retry-financials">Retry financials</button></section>`;if(token===version)$('#retry-financials').onclick=()=>financials(symbol,token);}}
async function compare(token){const picks=[state().get('a')||'AAPL',state().get('b')||'MSFT',state().get('c')||'NVDA'].map(s=>(stocks.find(stock=>stock.symbol===s)?.symbol || 'AAPL'));page.innerHTML=heading('Put companies side by side.','Compare price performance over one year, normalized to the first common daily observation.')+`<section class="panel"><div class="compare-controls">${picks.map((s,i)=>`<label>COMPANY ${i+1}<select data-compare="${i}">${stocks.map(x=>`<option value="${x.symbol}" ${x.symbol===s?'selected':''}>${esc(x.symbol)} · ${esc(x.name)}</option>`).join('')}</select></label>`).join('')}</div></section><div id="comparison" class="panel empty">Loading comparison…</div>`;try{const results=await Promise.all(picks.map(s=>api('chart',s,'1y')));if(token!==version)return;const maps=results.map(q=>new Map(q.points.map(p=>[new Date(p.time*1000).toISOString().slice(0,10),p.close])));const dates=[...maps[0].keys()].filter(d=>maps.every(m=>m.has(d))).sort();if(dates.length<2)throw new Error('Not enough common trading dates.');const series=maps.map(m=>dates.map(d=>(m.get(d)/m.get(dates[0])-1)*100));const all=series.flat();const low=Math.min(...all,0)-2,high=Math.max(...all,0)+2;const colors=['#168162','#4779ba','#b07a36'];$('#comparison').className='panel';$('#comparison').innerHTML=`<div class="panel-top"><h2>Relative price performance</h2><span class="badge">1 year · common dates · price return</span></div><div class="chart-container"><svg viewBox="0 0 970 230" role="img" aria-label="Comparison of percentage price returns">${[0,1,2,3].map(i=>{const v=low+(high-low)*i/3;const y=210-(v-low)/(high-low)*195;return `<line x1="0" x2="900" y1="${y}" y2="${y}" stroke="#e9eef2"/><text x="913" y="${y+4}" font-size="10" fill="#788596">${num(v,0)}%</text>`;}).join('')}${series.map((values,j)=>`<path d="${values.map((v,i)=>`${i?'L':'M'}${i/(values.length-1)*900},${210-(v-low)/(high-low)*195}`).join(' ')}" fill="none" stroke="${colors[j]}" stroke-width="2"/>`).join('')}</svg><div class="chart-dates"><span>${dates[0]}</span><span>${dates.at(-1)}</span></div></div><div class="table-wrap"><table><thead><tr><th>Metric</th>${picks.map((s,i)=>`<th style="color:${colors[i]}"><a class="compare-logo" href="${href(s)}">${stockLogo(company(s))}${s}</a></th>`).join('')}</tr></thead><tbody><tr><td>Price return · shared dates</td>${series.map(s=>`<td class="${cls(s.at(-1))}">${pct(s.at(-1))}</td>`).join('')}</tr><tr><td>Latest price</td>${results.map(q=>`<td><span data-price="${esc(q.symbol)}">${num(q.price)}</span> ${esc(q.currency)}</td>`).join('')}</tr><tr><td>Quote time</td>${results.map(q=>`<td>${new Date(q.time*1000).toLocaleString()}</td>`).join('')}</tr><tr><td>Sector</td>${picks.map(s=>`<td>${esc(company(s).sector)}</td>`).join('')}</tr></tbody></table></div><p class="note">Price comparison excludes dividends and transaction costs. Fonte: Yahoo Finance. This is not a portfolio backtest.</p>`;}catch(e){if(token===version)$('#comparison').textContent=`Comparison unavailable: ${e.message}`;}}
function render(){const token=++version;
 if (brazilPage) {
  const symbol = state().get('symbol');
  const selected = symbol ? assetOf(company(symbol.toUpperCase())) : brazilAsset();
  document.querySelectorAll('[data-brazil-asset]').forEach(link=>{
   if (link.dataset.brazilAsset===selected) link.setAttribute('aria-current','page');
   else link.removeAttribute('aria-current');
  });
 }
 const view=state().get('view')||(brazilPage?'screener':'overview');$('#market-context').textContent = isBrazil() || (view==='company' && company((state().get('symbol')||'').toUpperCase())?.ticker) ? '/ BRAZIL · B3' : view==='watchlist' || view==='trending' ? '/ EQUITIES' : '/ US EQUITIES';$('#notice').textContent='';$('#watch-count').textContent=saved.size;document.querySelectorAll('nav [data-view]').forEach(a=>{a.classList.toggle('active',a.dataset.view===view);if(a.dataset.view===view)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});if(view==='company'){const symbol=(state().get('symbol')||'AAPL').toUpperCase();if(company(symbol))rememberCompany(company(symbol).symbol);companyView(token);}else if(view==='trending')trendingView(token);else if(view==='screener'||view==='watchlist')screener(token,view==='watchlist');else if(view==='sectors')sectorsView();else if(view==='compare')compare(token);else overview(token);}
document.addEventListener('click',e=>{const save=e.target.closest('[data-save]');if(save){const s=save.dataset.save;saved.has(s)?saved.delete(s):saved.add(s);try{localStorage.setItem('eventline-research-watchlist-v2',JSON.stringify([...saved]));}catch{$('#notice').textContent='Browser storage is unavailable. Your watchlist will not survive a reload.';}$('#watch-count').textContent=saved.size;document.querySelectorAll(`[data-save="${s}"]`).forEach(el=>el.outerHTML=star(s));if(state().get('view')==='watchlist')screener(++version,true);return;}
 const t=e.target.closest('[data-tab]');if(t){go({view:'company',symbol:state().get('symbol')||'AAPL',tab:t.dataset.tab});return;}const r=e.target.closest('[data-range]');if(r){range=r.dataset.range;companyView(++version);return;}const so=e.target.closest('[data-sort]');if(so){descending=sort===so.dataset.sort?!descending:false;sort=so.dataset.sort;screener(++version,state().get('view')==='watchlist');return;}
 const link=e.target.closest('a');if(link && !e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey&&e.button===0){const u=new URL(link.href,location.href);if(u.origin===location.origin&&u.pathname===location.pathname&&u.search){e.preventDefault();$('#search-results').hidden=true;query='';sector=u.searchParams.get('sector')||'';go(Object.fromEntries(u.searchParams));}}});
document.addEventListener('change',e=>{if(e.target.matches('[data-compare]')){const values=[...document.querySelectorAll('[data-compare]')].map(x=>x.value);go({view:'compare',a:values[0],b:values[1],c:values[2]});}});
$('#global-search').oninput=e=>{const q=e.target.value.trim().toLowerCase();const found=q?(brazilPage?brazilListings:directory).filter(s=>`${s.symbol} ${s.name}`.toLowerCase().includes(q)).slice(0,8):[];$('#search-results').hidden=!q;$('#search-results').innerHTML=found.length?found.map(s=>`<a href="${href(s.symbol)}">${stockLogo(s)}<b>${esc(s.symbol)}</b>${esc(s.name)}</a>`).join(''):'<div class="empty">No match in the stock directory.</div>';};
$('#search-form').onsubmit=e=>{e.preventDefault();const q=$('#global-search').value.trim().toUpperCase();const s=company(q)|| (brazilPage ? brazilListings : directory).find(s=>s.name.toUpperCase().includes(q)||s.symbol.startsWith(q));if(s&&q){$('#search-results').hidden=true;go({view:'company',symbol:s.symbol});}};
document.addEventListener('keydown',e=>{if(e.key==='/'&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)){e.preventDefault();$('#global-search').focus();}if(e.key==='Escape')$('#search-results').hidden=true;});
document.addEventListener('click',e=>{if(!e.target.closest('#search-form'))$('#search-results').hidden=true;});
window.addEventListener('popstate',()=>{sector=state().get('sector')||'';query='';offset=0;render();});window.addEventListener('storage',e=>{if(e.key==='eventline-research-watchlist-v2'){try{const list=JSON.parse(e.newValue||'[]');if(Array.isArray(list)){saved=new Set(list.filter(s=>company(s)));render();}}catch{}}});
$('#today').textContent=new Date().toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric'}).toUpperCase();render();

async function trendingView(token) {
 const personal = state().get('mode') === 'personal';
 const days = state().get('days') === '1' ? 1 : 7;
 page.innerHTML = heading('Follow the attention.','Discover trending companies and revisit the names on your research radar.',"<span class=\"badge\">Em alta · US equities</span>") +
 `<div class="tabs"><a class="trend-tab ${!personal?'active':''}" href="?view=trending">Market trending</a><a class="trend-tab ${personal?'active':''}" href="?view=trending&mode=personal">Most viewed by you</a></div>
 <section class="panel"><div class="panel-top"><div><h2>${personal?'Your most-viewed companies':"Em alta on Yahoo Finance"}</h2><p>${personal?'Local research activity · not a global popularity ranking':'Provider ranking · matched to our S&P 500 directory'}</p></div>${personal?`<label class="trend-window">Window <select id="trend-window"><option value="1" ${days===1?'selected':''}>Last 24 hours</option><option value="7" ${days===7?'selected':''}>Last 7 days</option></select></label>`:"<button id=\"refresh-trending\">Atualizar ↻</button>"}</div>
 <div class="filters"><label>FILTER RESULTS<input id="trend-search" placeholder="Find a company or symbol…" /></label><span id="trend-count" class="muted"></span></div><div id="trend-results" aria-live="polite"><div class="empty">Loading trending companies…</div></div><p class="note" id="trend-source"></p></section>
 <section class="panel"><div class="profile"><h3>What does trending mean?</h3><p>${personal?'This list counts company-page visits in this browser. Reopening the same company within 30 minutes counts once, including switching between financial tabs. Only the last seven days are retained. No visitor data is sent to a server.':"The order comes from Yahoo Finance’s US trending feed. It is not a ranking by daily gains, volume, or Sojados pageviews. We keep the provider’s original ranks and show only symbols supported by our current company directory. A trending company may be falling in price."}</p></div></section>`;
 if(personal) $('#trend-window').onchange=e=>go({view:'trending',mode:'personal',days:e.target.value});
 else $('#refresh-trending').onclick=()=>{responses.delete('trending:US:1y');trendingView(++version);};
 try {
  let items, source;
  if(personal){researchHistory=readHistory();items=rankVisits(researchHistory,days).filter(item=>company(item.symbol)).map((item,i)=>({...item,rank:i+1}));source=historyAvailable?'Stored only in this browser · one visit per company per 30 minutes · up to 7 days of history.':'Browser storage is unavailable. Visit counts cannot be persisted.';}
  else {const data=await api('trending','US');if(token!==version)return;items=data.items.map(item=>({...item,symbol:item.symbol.replaceAll('-','.')})).filter(item=>company(item.symbol));source=`${data.source} · ${items.length} supported listings from ${data.items.length} provider results · Provider update: ${data.updatedAt?new Date(data.updatedAt).toLocaleString():'not supplied'} · Retrieved: ${new Date(data.fetchedAt).toLocaleString()} · Cached for up to five minutes. Rank gaps represent excluded symbols.`;}
  if(token!==version)return;
  $('#trend-source').textContent=source;
  function draw(){if(token!==version)return;const filter=$('#trend-search').value.trim().toLowerCase();const visible=items.filter(item=>`${item.symbol} ${company(item.symbol).name}`.toLowerCase().includes(filter));$('#trend-count').textContent=`${visible.length} companies`;
   $('#trend-results').innerHTML=visible.length?`<div class="table-wrap"><table><thead><tr><th>${personal?'Rank':'Provider rank'}</th><th>Company</th>${personal?'<th>Your visits</th>':''}<th>Price · USD</th><th>Day change</th><th>Volume</th><th>Watchlist</th></tr></thead><tbody>${visible.map(item=>{const s=company(item.symbol),q=quotes.get(s.symbol);return `<tr><td><span class="trend-rank">${item.rank}</span></td><td>${nameCell(s)}</td>${personal?`<td>${item.views}</td>`:''}<td data-price="${s.symbol}">${num(q?.price)}</td><td data-change="${s.symbol}" class="${cls(q?.change)}">${pct(q?.change)}</td><td data-volume="${s.symbol}">${compact(q?.volume)}</td><td>${star(s.symbol)}</td></tr>`;}).join('')}</tbody></table></div>`:`<div class="empty">${filter?'No companies match your search.':personal?'No research visits in this window yet. Open a company page to start your list.':'No symbols in this provider ranking match the current directory.'}<br/><a class="up" href="?view=screener">Explore the stock screener →</a></div>`;
   hydrate(visible.map(item=>company(item.symbol)),token);
  }
  $('#trend-search').oninput=draw;draw();
 }catch(e){if(token!==version)return;$('#trend-results').innerHTML=`<div class="empty">Em alta data is unavailable.<br/>${esc(e.message)}<br/><button id="retry-trending">Try again</button></div>`;$('#retry-trending').onclick=()=>trendingView(++version);$('#trend-source').textContent='No generated or sample ranking is used when the provider is unavailable.';}
}

// Live trade prints stay separate from Yahoo daily snapshots: no mixed-feed volume or return math.
let liveConnection, liveSymbols = '', streamUnavailable = false, streamState = 'snapshot', lastTradeReceived = 0;
const liveTrades = new Map();
let refreshingQuotes = false, streamTimer;
function feedMessage(message) { const el=$('#feed-status');if(el)el.textContent=message; }
function paintTrade(trade) {
 document.querySelectorAll(`[data-live="${trade.symbol}"]`).forEach(el=>{
  const text=`${num(trade.price)} · ${trade.feed.toUpperCase()} trade · ${new Date(trade.timestamp).toLocaleTimeString('en-US',{hour12:false,fractionalSecondDigits:3})}`;if(el.textContent!==text)el.textContent=text;
  el.title=`Exchange timestamp: ${trade.timestamp}. This is a trade print, not an NBBO quote. Main price, daily change, chart and volume above remain Yahoo snapshots.`;
  el.classList.toggle('quiet',Date.now()-Date.parse(trade.timestamp)>90000);
 });
}
function connectVisibleStocks() {
 if(document.hidden){liveConnection?.close();liveConnection=null;liveSymbols='';feedMessage('Updates paused while this tab is hidden');return;}
 const symbols=[...new Set([...document.querySelectorAll('[data-price]')].map(el=>el.dataset.price).filter(symbol=>!symbol.endsWith('.SA')))].sort().slice(0,30);
 for(const symbol of symbols)document.querySelectorAll(`[data-price="${symbol}"]`).forEach(el=>{
  if(!el.querySelector('[data-live]') && !el.parentElement.querySelector(`[data-live="${symbol}"]`)){
   const label=document.createElement('small');label.className='live-print';label.dataset.live=symbol;
   // Keep the quote's text node independent so periodic snapshot hydration cannot remove the stream label.
   if(el.tagName==='TD')el.appendChild(label);else el.insertAdjacentElement('afterend',label);
  }
 });
 for(const trade of liveTrades.values())paintTrade(trade);
 const signature=symbols.join(',');
 if(signature===liveSymbols)return;
 liveSymbols=signature;liveConnection?.close();liveConnection=null;
 if(streamUnavailable||!signature)return;
 const connection=new EventSource(`/api/markets/stream?symbols=${encodeURIComponent(signature)}`);liveConnection=connection;
 connection.addEventListener('status',event=>{if(connection!==liveConnection)return;const data=JSON.parse(event.data);streamState=data.state;feedMessage(data.message + (data.feed?` · ${data.feed.toUpperCase()} · trade prints only` : ''));if(data.state==='unconfigured'){streamUnavailable=true;connection.close();liveConnection=null;}});
 connection.addEventListener('trade',event=>{if(connection!==liveConnection)return;const trade=JSON.parse(event.data);const previous=liveTrades.get(trade.symbol);if(previous&&Date.parse(previous.timestamp)>Date.parse(trade.timestamp))return;liveTrades.set(trade.symbol,trade);lastTradeReceived=Date.now();paintTrade(trade);feedMessage(`Alpaca ${trade.feed.toUpperCase()} connected · last trade received ${new Date(lastTradeReceived).toLocaleTimeString()} · snapshots refresh every 60s`);});
 connection.onerror=()=>{if(connection===liveConnection&&!streamUnavailable)feedMessage('Live stream disconnected · reconnecting · snapshot data remains available');};
}
const streamObserver=new MutationObserver(()=>{clearTimeout(streamTimer);streamTimer=setTimeout(connectVisibleStocks,150);});
streamObserver.observe(page,{childList:true,subtree:true});
async function refreshVisibleQuotes() {
 if(refreshingQuotes||document.hidden)return;
 refreshingQuotes=true;const button=$('#quote-refresh');button.disabled=true;button.textContent='Refreshing…';
 const token=version;
 try {
  const symbols=[...new Set([...document.querySelectorAll('[data-price]')].map(el=>el.dataset.price))];
  for(const key of responses.keys())if(key.startsWith('chart:'))responses.delete(key);
  if(state().get('view')==='company')await companyView(token);
  else if(state().get('view')==='compare')await compare(token);
  
  else await hydrate(symbols.map(company).filter(Boolean),token);
  if(streamUnavailable)feedMessage(`Snapshot refresh attempted ${new Date().toLocaleTimeString()} · 60s cache · check quote timestamps; not guaranteed live`);
 }finally{refreshingQuotes=false;button.disabled=false;button.textContent="Atualizar preços";connectVisibleStocks();}
}
$('#quote-refresh').onclick=refreshVisibleQuotes;
synchronizeMarketRefresh(refreshVisibleQuotes);
setInterval(()=>{if(streamState==='connected'&&lastTradeReceived&&Date.now()-lastTradeReceived>90000){feedMessage('Stream connected · no recent trade received · market may be inactive');for(const trade of liveTrades.values())paintTrade(trade);}},15000);
document.addEventListener('visibilitychange',()=>{connectVisibleStocks();});
window.addEventListener('pagehide',()=>liveConnection?.close());
connectVisibleStocks();

enableTableDownloads(document.querySelector('#page'));
