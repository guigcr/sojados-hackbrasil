import test from 'node:test';
import assert from 'node:assert/strict';
import { captureSnapshot, cleanCaptures, comparablePath, forecastAt, predictionSeries, predictionStats, resolveForecast } from '../src/lib/fiagro-predictions.js';
import { archivedFiagroPoints, createFiagroPredictionMiddleware, createFiagroPredictionService, fiagroChartPoints, parseFiagroRequest } from '../server/fiagro-predictions.mjs';
import { createFiagroNewsMiddleware, createFiagroNewsService, parseFiagroNews } from '../server/fiagro-news.mjs';

const points = (n=100) => Array.from({length:n},(_,i)=>({time:Date.UTC(2026,10,19,13,i+1),close:100+i*.02+Math.sin(i)*.1,volume:100}));
const response = () => ({status:null,headers:{},body:'',writeHead(status,headers){this.status=status;this.headers=headers;},end(body){this.body=body;}});
function chart(rows=points()) {
 return {meta:{symbol:'KNCA11.SA',currency:'BRL',regularMarketPrice:rows.at(-1).close,
  regularMarketTime:rows.at(-1).time/1000,currentTradingPeriod:{regular:{end:rows.at(-1).time/1000+3600}}},
  timestamp:rows.map(row=>(row.time-60000)/1000),indicators:{quote:[{close:rows.map(row=>row.close),volume:rows.map(row=>row.volume)}]}};
}

test('Fiagro request whitelist rejects arbitrary symbols, paths and horizons',()=>{
 for (const query of ['?symbol=ZS=F','?symbol=../../private','?horizon=1s','?symbol=PETR4','?horizon=constructor'])
  assert.throws(()=>parseFiagroRequest(new URL('http://localhost/'+query)));
 assert.deepEqual(parseFiagroRequest(new URL('http://localhost/?symbol=knca11&horizon=5m')),{symbol:'KNCA11',horizon:'5m'});
});

test('completed minute bars require the exact fund, BRL, actual volume and known close time',()=>{
 const rows=points(),data=chart(rows),now=rows.at(-1).time-30000;
 data.indicators.quote[0].volume[3]=0;
 const clean=fiagroChartPoints(data,'KNCA11','1m',now);
 assert.equal(clean.length,98);
 assert.ok(clean.every(row=>row.time<=now&&row.volume>0));
 assert.throws(()=>fiagroChartPoints(data,'RURA11','1m',now));
 assert.throws(()=>fiagroChartPoints({...data,meta:{...data.meta,currency:'USD'}},'KNCA11','1m',now));
});

test('future prices cannot change a past forecast or its frequency estimates',()=>{
 const rows=points(150),first=forecastAt(rows,85,'KNCA11','5m');
 const changed=rows.map((row,i)=>i>85?{...row,close:row.close*5}:row);
 assert.deepEqual(forecastAt(changed,85,'KNCA11','5m'),first);
 assert.ok(first.trainingLastTime<=first.baseTime);
 assert.ok(Math.abs(Object.values(first.probabilities).reduce((a,b)=>a+b,0)-1)<1e-12);
 assert.equal(first.estimateCalibrated,false);
 assert.equal(forecastAt(rows,20,'KNCA11','1m'),null);
});

test('intraday scoring excludes missing minutes and overnight session gaps',()=>{
 const rows=points(),gap=rows.map((row,i)=>i>=70?{...row,time:row.time+86400000}:row);
 assert.equal(comparablePath(gap,68,'5m'),false);
 assert.equal(resolveForecast(forecastAt(rows,68,'KNCA11','5m'),gap).status,'unscored');
 const sparse=rows.filter((_,i)=>i!==70);
 assert.equal(comparablePath(sparse,68,'5m'),false);
});

test('flat-price majority cannot inflate the non-flat directional hit rate',()=>{
 const rows=points().map(row=>({...row,close:100}));
 const records=predictionSeries(rows,'KNCA11','1m'),stats=predictionStats(records);
 assert.ok(records.every(row=>row.direction==='flat'));
 assert.equal(stats.allClassRate,1);
 assert.equal(stats.directionalRate,null);
 assert.equal(stats.directionalN,0);
});

test('captured predictions keep their issued values, deduplicate and resolve only later',()=>{
 const rows=points(),latest=forecastAt(rows,99,'KNCA11','1m'),now=rows.at(-1).time+1000;
 const snapshot={symbol:'KNCA11',horizon:'1m',latest,points:rows,mode:'snapshot',captureEligible:true,source:'Fixture'};
 let saved=captureSnapshot([],snapshot,now);
 assert.equal(saved.length,1);assert.equal(saved[0].origin,'captured');
 const changed={...snapshot,latest:{...latest,expectedPrice:9999}};
 saved=captureSnapshot(saved,changed,now+1000);
 assert.equal(saved.length,1);assert.equal(saved[0].expectedPrice,latest.expectedPrice);
 const extended=[...rows,{time:latest.targetTime,close:110,volume:100}];
 saved=captureSnapshot(saved,{...snapshot,points:extended,captureEligible:false},latest.targetTime+1000);
 assert.equal(saved[0].status,'resolved');assert.equal(saved[0].actualPrice,110);
 const revised=extended.map((row,i)=>i===100?{...row,close:50}:row);
 assert.equal(resolveForecast(saved[0],revised).actualPrice,110);
 assert.equal(captureSnapshot([],snapshot,latest.targetTime+1000).length,0);
 assert.equal(captureSnapshot([],{...snapshot,mode:'archive'},now).length,0);
 assert.equal(cleanCaptures([{...saved[0],capturedAt:latest.targetTime+2000}],latest.targetTime+3000).length,0);
});

