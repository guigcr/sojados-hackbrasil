import { test } from 'node:test';
import assert from 'node:assert/strict';
import { soybeanBaseline, minuteOutlook, getAgroLive } from '../server/agro-live.mjs';

test('soybean daily baseline matches local quantile and smoothed-frequency rules', () => {
 const closes = [{ time: 1700000000, close: 100 }];
 for (let i=0;i<16;i++) closes.push({
  time: 1700000000+(i+1)*86400,
  close: closes.at(-1).close*(i%2===0?1.1:.9),
 });
 const result=soybeanBaseline(closes);
 const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-9);
 near(result.central,closes.at(-1).close);
 near(result.lower,result.central*.9);
 near(result.upper,result.central*1.1);
 near(result.probabilityUp,.5);
 near(result.volatility,Math.sqrt(.16/15));
 assert.equal(result.observations,17);
 assert.equal(result.cutoff,new Date(closes.at(-1).time*1000).toISOString());
});

test('flat soybean history has zero volatility and no invented up observations', () => {
 const closes=Array.from({length:16},(_,i)=>({time:1700000000+i*86400,close:1200}));
 const result=soybeanBaseline(closes);
 assert.equal(result.central,1200);
 assert.equal(result.lower,1200);
 assert.equal(result.upper,1200);
 assert.equal(result.volatility,0);
 assert.equal(result.probabilityUp,1/17);
 assert.throws(()=>soybeanBaseline(closes.slice(0,15)),/16 completed/);
});

test('minute outlook separates flat returns, excludes session gaps and ignores future bars', () => {
 const points=[{time:1700000000,close:100}];
 for(let i=0;i<18;i++)points.push({
  time:1700000000+(i+1)*60,
  close:points.at(-1).close*(i%3===0?1.01:i%3===1?.99:1),
 });
 points.push({time:points.at(-1).time+3600,close:200});
 const quote={price:200,time:new Date(points.at(-1).time*1000).toISOString()};
 const result=minuteOutlook(points,quote);
 assert.equal(result.observations,18);
 assert.equal(result.probabilityUp,1/3);
 assert.equal(result.probabilityDown,1/3);
 assert.equal(result.probabilityFlat,1/3);
 assert.equal(result.tendency,'mixed');
 assert.ok(Math.abs(result.expectedReturn)<1e-10);
 assert.equal(minuteOutlook(points.slice(0,10),quote),null);
 assert.deepEqual(minuteOutlook([...points,{time:points.at(-1).time+60,close:1000}],quote),result);
});

test('daily outages preserve minute analysis and subsequent outages preserve quote timestamps', async t => {
 const {readdir,readFile}=await import('node:fs/promises');
 const directory=new URL('../previsao/saidas/',import.meta.url);
 const files=(await readdir(directory)).filter(f=>/^zsf\d+_.*\.json$/.test(f)).sort();
 const report=JSON.parse(await readFile(new URL(files.at(-1),directory)));
 const time=Math.floor(Date.now()/1000)-30;
 const timestamp=Array.from({length:20},(_,i)=>time-(19-i)*60);
 const prices=timestamp.map((_,i)=>1200+i*.25);
 t.mock.method(globalThis,'fetch',async url=>{
  if(String(url).includes('interval=1d'))throw new Error('Daily feed unavailable');
  return {ok:true,json:async()=>({chart:{result:[{
   meta:{symbol:report.contrato,regularMarketPrice:prices.at(-1),regularMarketTime:time},
   timestamp,indicators:{quote:[{close:prices}]},
  }]}})};
 });
 const snapshot=await getAgroLive();
 assert.equal(snapshot.mode,'snapshot');
 assert.equal(snapshot.quote.price,prices.at(-1));
 assert.ok(snapshot.outlook);
 assert.ok(snapshot.warning.includes('Daily history unavailable'));
 const clock=Date.now();
 t.mock.method(Date,'now',()=>clock+20000);
 t.mock.method(globalThis,'fetch',async()=>{throw new Error('Feed unavailable');});
 const retained=await getAgroLive();
 assert.equal(retained.mode,'last-known');
 assert.deepEqual(retained.quote,snapshot.quote);
 assert.deepEqual(retained.outlook,snapshot.outlook);
});
