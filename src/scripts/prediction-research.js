import { downloadCsv } from './market-csv.js';
import { synchronizeMarketRefresh } from './market-refresh.js';

const $ = id=>document.getElementById(id);
const tabs = [...document.querySelectorAll('.prediction-tabs a')];
const requested = new URLSearchParams(location.search).get('topic');
const topic = tabs.some(link=>link.getAttribute('href')==='?topic='+requested)?requested:'all';
tabs.find(link=>link.getAttribute('href')==='?topic='+topic)?.setAttribute('aria-current','page');
const percent = value=>Number.isFinite(value)?(value*100).toLocaleString('en-US',{maximumFractionDigits:2})+'%':'—';
const currency = value=>Number.isFinite(value)?new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(value):'—';
const safe = value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[char]);
const sourceLink = url=>/^https:\/\/polymarket\.com\//.test(url||'')?'<a class="up" href="'+safe(url)+'" target="_blank" rel="noopener noreferrer">View on Polymarket ↗</a>':'';
let markets=[], stamp='', sample=false, selected, chartVersion=0;
const filtered = () => {
 const q=$('pm-search').value.trim().toLowerCase();
 const order=$('pm-order').value;
 const score=row=>Number.isFinite(row[order])?(order==='change24h'?Math.abs(row[order]):row[order]):-Infinity;
 return markets.filter(row=>row.question.toLowerCase().includes(q)).sort((a,b)=>score(b)-score(a));
};

function draw(){
 const rows=filtered();
 $('pm-export').disabled=!rows.length;
 $('pm-results').innerHTML=rows.length?"<div class=\"table-wrap\"><table><thead><tr><th>Contract</th><th>Leading outcome</th><th>Variação em 24 h (pp)</th><th>Volume em 24 h</th><th>Liquidez</th><th>End date</th></tr></thead><tbody>"+
 rows.map(row=>{
  const leading=row.prices.reduce((best,value,i)=>Number.isFinite(value)&&(best<0||value>row.prices[best])?i:best,-1);
  return '<tr><td><button type="button" data-contract="'+safe(row.id)+'">'+safe(row.question)+'</button></td><td>'+
   (leading<0?'—':safe(row.outcomes[leading])+' '+percent(row.prices[leading]))+'</td><td>'+
   (Number.isFinite(row.change24h)?(row.change24h*100).toFixed(2):'—')+'</td><td>'+currency(row.volume24h)+'</td><td>'+
   currency(row.liquidity)+'</td><td>'+safe(row.endDate?.slice(0,10)||'—')+'</td></tr>';
 }).join('')+'</tbody></table></div>':'<p class="empty">'+(topic==='soybeans'?'No soybean contracts in the available results.':'No contracts match this view.')+'</p>';
}

async function chart(token){
 const current=++chartVersion;
 const output=$('pm-chart');
 if(!token){output.textContent='Historical series unavailable for this outcome.';return;}
 output.textContent='Loading seven-day history…';
 try {
  const r=await fetch('/api/research/prediction-history?token='+encodeURIComponent(token));
  if(!r.ok)throw new Error();
  const {history}=await r.json();
  if(current!==chartVersion)return;
  if(history.length<2||history.at(-1).t===history[0].t){output.textContent='Insufficient observations for a chart.';return;}
  const start=history[0].t, span=history.at(-1).t-start;
  const points=history.map(p=>[(45+680*(p.t-start)/span).toFixed(1),(180-150*p.p).toFixed(1)].join(',')).join(' ');
  output.innerHTML='<svg viewBox="0 0 745 195" width="100%" role="img" aria-label="Seven-day outcome price history from 0 to 100 percent"><g fill="#64748b" font-size="11"><text x="0" y="34">100%</text><text x="0" y="109">50%</text><text x="0" y="184">0%</text></g><path d="M45 30H725 M45 105H725 M45 180H725" stroke="#dbe4ec"/><polyline points="'+points+'" fill="none" stroke="#13765d" stroke-width="2"/></svg><p class="muted">'+new Date(start*1000).toISOString().slice(0,10)+' → '+new Date(history.at(-1).t*1000).toISOString().slice(0,10)+' · Polymarket CLOB</p><button type="button" id="pm-series">Download history CSV</button>';
  $('pm-series').onclick=()=>downloadCsv('polymarket-history', [['Token','Timestamp UTC','Price'],...history.map(p=>[token,new Date(p.t*1000).toISOString(),p.p])]);
 }catch{if(current===chartVersion)output.textContent='The Polymarket history feed is unavailable.';}
}