test('archived daily parsing rejects invalid/future dates and never constructs minute history',async()=>{
 const now=Date.UTC(2026,10,20),rows=[['20261119',0,0,0,90,10],['20260230',0,0,0,90,10],['20261121',0,0,0,90,10]];
 assert.equal(archivedFiagroPoints(rows,now).length,1);
 const service=createFiagroPredictionService({clock:()=>now,chartLoader:async()=>{throw new Error('secret');},archiveLoader:async()=>rows});
 const daily=await service({symbol:'KNCA11',horizon:'1d'});
 assert.equal(daily.mode,'archive');assert.equal(daily.captureEligible,false);assert.equal(daily.quote,null);
 const minute=await service({symbol:'KNCA11',horizon:'1m'});
 assert.equal(minute.mode,'unavailable');assert.equal(minute.predictions.length,0);assert.equal(minute.points.length,0);
 assert.doesNotMatch(JSON.stringify(daily),/secret/);
});

test('concurrent same-fund requests share one bounded provider refresh',async()=>{
 let calls=0;const rows=points(),now=rows.at(-1).time+1000;
 const service=createFiagroPredictionService({clock:()=>now,chartLoader:async()=>{calls++;return chart(rows);}});
 const options={symbol:'KNCA11',horizon:'1m'};
 const [a,b]=await Promise.all([service(options),service(options)]);
 assert.equal(calls,1);assert.deepEqual(a,b);assert.equal(a.mode,'snapshot');assert.equal(a.captureEligible,true);
});

test('prediction middleware validates methods and hides provider internals without binding a port',async()=>{
 const handler=createFiagroPredictionMiddleware(async()=>{throw new Error('private-provider-token');});
 for (const [req,status] of [[{method:'POST',url:'/'},405],[{method:'GET',url:'/?symbol=bad'},400],[{method:'GET',url:'/'},503]]) {
  const res=response();await handler(req,res);assert.equal(res.status,status);assert.doesNotMatch(res.body,/private-provider-token/);
 }
});

test('provider outages retain original observations without recapturing an old forecast',async()=>{
 const rows=points();let now=rows.at(-1).time+1000,fail=false;
 const service=createFiagroPredictionService({clock:()=>now,chartLoader:async()=>{if(fail)throw new Error('offline');return chart(rows);}});
 const options={symbol:'KNCA11',horizon:'1m'},first=await service(options);
 now+=16000;fail=true;const retained=await service(options);
 assert.equal(retained.mode,'last-known');assert.equal(retained.captureEligible,false);
 assert.deepEqual(retained.quote,first.quote);assert.equal(retained.latest.cutoff,first.latest.cutoff);
 assert.notEqual(retained.checkedAt,first.checkedAt);
});

const now=Date.UTC(2026,10,20,12);
const rss='<rss><channel><item><title><![CDATA[KNCA11 &amp; crédito]]></title><link>https://example.com/fund</link><pubDate>Fri, 20 Nov 2026 10:00:00 GMT</pubDate><source>Publisher</source></item><item><title>Fiagro sector</title><link>https://example.com/sector</link><pubDate>Thu, 19 Nov 2026 10:00:00 GMT</pubDate></item><item><title>Bad</title><link>javascript:alert(1)</link><pubDate>Fri, 20 Nov 2026 10:00:00 GMT</pubDate></item><item><title>Future</title><link>https://example.com/future</link><pubDate>Sun, 22 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>';
test('headlines preserve publisher time and distinguish a fund mention from sector context',()=>{
 const items=parseFiagroNews(rss,'KNCA11',now);
 assert.equal(items.length,2);assert.equal(items[0].title,'KNCA11 & crédito');assert.equal(items[0].scope,'selected_fund');
 assert.equal(items[1].scope,'fiagro_sector');assert.equal(items[0].publisher,'Publisher');
 assert.throws(()=>parseFiagroNews('<html>unavailable</html>','KNCA11',now));
});

test('news outages retain actual old timestamps or return an explicit empty state',async()=>{
 let clock=now,fail=false,calls=0;
 const service=createFiagroNewsService({clock:()=>clock,feedLoader:async()=>{calls++;if(fail)throw new Error('private');return rss;}});
 const first=await service('KNCA11');fail=true;clock+=121000;
 const retained=await service('KNCA11');assert.equal(retained.state,'last-known');assert.equal(retained.fetchedAt,first.fetchedAt);
 assert.equal(retained.items[0].publishedAt,first.items[0].publishedAt);assert.equal(calls,2);
 const unavailable=await service('RURA11');assert.equal(unavailable.items.length,0);assert.equal(unavailable.state,'unavailable');
 const handler=createFiagroNewsMiddleware(service),res=response();await handler({method:'GET',url:'/?symbol=bad'},res);assert.equal(res.status,400);
});
