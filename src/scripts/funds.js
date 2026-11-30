import { synchronizeMarketRefresh } from './market-refresh.js';
import { enableTableDownloads, downloadCsv } from './market-csv.js';
const params = new URLSearchParams(location.search);
const view = ['fif','fidc','fip','credit'].includes(params.get('view')) ? params.get('view') : 'fif';
const content = document.querySelector('#fund-content');
const message = document.querySelector('#fund-status');
document.querySelector(`[data-fund-tab="${view}"]`).setAttribute('aria-current','page');
const esc = value => String(value ?? '—').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
const money = new Intl.NumberFormat('en-US',{style:'currency',currency:'BRL'});
const brl = value => Number.isFinite(value) ? money.format(value) : '—';
const unit = value => Number.isFinite(value) ? value.toLocaleString('en-US',{maximumFractionDigits:10}) : '—';
const fold = value => String(value ?? '').normalize('NFD').replace(/\p{Diacritic}/gu,'').toLowerCase();
const cnpj = key => key.replace(/^(..)(...)(...)(....)(..)$/, '$1.$2.$3/$4-$5');
async function read(path) {
 const response = await fetch(path);
 if (!response.ok) throw new Error('The source file could not be loaded.');
 return response.json();
}
function table(headers, rows, linkColumn = -1) {
 return '<div class="table-wrap"><table><thead><tr>'+headers.map(value=>'<th scope="col">'+esc(value)+'</th>').join('')+'</tr></thead><tbody>'+
  rows.map(row=>'<tr>'+row.map((value,index)=>'<td>'+(index===linkColumn
   ? '<a class="up" href="?view='+view+'&cnpj='+encodeURIComponent(row[0])+'">'+esc(value)+'</a>'
   : esc(value))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function pager(items, draw, host, exportAll) {
 let offset=0;
 function render() {
  draw(items.slice(offset, offset+30));
  host.innerHTML=`<span>${items.length?offset+1:0}–${Math.min(offset+30,items.length)} of ${items.length}</span><div><button data-export-all ${items.length?'':'disabled'}>Download all filtered CSV</button> <button ${offset===0?'disabled':''}>Previous</button> <button ${offset+30>=items.length?'disabled':''}>Next</button></div>`;
  const [download,previous,next]=host.querySelectorAll('button');
  download.onclick=()=>exportAll(items);
  previous.onclick=()=>{offset-=30;render();};
  next.onclick=()=>{offset+=30;render();};
 }
 render();
}
const cvmLinks='<p class="note"><a href="https://dados.cvm.gov.br/dataset/fi-cad">CVM registry ↗</a> · <a href="https://dados.cvm.gov.br/dataset/fi-doc-inf_diario">Daily reports ↗</a> · <a href="https://dados.cvm.gov.br/dataset/fi-doc-cda">Portfolio disclosures (CDA) ↗</a></p>';
async function funds() {
 message.textContent='Loading CVM registry…';
 const catalog=await read('/cvm-funds/catalog.json');
 const rows=catalog.filter(row=>view==='fif'?!['FIDC','FIP'].includes(row[2]):row[2]===view.toUpperCase());
 const key=params.get('cnpj');
 if (key) {
  const fund=rows.find(row=>row[0]===key);
  if(!fund) throw new Error('Fund class not found in this catalog.');
  const [id,name,category,state,nav,navDate,latest]=fund;
  message.textContent=category+' · '+cnpj(id)+' · '+state;
  const detail=await read('/cvm-funds/'+key.slice(0,2)+'.json').then(data=>data[key]).catch(()=>null);
  content.innerHTML=`<p><a class="up" href="?view=${view}">← Fund directory</a></p><h2>${esc(name)}</h2>
  <p>Net assets: ${brl(latest?latest[2]:nav)} · Referência date: ${esc(latest?latest[0]:navDate)}</p>
  <section class="panel"><div class="panel-top"><h2>Daily reports</h2></div>${detail?.daily.length
   ? table(['Date','NAV per share (BRL)','Net assets','Subscriptions','Redemptions'],[...detail.daily].reverse().map(row=>[row[0],unit(row[1]),...row.slice(2).map(brl)]))
   : '<p class="note">No class-level daily observations in the imported month. Registry net assets are shown when available.</p>'}</section>
  <section class="panel"><div class="panel-top"><h2>Portfolio allocation (CDA)</h2><span>${esc(detail?.portfolioDate)}</span></div>${detail?.allocation.length
   ? table(['Asset type','Reported market value'],detail.allocation.map(row=>[row[0],brl(row[1])]))
   : '<p class="note">No portfolio disclosure for this class in the imported CDA month.</p>'}</section>${cvmLinks}`;
  return;
 }
 message.textContent=rows.length.toLocaleString('en-US')+' classes · CVM registry · November 2026 daily reports · September 2026 CDA';
 content.innerHTML=`<section class="panel"><div class="filters"><label>Fund name or CNPJ <input type="search" id="fund-search"></label>
 ${view==='fif'?'<label>Fund category <select id="fund-category"><option value="">All categories</option></select></label>':''}</div>
 <div id="fund-table"></div><div class="table-foot" id="fund-pages"></div></section>${cvmLinks}`;
 const search=document.querySelector('#fund-search'), category=document.querySelector('#fund-category');
 if(category) for(const type of [...new Set(rows.map(row=>row[2]))].sort()) category.add(new Option(type,type));
 const render=()=>{
  const text=fold(search.value.trim()), digits=text.replace(/\D/g,'');
  const filtered=rows.filter(row=>(!category?.value||category.value===row[2])&&
   (!text||fold(row[1]).includes(text)||row[0].includes(text)||(digits&&/^[\d.\/-]+$/.test(text)&&row[0].includes(digits))));
  const headers=['CNPJ','Fund class','Category','Net assets (BRL)',"Referência date",'NAV per share (BRL)','Subscriptions (BRL)','Redemptions (BRL)'];
  const values=([id,name,type,,nav,date,daily])=>[id,name,type,daily?daily[2]:nav,daily?daily[0]:date,daily?.[1],daily?.[3],daily?.[4]];
  pager(filtered, visible=>{
   document.querySelector('#fund-table').innerHTML=table(headers,visible.map(record=>{
    const row=values(record);
    return [...row.slice(0,3),brl(row[3]),row[4],unit(row[5]),brl(row[6]),brl(row[7])];
   }),1);
  }, document.querySelector('#fund-pages'), all=>downloadCsv('eventline-cvm-'+view,[headers,...all.map(values)]));
 };
 search.oninput=render;
 if(category) category.onchange=render;
 render();
}

function priceRecords(data) {
 // Accept the original ANBIMA JSON response or the records array.
 const rows = Array.isArray(data) ? data : data.data ?? data.resultados;
 if (!Array.isArray(rows)) throw new Error('Select an ANBIMA secondary-market JSON response.');
 const valid = rows.filter(row=>row && typeof row.codigo_ativo==='string' && /^\d{4}-\d{2}-\d{2}/.test(row.data_referencia || ''));
 if (!valid.length) throw new Error('The file contains no dated ANBIMA price records.');
 return valid;
}
async function credit() {
 message.textContent='Loading SND debenture registry…';
 const snd=await read('/credit/snd.json');
 message.textContent='SND registry export · '+snd.date;
 content.innerHTML="<section class=\"panel\">\n <div class=\"panel-top\"><h2>Crédito privado</h2></div>\n <div class=\"filters\"><label>Instrument<select id=\"credit-type\"><option>Debentures</option><option>CRI</option><option>CRA</option></select></label>\n <label>Issuer, code or ISIN<input type=\"search\" id=\"credit-search\"></label>\n <label><input type=\"checkbox\" id=\"credit-incentive\"> Incentivized debentures only</label></div>\n <div class=\"filters\"><label>ANBIMA secondary-market JSON <input type=\"file\" id=\"credit-file\" accept=\".json,application/json\"></label><span id=\"credit-import-status\" role=\"status\">Import an authorized ANBIMA export to add reference prices.</span></div>\n <div id=\"credit-table\"></div><div class=\"table-foot\" id=\"credit-pages\"></div>\n <p class=\"note\"><a href=\"https://debentures.prd.anbima.com.br/exploreosnd/exploreosnd.asp\">SND issuance registry ↗</a> ·\n <a href=\"https://data.anbima.com.br/busca/debentures?view=precos\">Debenture pricing ↗</a> ·\n <a href=\"https://data.anbima.com.br/busca/certificado-de-recebiveis?view=precos\">CRI / CRA pricing ↗</a></p></section>";
 const type=document.querySelector('#credit-type'), search=document.querySelector('#credit-search');
 const incentive=document.querySelector('#credit-incentive'), picker=document.querySelector('#credit-file');
 const feedback=document.querySelector('#credit-import-status');
 const output=document.querySelector('#credit-table'), pages=document.querySelector('#credit-pages');
 const latest=new Map();
 const sourceState=new Map();
 let lastRowsSignature;
 const keyOf=row=>String(row.tipo_contrato || 'Debentures').trim().toUpperCase()+':'+row.codigo_ativo.trim().toUpperCase();
 function merge(rows){
  for(const row of rows){
   const key=keyOf(row);
   if(!latest.has(key)||latest.get(key).data_referencia<=row.data_referencia)latest.set(key,row);
  }
 }
 async function refreshCredit(){
  const kinds=['debentures','receivables'];
  await Promise.all(kinds.map(async kind=>{
   const label=kind==='receivables'?'CRI/CRA':'Debentures';
   try {
    const response=await fetch('/api/research/'+kind);
    if(!response.ok)throw new Error();
    const result=await response.json();
    if(!result.configured){sourceState.set(kind,label+': API access not configured');return;}
    const rows=result.rows.length?priceRecords(result.rows):[];
    merge(rows);
    const date=rows.reduce((day,row)=>row.data_referencia>day?row.data_referencia:day,'');
    sourceState.set(kind,label+': '+(date||'no records returned'));
   } catch {
    sourceState.set(kind,label+': API unavailable; verify feed access');
   }
  }));
  message.textContent='SND registry · '+snd.date+' · ANBIMA API · '+kinds.map(kind=>sourceState.get(kind)).join(' · ');
  const signature=JSON.stringify([...latest]);
  if(signature!==lastRowsSignature){lastRowsSignature=signature;render();}
 }
 function render() {
  const deb=type.value==='Debentures';
  incentive.disabled=!deb;
  const q=fold(search.value.trim());
  const entries=deb ? snd.rows.filter(row=>(!incentive.checked || row[6]==='S')&&fold(row.slice(0,3).join(' ')).includes(q))
   : [...latest.values()].filter(row=>String(row.tipo_contrato).trim().toUpperCase()===type.value&&
    fold([row.codigo_ativo,row.emissor,row.originador_credito,row.isin].join(' ')).includes(q));
  if (!entries.length) {
   output.innerHTML='<p class="note">'+(deb||latest.size?'No matching instruments.':'Import an ANBIMA CRI/CRA JSON response to view securities and prices here.')+'</p>';
   pages.replaceChildren();
   return;
  }
  const headers=deb?['Code','Issuer','ISIN','Maturity','Indexer','Status','Incentivized']:['Code','Issuer','Credit originator','Maturity','Indexer'];
  headers.push('Price date',"Comprar rate","Vender rate",'Indicative rate','Indicative PU (BRL)');
  const values=row=>{
   const quote=deb?latest.get('DEBENTURES:'+row[0]):row;
   const fields=deb?[...row.slice(0,6),row[6]==='S'?'Yes':row[6]==='N'?'No':null]:
    [row.codigo_ativo,row.emissor,row.originador_credito||row.originador,row.data_vencimento,row.tipo_remuneracao];
   return [...fields,quote?.data_referencia,quote?.taxa_compra,quote?.taxa_venda,quote?.taxa_indicativa,quote?.pu??quote?.vl_pu];
  };
  pager(entries, visible=>{
   output.innerHTML=table(headers,visible.map(row=>values(row).map(value=>typeof value==='number'?unit(value):value)));
  },pages,all=>downloadCsv('eventline-credit-'+type.value.toLowerCase(),[headers,...all.map(values)]));
 }
 picker.onchange=async()=>{
  const file=picker.files[0];
  if(!file)return;
  try {
   const rows=priceRecords(JSON.parse(await file.text()));
   merge(rows);
   feedback.textContent=rows.length+' ANBIMA records imported for this page session.';
   render();
  } catch(error) { feedback.textContent=error.message; }
  finally { picker.value=''; }
 };
 for(const element of [type,search,incentive])element.oninput=render;
 render();
 synchronizeMarketRefresh(refreshCredit);
 void refreshCredit();
}
(view==='credit'?credit():funds()).catch(error=>{message.textContent=error.message;});

enableTableDownloads(document.querySelector('#fund-content'));
