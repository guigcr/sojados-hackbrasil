import { readFile } from 'node:fs/promises';

const funds = new Set(JSON.parse(await readFile(new URL('../src/data/brazil-stocks.json',import.meta.url),'utf8')).agribusiness.map(row=>row.ticker));
const decode = value => String(value || '').replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g,'$1')
 .replace(/&(?:amp|lt|gt|quot|apos);|&#(?:\d+|x[0-9a-f]+);/gi,entity=>{
  const standard={'&amp;':'&','&lt;':'<','&gt;':'>','&quot;':'"','&apos;':"'"};
  if (standard[entity]) return standard[entity];
  const code=entity.startsWith('&#x')?parseInt(entity.slice(3,-1),16):parseInt(entity.slice(2,-1),10);
  return Number.isFinite(code)&&code>0&&code<=0x10ffff?String.fromCodePoint(code):'';
 }).replace(/<[^>]*>/g,'').trim();
const field = (item,name) => decode(item.match(new RegExp(`<${name}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${name}>`,'i'))?.[1]);

export function parseFiagroNews(xml,symbol,now=Date.now()) {
 if (typeof xml!=='string' || xml.length>1_000_000 || !/<rss\b/i.test(xml)) throw new Error('Invalid news feed.');
 const unique=new Map();
 for (const match of xml.matchAll(/<item\b[^>]*>([\s\S]*?)<\/item>/gi)) {
  const body=match[1],title=field(body,'title'),link=field(body,'link'),published=Date.parse(field(body,'pubDate'));
  if (!title || !Number.isFinite(published) || published>now+60_000) continue;
  let url;
  try {url=new URL(link);if (url.protocol!=='https:' || url.username || url.password) continue;} catch {continue;}
  const publisher=field(body,'source') || 'Publisher via Google News';
  unique.set(url.href,{id:url.href,title:title.slice(0,350),url:url.href,publisher:publisher.slice(0,150),
   publishedAt:new Date(published).toISOString(),scope:new RegExp(`\\b${symbol}\\b`,'i').test(title)?'selected_fund':'fiagro_sector'});
 }
 return [...unique.values()].sort((a,b)=>Date.parse(b.publishedAt)-Date.parse(a.publishedAt)).slice(0,15);
}

async function loadFeed(symbol) {
 const query=new URLSearchParams({q:`"${symbol}" OR "Fiagro" when:7d`,hl:'pt-BR',gl:'BR',ceid:'BR:pt-419'});
 const response=await fetch('https://news.google.com/rss/search?'+query,{signal:AbortSignal.timeout(8000)});
 if (!response.ok) throw new Error('News source unavailable.');
 const length=Number(response.headers.get('content-length'));
 if (length>1_000_000) throw new Error('News feed too large.');
 return response.text();
}

export function createFiagroNewsService({feedLoader=loadFeed,clock=Date.now}={}) {
 const cache=new Map(),pending=new Map();
 return async symbol => {
  if (!funds.has(symbol)) throw new Error('Unsupported fund.');
  const now=clock(),hit=cache.get(symbol);
  if (hit && now-hit.time<120_000) return hit.data;
  if (!pending.has(symbol)) {
   if (pending.size>=4) throw new Error('News service busy.');
   const task=(async()=>{
    let data;
    try {
     const items=parseFiagroNews(await feedLoader(symbol),symbol,now);
     data={version:1,symbol,state:items.length?'available':'empty',items,fetchedAt:new Date(now).toISOString(),checkedAt:new Date(now).toISOString(),source:'Google News RSS · publisher headlines'};
    } catch {
     data=hit?.data?.items?.length?{...hit.data,state:'last-known',checkedAt:new Date(now).toISOString()}
      :{version:1,symbol,state:'unavailable',items:[],fetchedAt:null,checkedAt:new Date(now).toISOString(),source:'Google News RSS · unavailable'};
    }
    if (cache.size>=40) cache.delete(cache.keys().next().value);
    cache.set(symbol,{time:now,data});return data;
   })().finally(()=>pending.delete(symbol));pending.set(symbol,task);
  }
  return pending.get(symbol);
 };
}

export function createFiagroNewsMiddleware(service=createFiagroNewsService()) {
 return async (req,res)=>{
  const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
  const send=(status,data,extra={})=>{res.writeHead(status,{...headers,...extra});res.end(JSON.stringify(data));};
  if (req.method!=='GET') return send(405,{error:'News supports GET only.'},{Allow:'GET'});
  const symbol=(new URL(req.url,'http://localhost').searchParams.get('symbol') || 'KNCA11').toUpperCase();
  if (!funds.has(symbol)) return send(400,{error:'Choose a listed Fiagro.'});
  try {return send(200,await service(symbol));} catch {return send(503,{error:'Fiagro headlines are temporarily unavailable.'});}
 };
}
export const fiagroNewsMiddleware=createFiagroNewsMiddleware();