function inspect(row,{scroll=false}={}){
 selected=row.id;
 const labels=row.outcomes.map((label,i)=>safe(label)+' '+percent(row.prices[i])).join(' · ');
 const bothAsks=sample&&row.priceType==='Published asks'&&row.prices.length===2&&row.prices.every(Number.isFinite);
 const execution=bothAsks
  ? 'Combined asks: '+percent(row.prices[0]+row.prices[1])+'. The sum can exceed 100% because both prices are offers to buy.'
  : 'Quoted spread: '+(Number.isFinite(row.spread)?(row.spread*100).toFixed(2)+'¢':'unavailable')+'.';
 $('pm-detail').innerHTML='<div class="panel-top"><h2>'+safe(row.question)+'</h2>'+sourceLink(row.url)+'</div><div class="pm-details"><p><strong>'+labels+'</strong></p><p>'+safe(row.priceType)+" · Volume total: "+currency(row.volumeTotal)+' · '+safe(execution)+'</p><p class="muted">'+safe(row.updatedAt?'Provider update: '+row.updatedAt:sample?"Referência snapshot: "+stamp:'Retrieved: '+stamp)+'</p>'+
 '<h3>Resolution details</h3><p>'+safe(row.description||'See the original market for detailed resolution rules.')+'</p>'+
 (row.resolutionSource?'<p>Resolution source: '+safe(row.resolutionSource)+'</p>':'')+
 "<h3>Resultado price history</h3><label>Resultado <select id=\"pm-outcome\">"+row.outcomes.map((label,i)=>'<option value="'+i+'">'+safe(label)+'</option>').join('')+'</select></label><div id="pm-chart" role="status"></div></div>';
 $('pm-outcome').onchange=()=>chart(row.tokens?.[Number($('pm-outcome').value)]);
 void chart(row.tokens?.[0]);
 if(scroll)$('pm-detail').scrollIntoView({block:'nearest'});
}

async function load(){
 const refresh=$('pm-refresh');
 if(refresh.disabled)return;
 refresh.disabled=true;
 try{
  const r=await fetch('/api/research/predictions?topic='+encodeURIComponent(topic));
  if(!r.ok)throw new Error();
  const data=await r.json();
  markets=data.markets;stamp=data.fetchedAt;sample=false;
  $('pm-status').textContent=markets.length+' active contracts · Polymarket Gamma · Checked '+new Date(stamp).toLocaleString();
 }catch{
  if(!stamp || sample){
   try{
    const response=await fetch('/predictions/sample.json');
    if(!response.ok)throw new Error();
    const data=await response.json();
    sample=true;stamp=data.referenceDate;
    markets=data.markets.filter(row=>topic==='all'||row.category===topic);
    if($('pm-order').value==='volume24h')$('pm-order').value='volumeTotal';
   }catch{}
  }
  $('pm-status').textContent=sample
   ? "Polymarket API unavailable · Selected archived quotes and odds · Referência date "+stamp+(topic==='soybeans'?' · Soybean coverage could not be verified.':'')
   : stamp?'Feed unavailable · Last successful retrieval '+stamp:'Polymarket feed unavailable.';
 }finally{
  refresh.disabled=false;
  draw();
  const match=markets.find(row=>row.id===selected);
  if(match)inspect(match);
  else if(selected){chartVersion++;selected=undefined;$('pm-detail').innerHTML='<p class="note">This contract is outside the current results.</p>';}
 }
}
$('pm-search').oninput=draw;
$('pm-order').onchange=draw;
$('pm-refresh').onclick=load;
$('pm-results').onclick=event=>{
 const id=event.target.closest('[data-contract]')?.dataset.contract;
 const row=markets.find(row=>row.id===id);
 if(row)inspect(row,{scroll:true});
};
$('pm-export').onclick=()=>downloadCsv('polymarket-'+topic,[
 ['Contract','Topic',"Resultado",'Price','Price type',"Variação em 24 h (pp, first outcome)","Volume em 24 h","Volume total","Liquidez",'Spread','End date','Provider update','Retrieved or snapshot date','Archived','URL'],
 ...filtered().flatMap(row=>row.outcomes.map((label,i)=>[row.question,row.category,label,row.prices[i],row.priceType,i===0&&Number.isFinite(row.change24h)?row.change24h*100:null,row.volume24h,row.volumeTotal,row.liquidity,row.spread,row.endDate,row.updatedAt,stamp,sample,row.url])),
]);
synchronizeMarketRefresh(load);
void load();
