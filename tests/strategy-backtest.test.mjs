import assert from 'node:assert/strict';
import test from 'node:test';
import { backtest } from '../server/strategy-backtest.mjs';

const bars=[
 {date:'2026-01-02',open:10,close:100},
 {date:'2026-01-05',open:20,close:30},
 {date:'2026-01-06',open:40,close:42},
];
test('signals execute at the next open with fees and no same-bar lookahead',async()=>{
 const signals=[1,0,1];
 const result=await backtest(bars,()=>signals.shift());
 assert.equal(result.equity[0].value,100000);
 assert.equal(result.trades.length,2);
 assert.deepEqual(result.trades.map(x=>[x.date,x.side,x.price]),[
  ['2026-01-05','Buy',20],['2026-01-06','Sell',40],
 ]);
 assert.ok(Math.abs(result.final-200000*.999/1.001)<1e-7);
});
test('invalid weights fail instead of trading',async()=>{
 await assert.rejects(backtest(bars,()=>1.1),/between 0 and 1/);
});
