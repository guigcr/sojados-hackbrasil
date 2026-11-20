import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { once } from 'node:events';
import { createResearchMiddleware, parseResearchRequest, researchCsv } from '../server/agro-research.mjs';

const sample={version:1,asOf:'2026-01-03T12:00:00Z',theme:'oferta_eua',query:'soybean',corpus:{documents:1,sources:1},signal:{state:'unconfigured'},items:[{
 docId:'one',title:'=IMPORTXML("bad")',source:'USDA',publishedAt:null,firstSeenAt:'2026-01-03T11:00:00Z',availableAt:'2026-01-03T11:00:00Z',referencePeriod:'2025-12',language:'en',score:1.2,excerpt:'Stocks, exports\n"soybeans"',url:'https://www.usda.gov/report',
}]};

async function serving(t,runner){
 const handler=createResearchMiddleware(runner);
 const server=http.createServer((req,res)=>void handler(req,res));
 server.listen(0,'127.0.0.1');await once(server,'listening');
 t.after(()=>{server.closeAllConnections();return new Promise(resolve=>server.close(resolve));});
 return 'http://127.0.0.1:'+server.address().port+'/api/agro/research';
}

test('research rejects invalid themes, naive/future cutoffs and oversized queries',()=>{
 const url=path=>new URL('http://localhost/api/agro/research'+path);
 for(const query of ['?theme=../../keys','?as_of=2025-01-01','?as_of=2099-01-01T00:00:00Z','?format=html','?q='+('x'.repeat(401)),'?q=%00'])assert.throws(()=>parseResearchRequest(url(query)));
 assert.equal(parseResearchRequest(url('?q=soybean&as_of=2025-01-01T00:00:00Z')).query,'soybean');
});

test('JSON and CSV share a cached research result, with spreadsheet-safe exports',async t=>{
 let calls=0;
 const base=await serving(t,async()=>{calls++;return sample;});
 const r=await fetch(base);assert.equal(r.status,200);assert.equal(r.headers.get('cache-control'),'no-store');
 assert.deepEqual(await r.json(),sample);
 const csv=await fetch(base+'?format=csv');
 assert.equal(csv.status,200);assert.match(csv.headers.get('content-disposition'),/\.csv/);
 const text=await csv.text();assert.match(text,/'=IMPORTXML/);assert.match(text,/'2025-12|2025-12/);assert.match(text,/""soybeans""/);
 assert.equal(calls,1);
 const post=await fetch(base,{method:'POST'});assert.equal(post.status,405);assert.equal(post.headers.get('allow'),'GET');
 assert.equal((await fetch(base+'?theme=invalid')).status,400);assert.equal(calls,1);
 assert.equal(researchCsv({...sample,items:[]}).split('\r\n').length,1);
});

test('pending queries are deduplicated and concurrency is bounded',async t=>{
 let finish;let calls=0;
 const wait=new Promise(resolve=>{finish=resolve;});
 const base=await serving(t,async()=>{calls++;await wait;return sample;});
 const first=fetch(base+'?q=first'),same=fetch(base+'?q=first'),second=fetch(base+'?q=second');
 // Wait for both runner slots to be occupied without depending on a fixed network delay.
 while(calls<2)await new Promise(resolve=>setImmediate(resolve));
 const busy=await fetch(base+'?q=third');assert.equal(busy.status,503);assert.equal(busy.headers.get('retry-after'),'5');
 finish();const responses=await Promise.all([first,same,second]);
 assert.ok(responses.every(response=>response.status===200));assert.equal(calls,2);
});

test('backend failures are explicit and do not expose provider credentials',async t=>{
 const base=await serving(t,async()=>{throw new Error('postgres://user:private-password@host');});
 const result=await fetch(base);assert.equal(result.status,503);
 const body=await result.text();assert.doesNotMatch(body,/private-password/);assert.match(body,/indexed database/);
});
