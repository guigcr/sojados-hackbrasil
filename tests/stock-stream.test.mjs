import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeTrade, stockStreamMiddleware } from '../server/stock-stream.mjs';
test('trade parser rejects invalid prices and preserves precise exchange timestamps',()=>{
 const time='2026-11-13T20:00:00.123456789Z';const trade=normalizeTrade({T:'t',S:'AAPL',p:250.5,t:time});assert.equal(trade.timestamp,time);assert.equal(trade.price,250.5);
 for(const p of [NaN,0,-1,Infinity])assert.equal(normalizeTrade({T:'t',S:'AAPL',p,t:time}),null);
 assert.equal(normalizeTrade({T:'q',S:'AAPL',p:10,t:time}),null);
 assert.equal(normalizeTrade({T:'t',S:'<html>',p:10,t:time}),null);
});
test('unconfigured stream explicitly announces snapshot mode without opening a socket',()=>{
 const key=process.env.ALPACA_API_KEY, secret=process.env.ALPACA_SECRET_KEY;
 delete process.env.ALPACA_API_KEY;delete process.env.ALPACA_SECRET_KEY;
 let output='',ended=false,code;
 const res={writeHead(c){code=c;},flushHeaders(){},write(value){output+=value;return true;},end(){ended=true;}};
 try{stockStreamMiddleware({url:'/api/markets/stream?symbols=AAPL',method:'GET',headers:{}},res,()=>assert.fail('unexpected next'));assert.equal(code,200);assert.match(output,/unconfigured/);assert.ok(ended);assert.doesNotMatch(output,/secret|ALPACA_API_KEY/);}finally{if(key!==undefined)process.env.ALPACA_API_KEY=key;if(secret!==undefined)process.env.ALPACA_SECRET_KEY=secret;}
});
test('shared stream authenticates server-side, subscribes and relays only matching trades',async()=>{
 const {EventEmitter}=await import('node:events');const originalWS=globalThis.WebSocket;const originalKey=process.env.ALPACA_API_KEY,originalSecret=process.env.ALPACA_SECRET_KEY;let instance;
 class FakeSocket{static OPEN=1;onclose=()=>{};readyState=1;sent=[];constructor(){instance=this;}send(value){this.sent.push(JSON.parse(value));}close(){this.onclose?.();}}
 const res=new EventEmitter();let output='';res.writeHead=()=>{};res.flushHeaders=()=>{};res.write=value=>{output+=value;return true;};res.end=()=>{};
 process.env.ALPACA_API_KEY='test-id';process.env.ALPACA_SECRET_KEY='test-secret';globalThis.WebSocket=FakeSocket;
 try{stockStreamMiddleware({url:'/api/markets/stream?symbols=AAPL',method:'GET',headers:{}},res,()=>assert.fail());instance.onopen();assert.equal(instance.sent[0].action,'auth');instance.onmessage({data:JSON.stringify([{T:'success',msg:'authenticated'}])});assert.deepEqual(instance.sent[1],{action:'subscribe',trades:['AAPL']});instance.onmessage({data:JSON.stringify([{T:'t',S:'MSFT',p:10,t:'2026-11-13T20:00:00Z'},{T:'t',S:'AAPL',p:250,t:'2026-11-13T20:00:00.123Z'}])});assert.match(output,/"price":250/);assert.doesNotMatch(output,/MSFT|test-secret|test-id/);}finally{res.emit('close');globalThis.WebSocket=originalWS;if(originalKey===undefined)delete process.env.ALPACA_API_KEY;else process.env.ALPACA_API_KEY=originalKey;if(originalSecret===undefined)delete process.env.ALPACA_SECRET_KEY;else process.env.ALPACA_SECRET_KEY=originalSecret;}
});
