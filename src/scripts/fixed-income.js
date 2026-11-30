import { synchronizeMarketRefresh } from './market-refresh.js';
import { enableTableDownloads } from './market-csv.js';
const view = new URLSearchParams(location.search).get('view') === 'curves' ? 'curves' : 'treasury';
const content = document.querySelector('#fi-content');
const message = document.querySelector('#fi-status');
document.querySelector(`[data-view="${view}"]`).setAttribute('aria-current','page');
const escapeHtml = value => String(value ?? '—').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
const rate = (value,digits=2) => Number.isFinite(value) ? value.toFixed(digits)+'%' : '—';
const brl = new Intl.NumberFormat('en-US',{style:'currency',currency:'BRL'});
function table(headers,rows) {
 return '<div class="table-wrap"><table><thead><tr>'+headers.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+
  rows.map(row=>'<tr>'+row.map(value=>'<td>'+escapeHtml(value)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}

function renderTreasury({asOf,rows}) {
 message.textContent="Fonte date: "+asOf+' · Daily morning reference · Tesouro Transparente';
 content.innerHTML="<section class=\"panel\"><div class=\"panel-top\"><h2>Tesouro Direto</h2><label>Bond type <select id=\"bond-family\"><option value=\"\">All types</option></select></label></div><div id=\"bond-table\"></div></section><p class=\"muted\">Selic rates show the spread above Selic. IPCA+ rates show the real yield above inflation. Unit prices are in BRL.</p><p><a class=\"up\" href=\"https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto\">Official Treasury dataset ↗</a></p>";
 const filter = document.querySelector('#bond-family');
 for (const code of new Set(rows.map(row=>row.code))) filter.add(new Option(code,code));
 const draw = ()=>{
  const money = value => Number.isFinite(value) ? brl.format(value) : '—';
  document.querySelector('#bond-table').innerHTML=table(
   ['Bond','Code','Maturity',"Comprar rate","Vender rate","Comprar PU","Vender PU"],
   rows.filter(row=>!filter.value||row.code===filter.value).map(row=>[row.name,row.code,row.maturity,rate(row.buyRate),rate(row.sellRate),money(row.buyPrice),money(row.sellPrice)])
  );
 };
 filter.onchange=draw;
 draw();
}
function chart(rows) {
 const maxDay=Math.max(...rows.map(row=>row.days));
 const low=Math.min(...rows.flatMap(row=>[row.rate,row.previous]));
 const high=Math.max(...rows.flatMap(row=>[row.rate,row.previous]));
 const span=Math.max(high-low,.01);
 const path = key=>rows.map(row=>[55+row.days/maxDay*640,152-(row[key]-low)/span*125].map(value=>value.toFixed(2)).join(',')).join(' ');
 const ticks=[high,(high+low)/2,low].map((value,index)=>{
  const y=27+index*62.5;
  return `<line x1="55" x2="695" y1="${y}" y2="${y}" stroke="#e4e9ef"/><text x="6" y="${y+4}">${rate(value)}</text>`;
 }).join('');
 return `<svg viewBox="0 0 720 190" width="100%" role="img" aria-label="Yield by business days, intraday and previous close"><g fill="#64748b" font-size="11">${ticks}<text x="55" y="174">0</text><text text-anchor="end" x="695" y="174">${maxDay} business days</text></g><polyline points="${path('previous')}" fill="none" stroke="#64748b" stroke-dasharray="5 4" stroke-width="2"/><polyline points="${path('rate')}" fill="none" stroke="#13765d" stroke-width="2.5"/></svg>`;
}
function renderCurves(series) {
 message.textContent='ANBIMA Data · 12:30 p.m. Brazil time · Annualized rates, 252 business-day basis';
 content.innerHTML=series.map(curve=>`<section class="panel"><div class="panel-top"><h2>${escapeHtml(curve.name)}</h2><span class="badge">${escapeHtml(curve.asOf)}</span></div>${chart(curve.rows)}<p class="note">Solid: 12:30 p.m. update · Dashed: previous close</p><details><summary style="padding: 12px">View all maturities</summary>${table(['Business days','12:30 p.m.','Previous close','Change (bps)'],curve.rows.map(row=>[row.days,rate(row.rate,4),rate(row.previous,4),((row.rate-row.previous)*100).toFixed(2)]))}</details></section>`).join('')+
 '<p><a class="up" href="https://www.anbima.com.br/informacoes/curvas-intradiarias/CIntra.asp">Official ANBIMA curves ↗</a></p>';
}
let rendered;
let refreshing = false;
const check = document.createElement('span');
check.className='muted';
message.after(check);
async function load() {
 let data;
 try {
  const response=await fetch('/api/fixed-income/'+view);
  if(!response.ok) throw new Error('Live source unavailable');
  data=await response.json();
 } catch {
  const response=await fetch('/fixed-income/'+view+'.json');
  if(!response.ok) throw new Error("Referência snapshot unavailable");
  data=await response.json();
 }
 const snapshot = JSON.stringify(data);
 if(rendered===snapshot)return;
 const selected=document.querySelector('#bond-family')?.value;
 if(view==='curves') renderCurves(data);
 else {
  renderTreasury(data);
  const filter=document.querySelector('#bond-family');
  if(selected && [...filter.options].some(option=>option.value===selected)){filter.value=selected;filter.onchange();}
 }
 rendered=snapshot;
}
async function refresh() {
 if(refreshing)return;
 refreshing=true;
 try {
  await load();
  check.textContent='Last check: '+new Date().toLocaleTimeString()+' · Publication dates are shown above.';
 } catch {
  check.textContent="Referência data unavailable. Retrying on the next refresh.";
 } finally { refreshing=false; }
}
synchronizeMarketRefresh(refresh);
void refresh();

enableTableDownloads(document.querySelector('#fi-content'));
