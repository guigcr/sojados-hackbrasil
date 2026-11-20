import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanHistory, recordVisit, rankVisits } from '../src/lib/research-history.js';
const now=1800000000000,day=86400000;
test('reopening a company inside thirty minutes does not inflate visits',()=>{
 let history=recordVisit([],'AAPL',now-1800001);history=recordVisit(history,'AAPL',now);history=recordVisit(history,'AAPL',now+1000);
 assert.equal(history.length,2);assert.equal(rankVisits(history,7,now+1000)[0].views,2);
});
test('history drops malformed, future and old entries; windows and ties are deterministic',()=>{
 const history=[null,{symbol:'OLD',time:now-8*day},{symbol:'FUTURE',time:now+1},{symbol:'AAPL',time:now-2*day},{symbol:'MSFT',time:now-1},{symbol:'NVDA',time:now-2}];
 assert.equal(cleanHistory(history,now).length,3);assert.deepEqual(rankVisits(history,1,now).map(r=>r.symbol),['MSFT','NVDA']);assert.equal(rankVisits(history,7,now).length,3);
});
