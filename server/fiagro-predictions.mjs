import { readFile } from 'node:fs/promises';
import { HORIZONS, archivedDailyPoints, predictionSeries } from '../src/lib/fiagro-predictions.js';

const directory = JSON.parse(await readFile(new URL('../src/data/brazil-stocks.json',import.meta.url),'utf8')).agribusiness;
const funds = new Map(directory.map(row=>[row.ticker,row]));
const marketFormatter = new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo',year:'numeric',month:'2-digit',day:'2-digit'});
const dateInMarket = time => marketFormatter.format(new Date(time));
export function parseFiagroRequest(url) {
 const symbol = (url.searchParams.get('symbol') || 'KNCA11').toUpperCase();
 const horizon = url.searchParams.get('horizon') || '1d';
 if (!funds.has(symbol) || !Object.hasOwn(HORIZONS,horizon)) throw new Error('Choose a listed Fiagro and a supported horizon.');
 return {symbol,horizon};
}

export function fiagroChartPoints(chart, symbol, horizon, now) {
 if (chart?.meta?.symbol !== symbol+'.SA' || chart.meta.currency !== 'BRL') throw new Error('Unverified Fiagro quote.');
 const intraday = HORIZONS[horizon].interval === 'minute';
 const quote = chart.indicators?.quote?.[0] || {}, unique = new Map();
 const today = dateInMarket(now);
 for (const [i,second] of (chart.timestamp || []).entries()) {
  if (!Number.isFinite(second) || !Number.isFinite(quote.close?.[i]) || quote.close[i]<=0) continue;
  const start = second*1000, day = dateInMarket(start);
  if (intraday && (!Number.isFinite(quote.volume?.[i]) || quote.volume[i]<=0)) continue;
  const time = intraday ? start+60_000 : Date.parse(day+'T23:59:59.999Z');
  if (time>now || (!intraday && day>=today)) continue;
  unique.set(time,{time,close:quote.close[i],volume:Number.isFinite(quote.volume?.[i])?quote.volume[i]:null});
 }
 return [...unique.values()].sort((a,b)=>a.time-b.time);
}

export function archivedFiagroPoints(rows, now) {
 return archivedDailyPoints(rows,now);
}

async function provider(symbol, horizon) {
 const minute = HORIZONS[horizon].interval === 'minute';
 const query = new URLSearchParams({range:minute?'5d':'2y',interval:minute?'1m':'1d'});
 const response = await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${symbol}.SA?${query}`,{signal:AbortSignal.timeout(8000)});
 if (!response.ok) throw new Error('Quote provider unavailable.');
 return (await response.json()).chart?.result?.[0];
}
const archive = async symbol => JSON.parse(await readFile(new URL(`../public/b3-history/${symbol}.json`,import.meta.url),'utf8'));

export function createFiagroPredictionService({chartLoader=provider,archiveLoader=archive,clock=Date.now}={}) {
 const cache = new Map(),pending = new Map();
 async function load({symbol,horizon}) {
  const now = clock(), minute = HORIZONS[horizon].interval === 'minute';
  let points=[],quote=null,chart,mode='unavailable',source='No verified observations',warning=null;
  try {
   chart = await chartLoader(symbol,horizon);
   points = fiagroChartPoints(chart,symbol,horizon,now);
   if (!points.length) throw new Error('No completed bars.');
   const price=chart.meta.regularMarketPrice,time=chart.meta.regularMarketTime*1000;
   if (Number.isFinite(price) && price>0 && Number.isFinite(time) && time<=now+1000) quote={price,time};
   mode = now-points.at(-1).time > (minute?120_000:7*86400_000) ? 'delayed' : 'snapshot';
   source='Yahoo Finance · unofficial provider snapshots';
   if (mode==='delayed') warning='The last completed observation is old. Predictions are tied to its displayed cutoff.';
  } catch {
   const retained=cache.get(symbol+':'+horizon)?.data;
   if (retained?.points?.length && ['snapshot','delayed','last-known'].includes(retained.mode)) {
    return {...retained,mode:'last-known',checkedAt:new Date(now).toISOString(),captureEligible:false,
     warning:'Provider unavailable. Last received observations and their original timestamps are retained; no new forecast is captured.'};
   }
   if (!minute) {
    try {points=archivedFiagroPoints(await archiveLoader(symbol),now);} catch {points=[];}
    mode=points.length?'archive':'unavailable';source=points.length?'B3 COTAHIST · local daily archive':source;
    warning='Provider unavailable. Dated daily observations are shown; these are not current quotes.';
   } else warning='Completed, traded minute bars are unavailable. No intraday history or HFT signals have been invented.';
  }
  const predictions=predictionSeries(points,symbol,horizon),latest=predictions.at(-1) || null;
  // Capture daily forecasts only before the verified session end. A stale prior-close
  // forecast must not be presented as issued before a close that has already happened.
  const sessionEnd=chart?.meta?.currentTradingPeriod?.regular?.end*1000;
  const captureEligible=mode==='snapshot' && Boolean(latest) && (minute
   ? latest.targetTime>now
   : Number.isFinite(sessionEnd) && sessionEnd>now);
  return {version:1,symbol,name:funds.get(symbol).name,currency:'BRL',horizon,horizonLabel:HORIZONS[horizon].label,
   checkedAt:new Date(now).toISOString(),mode,source,quote,warning,captureEligible,
   points,predictions,latest,refreshSeconds:15,
   modelNote:'Trailing 60 matured horizon returns; minimum40 samples; empirical price projection and P10–P90 band; Dirichlet(1,1,1) frequencies. Uncalibrated. Prices are not adjusted for distributions or corporate actions.'};
 }
 return async options => {
  // Validate injected/programmatic callers as strictly as HTTP callers.
  if (!funds.has(options.symbol) || !Object.hasOwn(HORIZONS,options.horizon)) throw new Error('Unsupported Fiagro request.');
  const key=options.symbol+':'+options.horizon,hit=cache.get(key);
  if (hit && clock()-hit.time<15_000) return hit.data;
  if (!pending.has(key)) {
   if (pending.size>=4) throw new Error('Prediction service is busy.');
   const task=load(options).then(data=>{
    if (cache.size>=80) cache.delete(cache.keys().next().value);
    cache.set(key,{time:clock(),data});return data;
   }).finally(()=>pending.delete(key));pending.set(key,task);
  }
  return pending.get(key);
 };
}

export function createFiagroPredictionMiddleware(service=createFiagroPredictionService()) {
 return async (req,res) => {
  const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
  const send=(status,data,extra={})=>{res.writeHead(status,{...headers,...extra});res.end(JSON.stringify(data));};
  if (req.method!=='GET') return send(405,{error:'Predictions support GET only.'},{Allow:'GET'});
  let options;
  try {options=parseFiagroRequest(new URL(req.url,'http://localhost'));} catch {return send(400,{error:'Choose a listed Fiagro and a supported horizon.'});}
  try {return send(200,await service(options));} catch {return send(503,{error:'Fiagro predictions are temporarily unavailable. Please retry.'});}
 };
}
export const fiagroPredictionMiddleware=createFiagroPredictionMiddleware();
