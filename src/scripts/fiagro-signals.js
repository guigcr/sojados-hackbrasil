import { HORIZONS, archivedDailyPoints, captureSnapshot, cleanCaptures, predictionSeries, predictionStats } from '../lib/fiagro-predictions.js';
import { downloadCsv } from './market-csv.js';

const el = id => document.getElementById('fp-'+id);
const funds = JSON.parse(el('directory').textContent),names = new Map(funds.map(fund=>[fund.symbol,fund.name]));
const storageKey = 'eventline-fiagro-prediction-captures-v1';
const currency = value => Number.isFinite(value) ? value.toLocaleString('en-US',{style:'currency',currency:'BRL',maximumFractionDigits:2}) : '—';
const percent = value => Number.isFinite(value) ? (value*100).toFixed(1)+'%' : '—';
const timestamp = (value,daily=false) => {
 const time = typeof value==='number'?value:Date.parse(value);
 return Number.isFinite(time)?new Date(time).toLocaleString('en-GB',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'short',...(daily?{}:{hour:'2-digit',minute:'2-digit',second:'2-digit'}),hour12:false})+(daily?'':' BRT'):'—';
};
const node = (tag,text,className) => {const element=document.createElement(tag);if(text!==undefined)element.textContent=text;if(className)element.className=className;return element;};
const sideLabel = {up:'Up',down:'Down',flat:'No change',mixed:'Mixed'};
let horizon='1d',data=null,news=null,captures=[],storageError=false,paused=false,busy=false,newsBusy=false;
let generation=0,newsGeneration=0,controller,newsController,timer,newsTimer,chartRows=[];
try {captures=cleanCaptures(JSON.parse(localStorage.getItem(storageKey)||'[]'));} catch {storageError=true;}

function readQuery() {
 const params=new URLSearchParams(location.search),symbol=params.get('symbol'),requested=params.get('horizon');
 el('symbol').value=names.has(symbol)?symbol:'KNCA11';
 horizon=Object.hasOwn(HORIZONS,requested)?requested:'1d';
 for (const button of document.querySelectorAll('[data-horizon]')) button.setAttribute('aria-pressed',String(button.dataset.horizon===horizon));
}
function setQuery() {
 const url=new URL(location.href);url.searchParams.set('symbol',el('symbol').value);url.searchParams.set('horizon',horizon);
 history.replaceState(null,'',url.pathname+url.search+url.hash);
}
function records() {
 if (!data) return [];
 const combined=new Map(data.predictions.map(row=>[row.id,row]));
 for (const record of captures) if (record.symbol===data.symbol && record.horizon===data.horizon) combined.set(record.id,record);
 const origin=el('origin').value;
 return [...combined.values()].filter(row=>origin==='all'||row.origin===origin).sort((a,b)=>a.baseTime-b.baseTime);
}
function describeRecord(row) {
 const observed=row.status==='resolved'?`Observed ${currency(row.actualPrice)} · ${row.directionCorrect?'Correct class':'Class miss'}`
  :row.status==='unscored'?'Unscored · '+row.reason:'Awaiting '+HORIZONS[row.horizon].label.toLowerCase();
 return `${timestamp(row.baseTime,HORIZONS[row.horizon].interval==='daily')} · Projected ${currency(row.expectedPrice)} · ${observed}`;
}

