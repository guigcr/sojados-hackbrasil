import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { serializeCsv } from '../src/scripts/market-csv.js';

const ragRoot = fileURLToPath(new URL('../soja_rag/', import.meta.url));
const localPython = fileURLToPath(new URL('../soja_rag/.venv/bin/python', import.meta.url));

export function parseResearchRequest(url) {
 const theme = url.searchParams.get('theme') || 'oferta_eua';
 const query = (url.searchParams.get('q') || '').trim();
 const asOf = url.searchParams.get('as_of') || '';
 const format = url.searchParams.get('format') || 'json';
 const topics = new Set(['oferta_eua','clima_brasil','clima_argentina','demanda_china','politica_comercial','cambio_brl','biodiesel_oleo']);
 if (!topics.has(theme) || query.length > 400 || query.includes('\0') || !['json','csv'].includes(format)
  || (asOf && (!/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)$/.test(asOf) || !Number.isFinite(Date.parse(asOf)) || Date.parse(asOf) > Date.now()))) {
  throw new Error('Choose a valid topic and a UTC cutoff at or before the current time. Queries may contain up to 400 characters.');
 }
 return { theme, query, asOf, format };
}

export function runResearch({ theme, query, asOf }) {
 const args = ['-m','sojarag.web','--theme',theme,'--query='+query];
 if (asOf) args.push('--as-of',asOf);
 return new Promise((resolve,reject) => {
  execFile(process.env.SOJA_PYTHON || localPython,args,{cwd:ragRoot,timeout:20000,maxBuffer:2*1024*1024,windowsHide:true},(error,stdout)=>{
   if (error) return reject(new Error('The research service is unavailable. Check the RAG environment, database and migrations.'));
   try {
    const data=JSON.parse(stdout);
    if(data.version!==1 || !Array.isArray(data.items) || !data.corpus || !data.signal)throw new Error('Invalid research response.');
    resolve(data);
   } catch { reject(new Error('The research service returned an invalid response.')); }
  });
 });
}

export function researchCsv(data) {
 return serializeCsv([
  ['query_as_of_utc','theme','query','doc_id','title','source','published_at_utc','first_seen_at_utc','available_at_utc','reference_period','language','retrieval_score','excerpt','source_url'],
  ...data.items.map(item=>[data.asOf,data.theme,data.query,item.docId,item.title,item.source,item.publishedAt,item.firstSeenAt,item.availableAt,item.referencePeriod,item.language,item.score,item.excerpt,item.url]),
 ]);
}

export function createResearchMiddleware(runner=runResearch) {
 const cache=new Map(),pending=new Map();
 return async (req,res) => {
  const headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
  const json=(status,data,extra={})=>{res.writeHead(status,{...headers,'Content-Type':'application/json; charset=utf-8',...extra});res.end(JSON.stringify(data));};
  if(req.method!=='GET')return json(405,{error:'Research supports GET requests only.'},{Allow:'GET'});
  let options;
  try {options=parseResearchRequest(new URL(req.url,'http://localhost'));}
  catch(error){return json(400,{error:error.message});}
  const key=JSON.stringify([options.theme,options.query,options.asOf]);
  try {
   const hit=cache.get(key);
   let data;
   if(hit && Date.now()-hit.time<15000)data=hit.data;
   else {
    if(!pending.has(key)) {
     if(pending.size>=2)return json(503,{error:'Research is busy. Please retry shortly.'},{'Retry-After':'5'});
     const task=Promise.resolve().then(()=>runner(options)).then(value=>{
      if(cache.size>=32)cache.delete(cache.keys().next().value);
      cache.set(key,{time:Date.now(),data:value});return value;
     }).finally(()=>pending.delete(key));
     pending.set(key,task);
    }
    data=await pending.get(key);
   }
   if(options.format==='csv'){
    res.writeHead(200,{...headers,'Content-Type':'text/csv; charset=utf-8','Content-Disposition':'attachment; filename="eventline-soybean-research.csv"'});
    return res.end(researchCsv(data));
   }
   return json(200,data);
  } catch {return json(503,{error:'Soybean research is unavailable. The server needs the RAG Python environment and a migrated, indexed database.'});}
 };
}

export const agroResearchMiddleware=createResearchMiddleware();
