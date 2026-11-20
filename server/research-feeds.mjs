import { stat, readFile } from 'node:fs/promises';

const gamma = 'https://gamma-api.polymarket.com/markets?closed=false&active=true&limit=30&order=volume24hr&ascending=false';
const anbima = 'https://api.anbima.com.br';
const cache = new Map();
const pending = new Map();

async function json(url, options) {
 const response = await fetch(url, { ...options, signal: AbortSignal.timeout(12000) });
 if (!response.ok) throw Object.assign(new Error('Source unavailable'), { status:response.status });
 return response.json();
}

async function cached(key, ttl, load) {
 const existing = cache.get(key);
 if (existing && Date.now()-existing.time<ttl) return existing.value;
 if (pending.has(key)) return pending.get(key);
 const task = Promise.resolve().then(load).then(value=>{
  if(cache.size>=200&&!cache.has(key))cache.delete(cache.keys().next().value);
  cache.set(key,{ time:Date.now(), value });
  return value;
 });
 pending.set(key,task);
 try { return await task; } finally { pending.delete(key); }
}

function list(value) {
 try { return Array.isArray(value)?value:JSON.parse(value); } catch { return []; }
}

const topics = {
 bitcoin: ['Bitcoin'], politics: ['election', 'president'],
 commodities: ['gold', 'crude oil', 'silver'], soybeans: ['soybean', 'soybeans', 'soja'],
};
const matchesSoy = /\b(soybeans?|soja)\b/i;
const finite = value => value != null && value !== '' && Number.isFinite(Number(value)) ? Number(value) : null;
function market(row, topic) {
 const outcomes=list(row.outcomes), prices=list(row.outcomePrices), tokens=list(row.clobTokenIds);
 const event=row.events?.[0]?.slug;
 const question=String(row.question || '');
 const category=topic==='all' ? (/bitcoin|\bbtc\b/i.test(question)?'bitcoin':matchesSoy.test(question)?'soybeans':'other') : topic;
 return {
  id:String(row.id), question, category, description:row.description, resolutionSource:row.resolutionSource,
  outcomes:Array.isArray(outcomes)?outcomes:[], tokens:Array.isArray(tokens)?tokens:[],
  prices:Array.isArray(prices)?prices.map(value=>{const n=finite(value);return n!=null&&n>=0&&n<=1?n:null;}):[],
  priceType:'Gamma outcome price', volume24h:finite(row.volume24hr), volumeTotal:finite(row.volumeNum ?? row.volume),
  liquidity:finite(row.liquidityNum ?? row.liquidity), spread:finite(row.spread), change24h:finite(row.oneDayPriceChange),
  endDate:row.endDate, updatedAt:row.updatedAt,
  url:typeof event==='string'&&/^[a-z0-9-]+$/.test(event)?'https://polymarket.com/event/'+event:null,
 };
}
async function predictions(topic='all') {
 let rows;
 if(topic==='all'){
  rows=await json(gamma);
 }else{
  const results=await Promise.all(topics[topic].map(async term=>{
   const payload=await json('https://gamma-api.polymarket.com/public-search?'+new URLSearchParams({q:term,events_status:'active',limit_per_type:'12',search_profiles:'false',search_tags:'false'}));
   if(payload.events!=null&&!Array.isArray(payload.events))throw new Error('Unexpected search data');
   return (payload.events||[]).flatMap(event=>(event.markets||[]).map(row=>({...row,events:[{slug:event.slug}]})));
  }));
  rows=results.flat();
 }
 if (!Array.isArray(rows)) throw new Error('Unexpected market data');
 const unique=new Map();
 for(const row of rows){
  if(!row.id||!row.question||row.active!==true||row.closed!==false)continue;
  if(topic==='soybeans'&&!matchesSoy.test(row.question))continue;
  unique.set(String(row.id),market(row,topic));
 }
 return { fetchedAt:new Date().toISOString(), markets:[...unique.values()].sort((a,b)=>(b.volume24h??0)-(a.volume24h??0)).slice(0,60) };
}