function renderTimeline() {
 const rows=records().slice(-Number(el('window').value)),stats=predictionStats(rows);
 chartRows=rows;
 el('accuracy').textContent=percent(stats.directionalRate);
 el('accuracy-note').textContent=`${stats.directionalWins} / ${stats.directionalN} resolved up/down calls · ${stats.flatCalls} no-change calls excluded`;
 el('tape-count').textContent=`${rows.length} displayed · ${rows.filter(row=>row.origin==='captured').length} captured here · ${stats.pending} pending · ${stats.allClassN} scored calls across all classes`;
 const body=el('tape-rows');body.replaceChildren();
 const daily=HORIZONS[horizon].interval==='daily';
 for (const record of [...rows].reverse()) {
  const row=node('tr');row.tabIndex=0;
  row.addEventListener('mouseenter',()=>el('chart-caption').textContent=describeRecord(record));
  row.addEventListener('focus',()=>el('chart-caption').textContent=describeRecord(record));
  const cutoff=node('td');cutoff.append(node('strong',timestamp(record.baseTime,daily)));
  const source=node('span',record.origin==='captured'?'Captured here':"Reconstrução histórica",'signal-record');source.dataset.origin=record.origin;cutoff.append(source);
  if (record.capturedAt) cutoff.append(node('small','Captured '+timestamp(record.capturedAt)));
  const side=node('td'),badge=node('span',sideLabel[record.direction] || 'Unavailable','signal-side');badge.dataset.side=record.direction;side.append(badge);
  const probability=node('td',percent(record.probabilities[record.direction]));probability.append(node('small','Uncalibrated frequency'));
  const projection=node('td');projection.append(node('strong',currency(record.expectedPrice)),node('small',`${currency(record.lower)} – ${currency(record.upper)}`));
  const observed=node('td');observed.append(node('strong',record.status==='resolved'?currency(record.actualPrice):'—'));
  observed.append(node('small',record.observedAt?timestamp(record.observedAt,daily):record.targetTime?timestamp(record.targetTime):HORIZONS[horizon].label));
  const outcome=node('td'),result=node('span',record.status==='resolved'?(record.direction==='mixed'?'Mixed · not scored':record.directionCorrect?'Correct direction':'Direction miss'):record.status==='unscored'?'Not scored':'Pending','signal-result');
  result.dataset.result=record.status==='resolved'?(record.directionCorrect?'correct':'miss'):record.status;
  if (record.status==='resolved' && record.direction==='flat') result.textContent=record.directionCorrect?'No-change match':'No-change miss';
  if (record.status==='unscored') result.title=record.reason;
  outcome.append(result);row.append(cutoff,side,probability,projection,observed,outcome);body.append(row);
 }
 if (!rows.length) {
  const row=node('tr'),cell=node('td',el('origin').value==='captured'?'No forecasts have been captured for this fund and horizon on this device. Capture requires a current provider snapshot and an unresolved future target.':'Not enough comparable observations for this horizon. The baseline requires 40 matured samples.','signal-table-empty');cell.colSpan=6;row.append(cell);body.append(row);
 }
 el('export').disabled=!rows.length;
 drawChart();
}

function drawChart() {
 const canvas=el('chart'),width=canvas.clientWidth,height=width<500?270:320;
 if (!width) return;
 const ratio=window.devicePixelRatio||1;canvas.width=width*ratio;canvas.height=height*ratio;
 const ctx=canvas.getContext('2d');if (!ctx) return;ctx.scale(ratio,ratio);
 const full=data?.points||[];
 el('chart-empty').hidden=full.length>1;
 if (full.length<2) {el('chart-empty').textContent=busy?'Loading dated observations…':'No comparable intraday observations. Select a daily horizon to view the archived fund history.';return;}
 const index=new Map(full.map((point,i)=>[point.time,i])),config=HORIZONS[horizon];
 const start=Math.max(0,chartRows.length?(index.get(chartRows[0].baseTime)??full.length-60)-3:full.length-60);
 const visible=full.slice(start),pending=chartRows.filter(row=>row.status==='pending'&&index.has(row.baseTime));
 const finalIndex=Math.max(full.length-1,...pending.map(row=>index.get(row.baseTime)+config.bars));
 const chartValues=[...visible.map(point=>point.close),...chartRows.flatMap(row=>[row.expectedPrice,row.lower,row.upper])].filter(Number.isFinite);
 const min=Math.min(...chartValues),max=Math.max(...chartValues),padding=(max-min)*.12||min*.01;
 const left=14,right=width<500?65:80,top=22,bottom=40;
 const x=i=>left+(i-start)*(width-left-right)/Math.max(1,finalIndex-start);
 const y=price=>top+(max+padding-price)*(height-top-bottom)/(max-min+2*padding);
 ctx.font='12px "DM Sans",sans-serif';ctx.textBaseline='middle';
 for (let i=0;i<5;i++) {
  const value=min-padding+(max-min+2*padding)*i/4,yy=y(value);
  ctx.strokeStyle='#2b4837';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(width-right,yy);ctx.stroke();
  ctx.fillStyle='#9ab7a3';ctx.fillText(value.toFixed(2),width-right+10,yy);
 }
 ctx.strokeStyle='#95cfac';ctx.lineWidth=2;ctx.beginPath();
 visible.forEach((point,i)=>i?ctx.lineTo(x(start+i),y(point.close)):ctx.moveTo(x(start+i),y(point.close)));ctx.stroke();
 const resolved=chartRows.filter(row=>row.status==='resolved'&&index.has(row.observedAt));
 ctx.strokeStyle='#d8b56e';ctx.lineWidth=1.5;ctx.setLineDash([4,4]);ctx.beginPath();
 resolved.forEach((row,i)=>i?ctx.lineTo(x(index.get(row.observedAt)),y(row.expectedPrice)):ctx.moveTo(x(index.get(row.observedAt)),y(row.expectedPrice)));ctx.stroke();ctx.setLineDash([]);
 for (const row of resolved) {ctx.fillStyle='#dec07e';ctx.beginPath();ctx.arc(x(index.get(row.observedAt)),y(row.expectedPrice),2.2,0,Math.PI*2);ctx.fill();}
 const latest=pending.at(-1);
 if (latest) {
  const base=index.get(latest.baseTime),target=base+config.bars;
  ctx.strokeStyle='#c3d4c9';ctx.setLineDash([5,5]);ctx.beginPath();ctx.moveTo(x(base),y(latest.basePrice));ctx.lineTo(x(target),y(latest.expectedPrice));ctx.stroke();ctx.setLineDash([]);
  ctx.strokeStyle='#c3d4c966';ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(x(target),y(latest.lower));ctx.lineTo(x(target),y(latest.upper));ctx.stroke();
 }
 ctx.fillStyle='#9ab7a3';ctx.textBaseline='alphabetic';
 const daily=config.interval==='daily';
 ctx.fillText(timestamp(visible[0].time,daily).replace(' BRT',''),left,height-12);
 const endLabel=finalIndex>full.length-1?`Next ${config.bars} ${daily?'observed sessions':'minute bars'}`:timestamp(full.at(-1).time,daily).replace(' BRT','');
 ctx.textAlign='right';ctx.fillText(endLabel,width-right,height-12);
}

