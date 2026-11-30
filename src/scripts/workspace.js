'use strict';
// Curated fictional fixtures. These quotes are not fetched from an exchange.
const contracts = [
 {id:'BTC-TOUCH-100',title:'BTC touches above $100k',observation:'Any observation during 2027',source:"Referência X",yes:0.40,no:0.62},
 {id:'BTC-CLOSE-100',title:'BTC closes above $100k',observation:'2027-12-31 23:59 UTC',source:"Referência X",yes:0.57,no:0.45},
 {id:'BTC-CLOSE-120',title:'BTC closes above $120k',observation:'2027-12-31 23:59 UTC',source:"Referência X",yes:0.30,no:0.72},
 {id:'BTC-CLOSE-150',title:'BTC closes above $150k',observation:'2027-12-31 23:59 UTC',source:"Referência X",yes:0.33,no:0.69},
 {id:'BTC-JUN-100',title:'BTC touches above $100k by June',observation:'2027-01-01 through 2027-06-30',source:"Referência X",yes:0.31,no:0.71},
 {id:'BTC-DEC-100',title:'BTC touches above $100k by December',observation:'2027-01-01 through 2027-12-31',source:"Referência X",yes:0.48,no:0.54},
 {id:'BTC-X-110',title:'BTC closes above $110k on X',observation:'2027-12-31 23:59 UTC',source:"Referência X",yes:0.42,no:0.60},
 {id:'BTC-Y-110',title:'BTC closes above $110k on Y',observation:'2027-12-31 23:59 UTC',source:"Referência Y",yes:0.48,no:0.54}
];
const pairs = [
 {id:0,title:'Touch $100k / close $100k',subtitle:'Same reference · Same year',a:0,b:1,size:240,verified:true,ruleA:"YES if any Referência X observation in 2027 exceeds $100,000, including the December 31 close.",ruleB:"YES if Referência X at 23:59 UTC on December 31, 2027 exceeds $100,000.",reason:"B implies A. The closing observation is included in A’s window, and both use Referência X and a strict greater-than threshold."},
 {id:1,title:'Close $120k / close $150k',subtitle:'Nested thresholds · Same close',a:2,b:3,size:180,verified:true,ruleA:"YES if Referência X at 23:59 UTC on December 31, 2027 exceeds $120,000.",ruleB:"YES if Referência X at that same observation exceeds $150,000.",reason:'B implies A. Every price greater than $150,000 also exceeds $120,000 at the identical observation.'},
 {id:2,title:'Touch by June / by December',subtitle:'Nested windows · Same threshold',a:5,b:4,size:320,verified:true,ruleA:"YES if any Referência X observation from January 1 through December 31, 2027 exceeds $100,000.",ruleB:"YES if any Referência X observation from January 1 through June 30, 2027 exceeds $100,000.",reason:'B implies A. A includes every observation in B’s time window. This quote combination has no positive gross margin.'},
 {id:3,title:'Close $110k on X / on Y',subtitle:'Different price sources',a:6,b:7,size:0,verified:false,ruleA:"YES if Referência X closes above $110,000 on December 31, 2027.",ruleB:"YES if Referência Y closes above $110,000 on December 31, 2027.",reason:'Review required. Distinct price sources can close on opposite sides of the threshold. No logical implication has been established.'}
];
const money = value => new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(value);
const gap = pair => 1 - contracts[pair.a].yes - contracts[pair.b].no;
const cents = value => `${(value * 100).toFixed(1)}¢`;
function showEvidence(id){
 const pair = pairs[id];
 document.getElementById('evidence').innerHTML = `<div class="evidence-title"><strong>${pair.title}</strong><span>${pair.verified?'Verified example':'Needs review'}</span></div><p><strong>Rule A</strong> · ${pair.ruleA}</p><p><strong>Rule B</strong> · ${pair.ruleB}</p><p><strong>Reasoning</strong> · ${pair.reason}</p>`;
}
function renderPairs(){
 const filter = document.getElementById('filter').value;
 const visible = pairs.filter(pair => filter === 'all' || (filter === 'flagged' && pair.verified && gap(pair)>0) || (filter === 'review' && !pair.verified));
 document.getElementById('market-rows').innerHTML = visible.map(pair => `<tr><td><strong>${pair.title}</strong><span class="small">${pair.subtitle}</span></td><td>${pair.verified?'B implies A':'Unverified'}</td><td class="${pair.verified && gap(pair)>0?'positive':''}">${pair.verified?cents(gap(pair)):'—'}</td><td><button data-evidence="${pair.id}" aria-label="Inspect ${pair.title}">Inspect ↗</button></td></tr>`).join('');
 showEvidence(visible[0].id);
}
function changeView(name){
 for(const view of ['relationships','strategy','data']) document.getElementById(view).hidden = view !== name;
 document.querySelectorAll('[data-view]').forEach(button => {
  const active = button.dataset.view === name;
  button.classList.toggle('active',active);
  button.setAttribute('aria-pressed',String(active));
 });
}
function calculateScenario(pair,budget,fee,minimum,limit){
 const entry = contracts[pair.a].yes + contracts[pair.b].no + 2*fee;
 const margin = 1-entry;
 const qualifies = margin>0 && margin+1e-10>=minimum;
 const quantity = qualifies?Math.min(Math.floor((budget+1e-10)/entry),limit,pair.size):0;
 return {entry,margin,quantity,cost:quantity*entry,payout:quantity,profit:quantity*margin};
}
document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click',()=>changeView(button.dataset.view)));
document.getElementById('filter').addEventListener('change',renderPairs);
document.getElementById('market-rows').addEventListener('click',event => {const button=event.target.closest('[data-evidence]');if(button)showEvidence(Number(button.dataset.evidence));});
document.getElementById('pair').innerHTML = pairs.filter(pair=>pair.verified).map(pair=>`<option value="${pair.id}">${pair.title}</option>`).join('');
document.getElementById('strategy-form').addEventListener('submit',event=>{
 event.preventDefault();
 const pair = pairs[Number(document.getElementById('pair').value)];
 const budget = Number(document.getElementById('budget').value);
 const fee = Number(document.getElementById('fee').value)/100;
 const minimum = Number(document.getElementById('minimum').value)/100;
 const limit = Number(document.getElementById('limit').value);
 const result = calculateScenario(pair,budget,fee,minimum,limit);
 document.getElementById('scenario-result').innerHTML = `<div class="result"><h4>${result.quantity?'Scenario calculated':'No position meets these settings'}</h4><p>Comprar YES in ${contracts[pair.a].id} at ${cents(contracts[pair.a].yes)} and NO in ${contracts[pair.b].id} at ${cents(contracts[pair.b].no)}.</p><div class="result-values"><div><span class="small">Pairs</span><strong>${result.quantity}</strong></div><div><span class="small">Total entry + fees</span><strong>${money(result.cost)}</strong></div><div><span class="small">Minimum scenario profit</span><strong>${money(result.profit)}</strong></div></div><p>Net margin per pair ${cents(result.margin)} · Available paired size ${pair.size} · Minimum total payout ${money(result.payout)}.</p><p>Assumes both legs fill at the displayed asks, standard binary settlement, no cancellations, and no additional charges or cost of capital. Quotes and available size are fictional.</p></div>`;
});
document.getElementById('contract-rows').innerHTML = contracts.map(contract=>`<tr><td><strong>${contract.title}</strong><span class="small">${contract.id}</span></td><td>${contract.observation}</td><td>${contract.source}</td><td>${cents(contract.yes)}</td><td>${cents(contract.no)}</td></tr>`).join('');
document.getElementById('export').addEventListener('click',()=>{
 const columns=['id','title','observation','source','yes','no'];
 const escape=value=>'"'+String(value).replaceAll('"','""')+'"';
 const lines=[columns.join(','),...contracts.map(contract=>columns.map(key=>escape(contract[key])).join(',')+',"fictional_demo"')];
 lines[0]+=',dataset_type';
 const url=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8;'}));
 const link=document.createElement('a');link.href=url;link.download='eventline-demo-contracts.csv';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
renderPairs();