function token(id, secret) {
 return cached('anbima-token',240000,async()=>{
  const response=await json(anbima+'/oauth/access-token',{
   method:'POST',headers:{'Content-Type':'application/json',Authorization:'Basic '+Buffer.from(id+':'+secret).toString('base64')},
   body:JSON.stringify({grant_type:'client_credentials'}),
  });
  if(typeof response.access_token!=='string')throw new Error('Invalid authentication response');
  const duration=Number(response.expires_in);
  return { value:response.access_token, expires:Date.now()+(duration>0?duration:60)*1000-5000 };
 });
}

async function credit(kind,id,secret) {
 const path=kind==='receivables'?'cri-cra':'debentures';
 let auth=await token(id,secret);
 if(auth.expires<=Date.now()){cache.delete('anbima-token');auth=await token(id,secret);}
 const endpoint=anbima+'/feed/precos-indices/v1/'+path+'/mercado-secundario';
 const request=access=>json(endpoint,{headers:{client_id:id,access_token:access.value}});
 let data;
 try { data=await request(auth); }
 catch (error) {
  if(error.status!==401)throw error;
  if(cache.get('anbima-token')?.value===auth)cache.delete('anbima-token');
  data=await request(await token(id,secret));
 }
 const rows=Array.isArray(data)?data:data.data??data.resultados;
 if(!Array.isArray(rows))throw new Error('Unexpected pricing response');
 return rows;
}

export async function researchFeeds(req,res,path) {
 const send=(status,data)=>{
  res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});
  res.end(JSON.stringify(data));
 };
 if(req.method!=='GET')return send(405,{error:'Method not allowed'});
 try {
  if(path==='/api/research/predictions'){
   const topic=new URL(req.url||path,'http://localhost').searchParams.get('topic')||'all';
   if(topic!=='all'&&!Object.hasOwn(topics,topic))return send(400,{error:'Unknown topic'});
   return send(200,await cached('predictions:'+topic,60000,()=>predictions(topic)));
  }
  if(path==='/api/research/prediction-history'){
   const tokenId=new URL(req.url||path,'http://localhost').searchParams.get('token')||'';
   if(!/^\d{1,78}$/.test(tokenId))return send(400,{error:'Invalid token'});
   const history=await cached('prediction-history:'+tokenId,60000,async()=>{
    const data=await json('https://clob.polymarket.com/prices-history?'+new URLSearchParams({market:tokenId,interval:'1w',fidelity:'60'}));
    if(!Array.isArray(data.history))throw new Error('Unexpected chart data');
    return data.history.filter(p=>Number.isFinite(p.t)&&Number.isFinite(p.p)&&p.p>=0&&p.p<=1).sort((a,b)=>a.t-b.t);
   });
   return send(200,{history});
  }
  if(path==='/api/research/futures'){
   const file=process.env.B3_FUTURES_FILE;
   if(!file)return send(200,{configured:false});
   const info=await stat(file);
   if(!info.isFile()||info.size>25*1024*1024)throw new Error('Invalid settlement file');
   return send(200,{configured:true,csv:await readFile(file,'utf8'),fileUpdatedAt:info.mtime.toISOString()});
  }
  const kind=path.split('/').at(-1);
  if(!['receivables','debentures'].includes(kind))return send(404,{error:'Unknown feed'});
  const id=process.env.ANBIMA_CLIENT_ID, secret=process.env.ANBIMA_CLIENT_SECRET;
  if(!id||!secret)return send(200,{configured:false});
  return send(200,{configured:true,rows:await cached('credit:'+kind,300000,()=>credit(kind,id,secret))});
 } catch(error) {
  const denied=error.status===401||error.status===403;
  return send(502,{error:denied?'Provider authorization failed. Verify credentials and feed access.':'The configured source is currently unavailable.'});
 }
}
