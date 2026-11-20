import { test } from 'node:test';
import assert from 'node:assert/strict';
import { soybeanBaseline } from '../server/agro-live.mjs';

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
