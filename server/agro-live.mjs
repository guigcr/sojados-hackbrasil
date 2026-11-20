import { readdir, readFile } from 'node:fs/promises';

const reportDirectory = new URL('../previsao/saidas/', import.meta.url);
let cached, pending;
const REFRESH_MS = 15000;

export function soybeanBaseline(closes) {
 const returns = closes.slice(1).map((bar, i) => bar.close / closes[i].close - 1);
 if (returns.length < 15) throw new Error('At least 16 completed daily closes are required.');
 const recent = returns.slice(-60);
 const ordered = [...recent].sort((a,b) => a-b);
 const quantile = p => {
  const index = (ordered.length-1)*p, lower = Math.floor(index);
  return ordered[lower] + (ordered[Math.ceil(index)]-ordered[lower])*(index-lower);
 };
 const mean = recent.reduce((a,b)=>a+b,0)/recent.length;
 const volatility = Math.sqrt(recent.reduce((sum,value)=>sum+(value-mean)**2,0)/(recent.length-1));
 const last = closes.at(-1);
 return {
  cutoff: new Date(last.time*1000).toISOString(),
  central: last.close,
  lower: last.close*(1+quantile(.1)),
  upper: last.close*(1+quantile(.9)),
  probabilityUp: (returns.filter(value=>value>0).length+1)/(returns.length+2),
  volatility, observations: closes.length,
  method: 'Last-close baseline · empirical daily-return quantiles · Beta(1,1) up-frequency',
 };
}

async function latestReport() {
 const files = (await readdir(reportDirectory))
  .filter(name=>/^zsf\d+_\d{4}-\d{2}-\d{2}\.json$/.test(name))
  .sort((a,b)=>a.slice(-15).localeCompare(b.slice(-15)));
 const file = files.at(-1);
 if (!file) throw new Error('No generated soybean research report is available.');
 const report = JSON.parse(await readFile(new URL(file,reportDirectory),'utf8'));
 if (!/^ZS[FHKNQUX]\d{2}\.CBT$/.test(report.contrato)) throw new Error('Unsupported soybean contract.');
 return { file,report };
}

function parsePoints(data) {
 const closes = data.indicators?.quote?.[0]?.close || [];
 return (data.timestamp || []).flatMap((time,i)=>
  Number.isFinite(time)&&Number.isFinite(closes[i])&&closes[i]>0
   ? [{time,close:closes[i]}] : []).sort((a,b)=>a.time-b.time);
}
async function chart(symbol,range,interval) {
 const response = await fetch('https://query1.finance.yahoo.com/v8/finance/chart/'+encodeURIComponent(symbol)+'?range='+range+'&interval='+interval, {
  signal:AbortSignal.timeout(8000),
 });
 if (!response.ok) throw new Error('Provider returned '+response.status);
 const data = (await response.json()).chart?.result?.[0];
 if (!data) throw new Error('No provider prices for this contract.');
 return data;
}
async function refresh() {
 const {file,report} = await latestReport();
 const checkedAt = new Date().toISOString();
 try {
  const [intraday,daily] = await Promise.all([
   chart(report.contrato,'5d','1m'), chart(report.contrato,'3mo','1d'),
  ]);
  const meta = intraday.meta;
  if (meta.symbol !== report.contrato || daily.meta?.symbol !== report.contrato) throw new Error('Provider contract mismatch.');
  const time = meta.regularMarketTime, price = meta.regularMarketPrice;
  if (!Number.isFinite(time)||!Number.isFinite(price)||price<=0||time*1000>Date.now()+60000) throw new Error('Invalid quote.');
  const zone = meta.exchangeTimezoneName || 'America/Chicago';
  const marketDate = new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'});
  const today = marketDate.format(new Date());
  // Exclude the current exchange day so incomplete daily bars cannot train the model.
  const completed = parsePoints(daily).filter(row=>marketDate.format(new Date(row.time*1000))<today);
  const started = performance.now();
  const analysis = soybeanBaseline(completed);
  const computationMs = performance.now()-started;
  return {
   mode:'snapshot', contract:report.contrato, unit:'US cents / bushel',
   quote:{price,time:new Date(time*1000).toISOString()},
   points:parsePoints(intraday).slice(-240), analysis, computationMs,
   checkedAt, source:'Yahoo Finance · unofficial snapshots · provider delay may apply',
   reportFile:file, reportTarget:report.alvo, refreshSeconds:15,
  };
 } catch {
  const q = report.quantitativo;
  return {
   mode:'archive',contract:report.contrato,unit:'US cents / bushel',
   quote:null,points:[],analysis:{
    cutoff:report.corte,central:q.preço_central,
    lower:q.faixa_empírica_p10_p90[0],upper:q.faixa_empírica_p10_p90[1],
    probabilityUp:q.direção.probabilidade_alta,
    volatility:q.volatilidade_diária,observations:q.n_fechamentos,
    method:q.método_preço,
   },
   checkedAt,source:'Local generated report · '+file,reportFile:file,
   reportTarget:report.alvo,refreshSeconds:15,
   warning:'Quote provider unavailable. Displaying dated local research. Retrying automatically.',
  };
 }
}
export async function getAgroLive() {
 if (cached && Date.now()-cached.time<REFRESH_MS) return cached.data;
 if (!pending) pending=refresh().then(data=>{
  cached={time:Date.now(),data};return data;
 }).finally(()=>{pending=undefined;});
 return pending;
}
export async function agroLiveMiddleware(req,res) {
 if (req.method!=='GET') {res.writeHead(405,{'Allow':'GET'});res.end();return;}
 try {
  const data=await getAgroLive();
  res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});
  res.end(JSON.stringify(data));
 } catch {
  res.writeHead(503,{'Content-Type':'application/json','Cache-Control':'no-store'});
  res.end(JSON.stringify({error:'Soybean research is temporarily unavailable.'}));
 }
}
