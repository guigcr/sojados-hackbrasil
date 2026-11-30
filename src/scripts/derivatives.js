import { synchronizeMarketRefresh } from './market-refresh.js';
import { enableTableDownloads, downloadCsv } from './market-csv.js';
const content = document.querySelector('#derivatives-content');
const pageStatus = document.querySelector('#derivatives-status');
const mode = new URLSearchParams(location.search).get('view') === 'options' ? 'options' : 'futures';
document.querySelector('#'+mode+'-tab').setAttribute('aria-current','page');
const escapeHtml = value => String(value ?? '—').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
const format = (value,digits=4) => Number.isFinite(value) ? value.toLocaleString('en-US',{maximumFractionDigits:digits}) : '—';
const iso = date => date.slice(0,4)+'-'+date.slice(4,6)+'-'+date.slice(6,8);
function table(headers,rows) {
 const row = (cells,tag) => '<tr>'+cells.map(cell=>'<'+tag+'>'+escapeHtml(cell)+'</'+tag+'>').join('')+'</tr>';
 return '<div class="table-wrap"><table><thead>'+row(headers,'th')+'</thead><tbody>'+rows.map(cells=>row(cells,'td')).join('')+'</tbody></table></div>';
}

const products = {DI1:'One-day interbank rate',IND:'Ibovespa',WIN:'Mini Ibovespa',DOL:'US dollar',WDO:'Mini US dollar',BGI:'Live cattle',CCM:"Milho",ICF:'Arabica coffee'};
function numeric(value) {
 let text=String(value??'').trim();
 if (!text) return null;
 if (text.includes(',')) text=text.replaceAll('.','').replace(',','.');
 const number=Number(text);
 return Number.isFinite(number)?number:null;
}
function parseFutures(text) {
 const lines=text.trim().split(/\r?\n/);
 const separator=lines[0].includes(';')?';':',';
 const split=line=>line.split(separator).map(cell=>cell.trim().replace(/^"|"$/g,''));
 const fields=split(lines.shift().replace(/^\uFEFF/,''));
 const index=Object.fromEntries(fields.map((field,i)=>[field,i]));
 if (!['TckrSymb','TradDt','AdjstdQt'].every(field=>Object.hasOwn(index,field))) {
  throw new Error('Select the extracted BVBG.187 CSV with TckrSymb, TradDt and AdjstdQt columns.');
 }
 return lines.flatMap(line=>{
  const cells=split(line);
  const field = key=>cells[index[key]];
  const symbol=field('TckrSymb') || '';
  if (!/^(DI1|IND|WIN|DOL|WDO|BGI|CCM|ICF)[FGHJKMNQUVXZ]\d{2}$/.test(symbol) || !/^\d{4}-\d{2}-\d{2}$/.test(field('TradDt') || '')) return [];
  return [{symbol,date:field('TradDt'),last:numeric(field('LastPric')),settlement:numeric(field('AdjstdQt')),
   rate:numeric(field('AdjstdQtTax')),previous:numeric(field('PrvsAdjstdQt')),openInterest:numeric(field('OpnIntrst'))}];
 });
}
function futures() {
 content.innerHTML=`<div class="panel-top"><h2>Futuros settlement</h2><label>Product <select id="future-product"><option value="">All products</option>${Object.entries(products).map(([code,name])=>`<option value="${code}">${code} · ${name}</option>`).join('')}</select></label></div>
 <div class="filters"><label>B3 daily bulletin <input type="file" id="future-file" accept=".csv,text/csv"></label></div>
 <p class="note">Download the BVBG.187 Simplified Derivativos Price Report from <a class="up" href="https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/boletins-diarios/pesquisa-por-pregao/pesquisa-por-pregao/" target="_blank" rel="noopener noreferrer">B3 ↗</a>, extract its CSV and select it here. The file stays in your browser.</p><div id="future-data"></div>`;
 const picker=document.querySelector('#future-file');
 const select=document.querySelector('#future-product');
 const output=document.querySelector('#future-data');
 let records=[];
 let manual=false;
 let fileUpdatedAt;
 const draw=()=>{
  const rows=records.filter(row=>!select.value||row.symbol.startsWith(select.value));
  output.innerHTML=rows.length?table(['Date','Contract','Product','Expiry month','Last','Settlement (native units)','Settlement rate (%)','Previous settlement','Open interest'],
   rows.map(row=>[row.date,row.symbol,products[row.symbol.slice(0,3)],'20'+row.symbol.slice(-2)+'-'+String('FGHJKMNQUVXZ'.indexOf(row.symbol.at(-3))+1).padStart(2,'0'),format(row.last),format(row.settlement),format(row.rate),format(row.previous),format(row.openInterest,0)])):'<p class="note">No matching contracts.</p>';
 };
 pageStatus.textContent='Checking configured futures source…';
 async function refreshFutures(){
  if(manual)return;
  try{
   const response=await fetch('/api/research/futures');
   if(!response.ok)throw new Error();
   const result=await response.json();
   if(manual)return;
   if(!result.configured){
    pageStatus.textContent='Automatic delivery is not configured. Import a B3 bulletin below.';
    return;
   }
   if(result.fileUpdatedAt===fileUpdatedAt)return;
   const next=parseFutures(result.csv);
   if(!next.length)throw new Error();
   const date=next.reduce((latest,row)=>row.date>latest?row.date:latest,'');
   records=next.filter(row=>row.date===date);
   fileUpdatedAt=result.fileUpdatedAt;
   draw();
   pageStatus.textContent='B3 settlement bulletin · Session '+date+' · Loaded automatically';
  }catch{
   if(!manual)pageStatus.textContent=records.length?'Automatic source unavailable. Showing the last imported bulletin.':'Automatic source unavailable. A bulletin can be imported below.';
  }
 }
 synchronizeMarketRefresh(refreshFutures);
 void refreshFutures();
 select.onchange=draw;
 picker.onchange=async()=>{
  const file=picker.files[0];
  if(!file)return;
  try{
   const next=parseFutures(await file.text());
   if(!next.length)throw new Error('No supported contracts were found.');
   manual=true;
   records=next;
   draw();
   pageStatus.textContent=records.length+' contract records from the imported B3 bulletin.';
  }catch(error){
   pageStatus.textContent=error.message;
  }
 };
}

