import { downloadCsv } from './market-csv.js';
import { synchronizeMarketRefresh } from './market-refresh.js';

const input=document.querySelector('#prediction-query');
const status=document.querySelector('#prediction-status');
const body=document.querySelector('#prediction-rows');
const refresh=document.querySelector('#prediction-refresh');
const csv=document.querySelector('#prediction-csv');
let markets=[];
let fetchedAt;
const filtered=()=>markets.filter(row=>String(row.question).toLowerCase().includes(input.value.trim().toLowerCase()));

function draw(){
 const rows=filtered();
 csv.disabled=!rows.length;
 body.replaceChildren(...rows.map(row=>{
  const tr=document.createElement('tr');
  const prices=row.outcomes.map((label,i)=>label+' '+(row.prices[i]==null?'—':row.prices[i].toFixed(3))).join(' · ');
  for(const value of [row.question,prices,row.volume24h??'—',row.endDate?.slice(0,10)??'—'])tr.insertCell().textContent=value;
  if(row.url){
   const link=document.createElement('a');
   link.href=row.url;
   link.textContent=row.question;
   tr.cells[0].replaceChildren(link);
  }
  return tr;
 }));
}

async function load(){
 if(refresh.disabled)return;
 refresh.disabled=true;
 try {
  const response=await fetch('/api/research/predictions');
  if(!response.ok)throw new Error();
  const result=await response.json();
  markets=result.markets;
  fetchedAt=result.fetchedAt;
  draw();
  status.textContent=markets.length+' markets · Retrieved '+new Date(fetchedAt).toLocaleString();
 } catch {
  status.textContent=fetchedAt?'Feed temporarily unavailable. Showing the last response from '+new Date(fetchedAt).toLocaleString():'Polymarket feed unavailable. Try refreshing.';
 } finally {refresh.disabled=false;}
}
input.oninput=draw;
refresh.onclick=load;
csv.onclick=()=>downloadCsv('eventline-polymarket',[
 ['Question',"Resultado",'Price',"Volume em 24 h",'End date',"Fonte updated",'Retrieved','URL'],
 ...filtered().flatMap(row=>row.outcomes.map((label,i)=>[row.question,label,row.prices[i],row.volume24h,row.endDate,row.updatedAt,fetchedAt,row.url])),
]);
synchronizeMarketRefresh(load);
void load();
