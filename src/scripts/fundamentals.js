import { enableTableDownloads } from './market-csv.js';
const query = new URLSearchParams(location.search);
const views = ['dfp','itr','fre','events'];
const view = views.includes(query.get('view')) ? query.get('view') : 'dfp';
const content = document.querySelector('#cvm-content');
const message = document.querySelector('#cvm-status');
const text = value => String(value ?? '').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
const fold = value => String(value).normalize('NFD').replace(/\p{Diacritic}/gu,'').toLowerCase();
const number = new Intl.NumberFormat('en-US',{maximumFractionDigits:4});
const titles = {BPA:'Balance sheet · Assets',BPP:'Balance sheet · Liabilities and equity',DRE:'Income statement',DFC_MD:'Cash flow · Direct method',DFC_MI:'Cash flow · Indirect method'};
const official = url => /^https:\/\/(www\.)?rad\.cvm\.gov\.br\//i.test(url || '')
 ? '<a class="up" href="'+text(url)+'" target="_blank" rel="noopener noreferrer">Open filing ↗</a>' : '—';
async function read(file) {
 const response = await fetch('/cvm-companies/'+file+'.json');
 if (!response.ok) throw new Error('CVM snapshot unavailable.');
 return response.json();
}
function table(headers, rows) {
 return '<div class="table-wrap"><table><thead><tr>'+headers.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+
  rows.map(row=>'<tr>'+row.map(value=>'<td>'+value+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function renderFilings(filings) {
 if (!filings.length) return '<p class="note">No documents of this type in the imported archive.</p>';
 return filings.map(entry=>{
  const sections=Object.entries(entry.sections);
  const group = (scope,label)=>sections.filter(([key])=>key.endsWith('_'+scope)).map(([key,rows])=>
   `<details><summary>${label} · ${titles[key.split('_').slice(0,-1).join('_')]}</summary>${table(
    ['Account','Description','Amount','Currency','Scale','Period start','Period end'],
    rows.map(([code,name,value,currency,scale,from,to])=>[text(code),text(name),value!==''&&Number.isFinite(Number(value))?number.format(Number(value)):'—',text(currency),text(scale),text(from||'—'),text(to)])
   )}</details>`).join('');
  return `<section class="panel"><div class="panel-top"><div><h2>${entry.kind} · ${text(entry.date)}</h2><p>Filed ${text(entry.received)} · Version ${entry.version}</p></div>${official(entry.url)}</div>${group('con','Consolidated')}${group('ind','Individual')}</section>`;
 }).join('');
}
function renderEvents(events) {
 if (!events.length)return '<p class="note">No matching IPE disclosures in this archive.</p>';
 return table(['Filed',"Referência date",'Topic','Document','Subject',"Fonte"],events.map(
  ([filed,date,tags,category,type,species,subject,url])=>[text(filed),text(date),text(tags.join(' / ')),text([category,type,species].filter(Boolean).join(' · ')),text(subject||'—'),official(url)]
 ));
}
async function load() {
 message.textContent='Loading CVM archive…';
 const {companies,coverage}=await read('catalog');
 const code=query.get('company');
 const selected=companies.find(company=>company[0]===code);
 for(const link of document.querySelectorAll('[data-filing]')){
  const tab=link.dataset.filing;
  link.href='?'+new URLSearchParams({view:tab,...(selected?{company:code}:{})});
  if(tab===view)link.setAttribute('aria-current','page');
 }
 message.textContent=Object.entries(coverage).map(([type,year])=>type+' '+year).join(' · ')+' · CVM Open Data snapshots';
 content.innerHTML='<section class="panel"><div class="filters"><label>Company name, CNPJ or CVM code <input id="cvm-query" type="search"></label></div><div id="cvm-results"></div></section><div id="cvm-detail"></div><p><a class="up" href="https://dados.cvm.gov.br/dataset/?groups=companhias">CVM datasets ↗</a></p>';
 const input=document.querySelector('#cvm-query');
 const finder=document.querySelector('#cvm-results');
 const detail=document.querySelector('#cvm-detail');
 const draw=()=>{
  const term=fold(input.value.trim());
  if(!term&&selected){finder.innerHTML='';return;}
  const matches=companies.filter(row=>row.some(value=>fold(value).includes(term)));
  finder.innerHTML='<p class="note">'+matches.length+' issuers · showing up to 25. Search to narrow results.</p>'+table(['Company','CVM code','CNPJ'],matches.slice(0,25).map(([id,name,cnpj])=>[
   '<a class="up" href="?'+text(new URLSearchParams({view,company:id}))+'">'+text(name)+'</a>',text(id),text(cnpj)
  ]));
 };
 input.oninput=draw;
 draw();
 if(!selected)return;
 const data=await read(code);
 detail.innerHTML='<h2>'+text(selected[1])+'</h2><p class="muted">'+text(selected[2])+' · CVM '+text(code)+'</p>';
 if(view==='events'){
  detail.insertAdjacentHTML('beforeend','<p>Disclosures matched by title or subject. The list can include proposals, meeting notices and decisions. Check the filing for approved terms, amounts and ex-dates.</p><label>Event type <select id="cvm-event"><option value="">All</option><option>Dividends</option><option>JCP</option><option>Split</option><option>Reverse split</option></select></label><div id="cvm-event-data"></div>');
  const filter=detail.querySelector('#cvm-event');
  const redraw=()=>{detail.querySelector('#cvm-event-data').innerHTML=renderEvents(data.events.filter(row=>!filter.value||row[2].includes(filter.value)));};
  filter.onchange=redraw;
  redraw();
 }else{
  detail.insertAdjacentHTML('beforeend','<p class="muted">Selected statement accounts retain the reported currency, scale and reporting period. Full statements and reference forms are in the original filings.</p>'+renderFilings(data.filings.filter(entry=>entry.kind.toLowerCase()===view)));
 }
}
load().catch(error=>{message.textContent=error.message;});

enableTableDownloads(document.querySelector('#cvm-content'));
