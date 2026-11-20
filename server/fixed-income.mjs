import { readFile } from 'node:fs/promises';

const sources = {
 treasury: 'https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv',
 curves: 'https://www.anbima.com.br/informacoes/curvas-intradiarias/CIntra.asp',
};
const iso = date => date.split('/').reverse().join('-');
const decimal = value => value?.trim() && Number.isFinite(Number(value.replace(',','.'))) ? Number(value.replace(',','.')) : null;
const codes = {
 'Tesouro Selic':'LFT', 'Tesouro Prefixado':'LTN', 'Tesouro Prefixado com Juros Semestrais':'NTN-F',
 'Tesouro IPCA+':'NTN-B Principal', 'Tesouro IPCA+ com Juros Semestrais':'NTN-B',
};
export function treasury(text) {
 let asOf = '';
 let rows = [];
 for (const line of text.split(/\r?\n/).slice(1)) {
  const [name,maturity,date,buyRate,sellRate,buyPrice,sellPrice] = line.split(';').map(value=>value.trim());
  if (!/^\d{2}\/\d{2}\/\d{4}$/.test(date || '')) continue;
  const day = iso(date);
  if (day < asOf) continue;
  if (day > asOf) { asOf = day; rows = []; }
  if (!codes[name] || !maturity) continue;
  rows.push({name,code:codes[name],maturity:iso(maturity),buyRate:decimal(buyRate),sellRate:decimal(sellRate),buyPrice:decimal(buyPrice),sellPrice:decimal(sellPrice)});
 }
 if (!rows.length) throw new Error('Invalid Treasury data');
 return { asOf, rows:rows.sort((a,b)=>a.name.localeCompare(b.name)||a.maturity.localeCompare(b.maturity)) };
}

export function curves(html) {
 return ['PREFIXADOS','IPCA'].map((label,index)=>{
  const table = [...html.matchAll(/<table\b[^>]*>([\s\S]*?)<\/table>/gi)].find(([,body])=>body.includes('ETTJ '+label))?.[1];
  const date = table?.match(/\d{2}\/\d{2}\/\d{4}/)?.[0];
  const rows = [...(table || '').matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)].flatMap(([,row])=>{
   const values = [...row.matchAll(/<td\b[^>]*>([^<]*)<\/td>/gi)].map(([,value])=>decimal(value.trim()));
   return values.length===3 && values.every(Number.isFinite) ? [{days:values[0],previous:values[1],rate:values[2]}] : [];
  });
  if (!date || !rows.length) throw new Error('Invalid ANBIMA curve');
  return {name:index===0?'Nominal fixed-rate':'IPCA real yield',asOf:iso(date),rows};
 });
}
const parsers = { treasury, curves };
const cache = new Map();
const pending = new Map();
async function load(kind) {
 const existing = cache.get(kind);
 if (existing && Date.now()-existing.time<900000) return existing.data;
 if (pending.has(kind)) return pending.get(kind);
 const task = (async ()=>{
  try {
   const response = await fetch(sources[kind],{signal:AbortSignal.timeout(25000)});
   if (!response.ok) throw new Error('Source unavailable');
   const data = parsers[kind](await response.text());
   cache.set(kind,{time:Date.now(),data});
   return data;
  } catch {
   return existing?.data || JSON.parse(await readFile(new URL('../public/fixed-income/'+kind+'.json',import.meta.url),'utf8'));
  }
 })();
 pending.set(kind,task);
 try { return await task; } finally { pending.delete(kind); }
}
export async function fixedIncomeMiddleware(req,res,kind) {
 const send = (status,data)=>{
  res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});
  res.end(JSON.stringify(data));
 };
 if(req.method!=='GET') return send(405,{error:'Method not allowed'});
 if(!Object.hasOwn(sources,kind)) return send(404,{error:'Unknown series'});
 try { send(200,await load(kind)); } catch { send(502,{error:'Data unavailable'}); }
}
