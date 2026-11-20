import { readFile } from 'node:fs/promises';

const datasets = {
 'BTC-USD': {currency:'USD',source:'Coinbase Exchange · 1h'},
 BOVA11: {currency:'BRL',source:'B3 COTAHIST · 1D'},
 PETR4: {currency:'BRL',source:'B3 COTAHIST · 1D'},
};
export const supportsStrategyMarket = symbol => Object.hasOwn(datasets,symbol);
let bitcoinCache, bitcoinRequest;

function parseBitcoin(rows, now) {
 if (!Array.isArray(rows)) throw new Error('Coinbase returned an invalid candle series.');
 const unique = new Map();
 for (const row of rows) {
  if (!Array.isArray(row)) continue;
  const [time,low,high,open,close,volume] = row;
  if (!Number.isSafeInteger(time) || time<=0 || (time+3600)*1000>now || ![low,high,open,close].every(n=>Number.isFinite(n)&&n>0) || !Number.isFinite(volume) || volume<0) continue;
  unique.set(time,{date:new Date(time*1000).toISOString(),open,high,low,close,volume});
 }
 return [...unique.values()].sort((a,b)=>a.date.localeCompare(b.date)).slice(-240);
}

async function bitcoin() {
 if (bitcoinCache && Date.now()-bitcoinCache.time<60000) return bitcoinCache.bars;
 if (!bitcoinRequest) bitcoinRequest=(async()=>{
  const response=await fetch('https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600',{signal:AbortSignal.timeout(8000)});
  if (!response.ok) throw new Error('Coinbase historical candles are temporarily unavailable.');
  const bars=parseBitcoin(await response.json(),Date.now());
  if (bars.length<2) throw new Error('Coinbase returned too few closed candles.');
  bitcoinCache={time:Date.now(),bars};
  return bars;
 })().finally(()=>{bitcoinRequest=undefined;});
 return bitcoinRequest;
}

export async function strategyMarket(symbol) {
 if (!supportsStrategyMarket(symbol)) throw new Error('Unknown dataset.');
 let bars;
 if (symbol==='BTC-USD') bars=await bitcoin();
 else {
  const raw=JSON.parse(await readFile(new URL('../public/b3-history/'+symbol+'.json',import.meta.url),'utf8'));
  bars=raw.filter(row=>row.slice(1,5).every(n=>Number.isFinite(n)&&n>0)).map(([date,open,high,low,close,volume])=>({
   date:date.slice(0,4)+'-'+date.slice(4,6)+'-'+date.slice(6,8),open,high,low,close,volume,
  }));
 }
 return {symbol,...datasets[symbol],bars};
}

export function movingAverageSignal() {
 const prices=[];
 return bar=>{
  prices.push(bar.close);
  if (prices.length>20) prices.shift();
  if (prices.length<20) return 0;
  const sum = values=>values.reduce((total,price)=>total+price,0);
  return Number(sum(prices.slice(-5))*4>sum(prices));
 };
}