const normalPdf=x=>Math.exp(-x*x/2)/Math.sqrt(2*Math.PI);
function normalCdf(x) {
 const z=Math.abs(x)/Math.sqrt(2), t=1/(1+0.3275911*z);
 const erf=1-(((((1.061405429*t-1.453152027)*t+1.421413741)*t-0.284496736)*t+0.254829592)*t)*Math.exp(-z*z);
 return (1+Math.sign(x)*erf)/2;
}
function model(spot,strike,time,r,sigma,side) {
 const root=Math.sqrt(time), discount=Math.exp(-r*time);
 const d1=(Math.log(spot/strike)+(r+sigma*sigma/2)*time)/(sigma*root), d2=d1-sigma*root;
 const density=normalPdf(d1);
 return {
  price:side*(spot*normalCdf(side*d1)-strike*discount*normalCdf(side*d2)),
  delta:side*normalCdf(side*d1),gamma:density/(spot*sigma*root),
  vega:spot*density*root/100,
  theta:(-spot*density*sigma/(2*root)-side*r*strike*discount*normalCdf(side*d2))/365,
  rho:side*strike*time*discount*normalCdf(side*d2)/100,
 };
}
function implied(spot,strike,time,r,premium,side) {
 if (!(spot>0&&strike>0&&time>0&&premium>0&&Number.isFinite(r))) return null;
 let low=0.00001, high=5;
 const at=sigma=>model(spot,strike,time,r,sigma,side);
 if(premium<=at(low).price||premium>=at(high).price)return null;
 for(let i=0;i<45;i++){
  const mid=(low+high)/2;
  if(at(mid).price<premium)low=mid;else high=mid;
 }
 return {iv:(low+high)/2*100,...at((low+high)/2)};
}
async function options() {
 pageStatus.textContent='Loading B3 option trades…';
 const response=await fetch('/derivatives/options.json');
 if(!response.ok)throw new Error('B3 options snapshot unavailable.');
 const {date,rows}=await response.json();
 pageStatus.textContent='B3 COTAHIST · Session '+iso(date)+' · Last traded premiums';
 content.innerHTML="<div class=\"panel-top\"><h2>Opções chain</h2></div>\n <div class=\"filters\"><label>Underlying or option <input type=\"search\" id=\"option-search\" value=\"PETR4\"></label>\n <label>Type <select id=\"option-side\"><option value=\"\">Calls & puts</option><option>Call</option><option>Put</option></select></label>\n <label>Expiry <select id=\"option-expiry\"><option value=\"\">All expiries</option></select></label>\n <label>Annual model rate (%) <input id=\"option-rate\" type=\"number\" step=\"0.1\" placeholder=\"Enter rate\"></label></div>\n <p class=\"note\">Black–Scholes estimates use same-session spot closes, calendar days / 365, continuous compounding and zero dividends. American exercise and dividend effects are omitted. Vega and rho are per percentage point. Theta is per calendar day. A dash indicates missing inputs or a premium outside model bounds.</p>\n <div id=\"option-data\"></div><div class=\"table-foot\"><span id=\"option-count\"></span><button id=\"option-export\">Download all filtered CSV</button><button id=\"option-prev\">Previous</button><button id=\"option-next\">Next</button></div>";
 const search=document.querySelector('#option-search'), side=document.querySelector('#option-side');
 const expiry=document.querySelector('#option-expiry'), annualRate=document.querySelector('#option-rate');
 const previous=document.querySelector('#option-prev'), next=document.querySelector('#option-next');
 let offset=0;
 const matches=()=>{
  const q=search.value.trim().toUpperCase();
  return rows.filter(row=>(row[0].includes(q)||row[6]?.[0].includes(q))&&(!side.value||row[1]===side.value));
 };
 const draw=()=>{
  const pool=matches(), selected=expiry.value;
  expiry.replaceChildren(new Option('All expiries',''),...[...new Set(pool.map(row=>row[2]))].sort().map(day=>new Option(iso(day),day)));
  if([...expiry.options].some(item=>item.value===selected))expiry.value=selected;
  const filtered=pool.filter(row=>!expiry.value||row[2]===expiry.value);
  const shown=filtered.slice(offset,offset+40);
  const r=annualRate.value===''?NaN:Number(annualRate.value)/100;
  const headers=['Option','Underlying','Type','Expiry','Strike','Last','Trades','IV %','Delta','Gamma','Vega','Theta','Rho'];
  const values=([symbol,type,day,strike,premium,trades,spot,currency])=>{
   const time=(Date.parse(iso(day))-Date.parse(iso(date)))/(365*86400000);
   const metrics=currency==='R$'&&spot?implied(spot[1],strike,time,r,premium,type==='Call'?1:-1):null;
   return [symbol,spot?.[0]||symbol.slice(0,4),type,iso(day),strike,premium,trades,...['iv','delta','gamma','vega','theta','rho'].map(key=>metrics?.[key])];
  };
  const output=document.querySelector('#option-data');
  output.innerHTML=shown.length?table(headers,shown.map(row=>values(row).map(value=>typeof value==='number'?format(value):value))):'<p class="note">No matching options.</p>';
  const exporter=document.querySelector('#option-export');
  exporter.disabled=!filtered.length;
  exporter.onclick=()=>downloadCsv('eventline-b3-options-'+iso(date),[
   ['Session',...headers,"Modelo rate (%)"],...filtered.map(row=>[iso(date),...values(row),Number.isFinite(r)?r*100:null]),
  ]);
  document.querySelector('#option-count').textContent=filtered.length?offset+1+'–'+(offset+shown.length)+' of '+filtered.length:'0 options';
  previous.disabled=!offset;next.disabled=offset+40>=filtered.length;
 };
 for(const control of [search,side,expiry,annualRate])control.oninput=()=>{offset=0;draw();};
 previous.onclick=()=>{offset=Math.max(0,offset-40);draw();};
 next.onclick=()=>{offset+=40;draw();};
 draw();
}
if(mode==='futures')futures();
else options().catch(error=>{pageStatus.textContent=error.message;});

enableTableDownloads(document.querySelector('#derivatives-content'));