function render() {
 const latest=data.latest,last=data.points.at(-1),daily=HORIZONS[horizon].interval==='daily';
 const modes={snapshot:'Provider snapshot',delayed:'Delayed / inactive','last-known':'Last received observations',archive:'Archived daily history',unavailable:"Intradiário data unavailable"};
 el('state').textContent=paused?'Updates paused':modes[data.mode] || 'Unavailable';el('state').dataset.mode=data.mode;
 el('check').textContent='Checked '+timestamp(data.checkedAt)+' · '+data.symbol;
 el('chart-title').textContent=data.symbol+' · '+HORIZONS[horizon].label.toLowerCase();
 el('price-label').textContent=data.quote?'Provider quote · BRL':"Último fechamento observado · R$";
 el('price').textContent=currency(data.quote?.price??last?.close);
 el('price-time').textContent=(data.quote?'Quote ':'Data date ')+timestamp(data.quote?.time??last?.time,!data.quote&&daily);
 el('forecast').textContent=currency(latest?.expectedPrice);
 el('band').textContent=latest?`P10–P90 ${currency(latest.lower)} – ${currency(latest.upper)}`:'At least 40 matured samples required';
 el('direction').textContent=latest?(sideLabel[latest.direction]+' · '+(data.mode!=='snapshot'?'dated baseline':'frequency leader')):'No forecast available';
 el('direction').dataset.direction=latest?.direction||'mixed';
 el('estimate-label').textContent=latest&&latest.direction!=='mixed'?sideLabel[latest.direction]+' · historical frequency':"Frequência histórica da direção";
 el('estimate').textContent=percent(latest?.probabilities[latest.direction]);
 for (const side of ['up','down','flat']) el(side).textContent=percent(latest?.probabilities[side]);
 el('sample').textContent=latest?`${latest.trainingSamples} matured ${horizon} returns · cutoff ${timestamp(latest.baseTime,daily)} · uncalibrated frequencies · price moves only`:'No frequency estimates without sufficient comparable observations.';
 el('notice').replaceChildren(node('span',data.warning || (daily?"Visão MFT · one or five observed daily sessions. Provider snapshots may be delayed. Price forecasts exclude fund distributions and trading costs.":"Intradiário monitoring · completed, traded minute bars with 15-second checks. This is a HFT-style display, not exchange tick streaming or HFT execution.")));
 el('notice').dataset.caution=String(data.mode!=='snapshot');
 if (!daily&&(!last||!latest)) {const button=node('button','View daily history');button.type='button';button.onclick=()=>changeHorizon('1d');el('notice').append(button);}
 el('capture-note').textContent=storageError?'Device storage is unavailable. Captures are kept only in this page session; CSV export remains available.'
  :`Captures are saved on this device while the page is open. ${data.captureEligible&&!paused?'A new future forecast can be captured from this snapshot.':'This view does not currently qualify for a new future capture.'} Reconstructed history remains labelled separately.`;
 el('chart-caption').textContent=`${data.source} · ${daily?'Daily dates; conservative UTC day-end cutoff':'Completed traded minutes only'} · Focus a timeline row to inspect its exact values.`;
 renderTimeline();
}

