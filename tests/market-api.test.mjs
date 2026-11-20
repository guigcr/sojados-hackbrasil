import test from 'node:test';
import assert from 'node:assert/strict';
import { getMarketData } from '../server/market-api.mjs';
test('daily change uses previous trading day, drops null bars, and caches calls', async () => {
 const original=globalThis.fetch; let count=0;
 globalThis.fetch=async()=>{count++;return{ok:true,json:async()=>({chart:{result:[{meta:{regularMarketPrice:110,regularMarketTime:1735920000,chartPreviousClose:20,currency:'USD'},timestamp:[1735747200,1735833600,1735920000],indicators:{quote:[{close:[null,100,110],open:[null,99,105],high:[null,101,111],low:[null,98,104],volume:[null,1000,1200]}]}}]}})}};
 try {const q=await getMarketData('chart','TEST');assert.equal(q.previous,100);assert.ok(Math.abs(q.change-10)<1e-9);assert.equal(q.points.length,2);await getMarketData('chart','TEST');assert.equal(count,1);}finally{globalThis.fetch=original;}
});
test('rejects invalid symbols and ranges before fetching',async()=>{
 await assert.rejects(getMarketData('chart','../secrets'),/Invalid ticker/);
 await assert.rejects(getMarketData('chart','AAPL','unsupported'),/Unsupported/);
});
test('financials preserve zero, negative values, fiscal dates and currency',async()=>{
 const original=globalThis.fetch;globalThis.fetch=async()=>({ok:true,json:async()=>({timeseries:{result:[{meta:{type:['annualNetIncome']},annualNetIncome:[{asOfDate:'2025-09-30',reportedValue:{raw:0},currencyCode:'USD'},{asOfDate:'2024-09-30',reportedValue:{raw:-30},currencyCode:'USD'},{asOfDate:'2023-09-30',reportedValue:{raw:null},currencyCode:'USD'}]}]}})});
 try{const q=await getMarketData('financials','TESTF');assert.deepEqual(q.records.NetIncome,[{date:'2025-09-30',value:0,currency:'USD'},{date:'2024-09-30',value:-30,currency:'USD'}]);}finally{globalThis.fetch=original;}
});
test('trending retains provider ranks while rejecting duplicate or unsafe symbols',async()=>{
 const original=globalThis.fetch;globalThis.fetch=async()=>({ok:true,json:async()=>({finance:{result:[{quotes:[{symbol:'BTC-USD'},{symbol:'AAPL'},{symbol:'AAPL'},{symbol:'<script>'},{symbol:'MSFT'}],jobTimestamp:1735920000000}]}})});
 try{const d=await getMarketData('trending','');assert.deepEqual(d.items,[{symbol:'BTC-USD',rank:1},{symbol:'AAPL',rank:2},{symbol:'MSFT',rank:5}]);assert.equal(d.updatedAt,'2025-01-03T16:00:00.000Z');}finally{globalThis.fetch=original;}
});