async function localFallback(symbol,requested) {
 if (HORIZONS[requested].interval!=='daily') throw new Error('The intraday feed is unavailable. Select a daily horizon for archived history.');
 const response=await fetch('/b3-history/'+symbol+'.json',{signal:AbortSignal.timeout(5000)});
 if (!response.ok) throw new Error('The fund history is unavailable. Please retry.');
 const points=archivedDailyPoints(await response.json()),predictions=predictionSeries(points,symbol,requested);
 return {version:1,symbol,horizon:requested,points,predictions,latest:predictions.at(-1)||null,quote:null,mode:'archive',captureEligible:false,
  checkedAt:new Date().toISOString(),source:'B3 COTAHIST · local daily archive',warning:'Current provider unavailable. This is a dated reconstruction from the selected fund’s archived daily closes.'};
}

async function refresh(manual=false) {
 if (document.hidden || (paused&&!manual) || (busy&&!manual)) return;
 const request=++generation,symbol=el('symbol').value,requested=horizon;
 controller?.abort();controller=new AbortController();const current=controller;
 busy=true;el('refresh').disabled=true;
 el('chart-title').textContent=symbol+' · '+HORIZONS[requested].label.toLowerCase();
 if (data&&(data.symbol!==symbol||data.horizon!==requested)) {data=null;chartRows=[];el('tape-rows').replaceChildren();for(const key of ['price','forecast','estimate','accuracy','up','down','flat'])el(key).textContent='—';drawChart();}
 el('state').textContent='Checking observations';el('state').dataset.mode='loading';
 try {
  let result;
  try {
   const response=await fetch('/api/fiagro/predictions?'+new URLSearchParams({symbol,horizon:requested}),{signal:AbortSignal.any([current.signal,AbortSignal.timeout(15000)]),cache:'no-store'});
   if (!(response.headers.get('content-type')||'').includes('application/json')) throw new Error('Prediction service unavailable.');
   result=await response.json();
   if (!response.ok || result.version!==1 || result.symbol!==symbol || result.horizon!==requested || !Array.isArray(result.points) || !Array.isArray(result.predictions)) throw new Error('The prediction response could not be verified.');
  } catch (error) {if(current.signal.aborted)throw error;result=await localFallback(symbol,requested);}
  if (request!==generation) return;
  data=result;
  captures=captureSnapshot(captures,{...data,captureEligible:data.captureEligible&&!paused&&!document.hidden},Date.now());
  try {localStorage.setItem(storageKey,JSON.stringify(captures));} catch {storageError=true;}
  render();
 } catch (error) {
  if (request!==generation || current.signal.aborted) return;
  el('state').textContent='Connection unavailable';el('state').dataset.mode='error';
  el('notice').textContent=(error.message||'The prediction feed is unavailable.')+(data?' Previous data is retained with its original cutoff.':' No current predictions have been substituted.');
  el('notice').dataset.caution='true';
  if (!data) {el('chart-empty').hidden=false;el('chart-empty').textContent='No verified data for this view. Choose a daily horizon or retry.';renderTimeline();}
 } finally {if(request===generation){busy=false;el('refresh').disabled=false;}}
}

async function refreshNews(manual=false) {
 if (document.hidden || (paused&&!manual) || (newsBusy&&!manual)) return;
 const request=++newsGeneration,symbol=el('symbol').value;
 newsController?.abort();newsController=new AbortController();const current=newsController;
 newsBusy=true;el('news-refresh').disabled=true;el('news-status').textContent='Checking publisher headlines for '+symbol+' and the Fiagro sector…';
 el('news-search').href='https://news.google.com/search?'+new URLSearchParams({q:symbol+' Fiagro',hl:'pt-BR',gl:'BR',ceid:'BR:pt-419'});
 if (news&&news.symbol!==symbol) {news=null;el('news-list').replaceChildren(node('p','Loading the selected fund’s news…','signal-empty'));}
 try {
  const response=await fetch('/api/fiagro/news?'+new URLSearchParams({symbol}),{signal:AbortSignal.any([current.signal,AbortSignal.timeout(12000)]),cache:'no-store'});
  if (!(response.headers.get('content-type')||'').includes('application/json')) throw new Error('Publisher headlines are temporarily unavailable.');
  const result=await response.json();
  if (!response.ok || result.version!==1 || result.symbol!==symbol || !Array.isArray(result.items)) throw new Error('News could not be verified.');
  if (request!==newsGeneration) return;
  news=result;el('news-list').replaceChildren();
  for (const item of result.items) {
   let url;try {url=new URL(item.url);if(url.protocol!=='https:')continue;} catch {continue;}
   const story=node('article',undefined,'signal-story'),top=node('div');top.append(node('span',item.scope==='selected_fund'?symbol+' mention':'Fiagro sector'),node('span',timestamp(item.publishedAt)));
   const heading=node('h3'),link=node('a',item.title);link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';heading.append(link);
   story.append(top,heading,node('p',item.publisher));el('news-list').append(story);
  }
  if (!result.items.length) el('news-list').append(node('p',result.state==='unavailable'?"The news source is unavailable. Abrir busca de notícias below; no substitute headlines have been generated.":'No eligible headlines are available for this search.','signal-empty'));
  el('news-status').textContent=(result.state==='last-known'?'Last received headlines · ':result.state==='unavailable'?"Fonte unavailable · ":'Publisher headlines · ')+(result.fetchedAt?'Fetched '+timestamp(result.fetchedAt):'Retrying automatically')+' · Publication time is shown on each story.';
 } catch (error) {
  if (request!==newsGeneration || current.signal.aborted) return;
  el('news-status').textContent='News unavailable.'+(news?' Previous headlines retain their original dates.':' Use publisher search below.');
  if (!news) el('news-list').replaceChildren(node('p','Publisher retrieval failed. No synthetic news has been substituted.','signal-empty'));
 } finally {if(request===newsGeneration){newsBusy=false;el('news-refresh').disabled=false;}}
}

function changeHorizon(value) {horizon=value;for(const button of document.querySelectorAll('[data-horizon]'))button.setAttribute('aria-pressed',String(button.dataset.horizon===horizon));setQuery();void refresh(true);}
function schedule() {clearInterval(timer);clearInterval(newsTimer);if(document.hidden||paused)return;void refresh();void refreshNews();timer=setInterval(()=>void refresh(),15000);newsTimer=setInterval(()=>void refreshNews(),120000);}
el('symbol').addEventListener('change',()=>{setQuery();void refresh(true);void refreshNews(true);});
for (const button of document.querySelectorAll('[data-horizon]')) button.addEventListener('click',()=>changeHorizon(button.dataset.horizon));
el('origin').addEventListener('change',renderTimeline);el('window').addEventListener('change',renderTimeline);
el('refresh').onclick=()=>void refresh(true);el('news-refresh').onclick=()=>void refreshNews(true);
el('pause').onclick=()=>{paused=!paused;el('pause').setAttribute('aria-pressed',String(paused));el('pause').textContent=paused?"Retomar atualizações":"Pausar atualizações";if(data)render();schedule();};
el('export').onclick=()=>{
 const rows=records();if(!rows.length)return;
 downloadCsv('fiagro-predictions-'+el('symbol').value+'-'+horizon,[
  ['fund','horizon','model','record_origin','data_source','data_mode','data_cutoff_utc','captured_at_utc','direction','frequency_up','frequency_down','frequency_flat','calibrated_probability',
   'training_samples','base_price_brl','projected_price_brl','empirical_p10','empirical_p90','observed_target_utc','observed_price_brl','outcome_status','direction_correct'],
  ...rows.map(row=>[row.symbol,row.horizon,row.model,row.origin,row.source||data.source,row.dataMode||data.mode,row.cutoff,row.capturedAt?new Date(row.capturedAt).toISOString():'',row.direction,
   row.probabilities.up,row.probabilities.down,row.probabilities.flat,false,row.trainingSamples,row.basePrice,row.expectedPrice,row.lower,row.upper,
   row.observedAt?new Date(row.observedAt).toISOString():'',row.actualPrice??'',row.status,row.directionCorrect??'']),
 ]);
};
new ResizeObserver(drawChart).observe(el('chart'));
document.addEventListener('visibilitychange',schedule);
window.addEventListener('pagehide',()=>{clearInterval(timer);clearInterval(newsTimer);controller?.abort();newsController?.abort();});
window.addEventListener('pageshow',()=>{busy=false;newsBusy=false;schedule();});
window.addEventListener('popstate',()=>{readQuery();void refresh(true);void refreshNews(true);});
readQuery();schedule();
