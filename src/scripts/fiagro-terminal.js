import { createPaperEngine } from '../lib/paper-engine.js';
import { downloadCsv } from './market-csv.js';

const el = id => document.getElementById(id);
const directory = JSON.parse(el('ft-directory').textContent);
const engine = createPaperEngine({
 symbols: directory.map(fund => fund.ticker),
 wholeUnits: true, currency: 'BRL', assetLabel: 'fund units',
});
const key = 'eventline-fiagro-paper-v1';
const form = el('ft-order');
const money = value => Number.isFinite(value)
 ? value.toLocaleString('en-US', { style: 'currency', currency: 'BRL' }) : '—';
const histories = new Map();
let dates = [], session, selected = directory.some(f => f.ticker === 'KNCA11') ? 'KNCA11' : directory[0].ticker;
let timer, busy = false, tab = 'positions', storageError = false;
const formatDate = date => date.slice(0,4)+'-'+date.slice(4,6)+'-'+date.slice(6,8);

function readSession() {
 const raw = localStorage.getItem(key);
 if (!raw) return { version: 1, date: dates[Math.min(30, dates.length-1)], account: engine.newAccount() };
 const saved = JSON.parse(raw);
 if (saved.version !== 1 || !dates.includes(saved.date)) throw new Error('Saved replay date is unavailable. Reset this account to continue.');
 engine.validateAccount(saved.account);
 return saved;
}
function bar(symbol, date = session.date) {
 return histories.get(symbol)?.find(row => row[0] === date);
}
function lastBar(symbol) {
 return histories.get(symbol)?.filter(row => row[0] <= session.date).at(-1);
}
function quotes(date, now) {
 return Object.fromEntries(directory.flatMap(fund => {
  const row = bar(fund.ticker, date);
  return row ? [[fund.ticker, { bid: row[4], ask: row[4], time: now }]] : [];
 }));
}
function message(text) { el('ft-message').textContent = text; }
function pause() { clearInterval(timer); timer = undefined; el('ft-play').textContent = "Reproduzir"; }

async function mutate(operation) {
 if (!navigator.locks) throw new Error('Use localhost or HTTPS with a browser supporting Web Locks to save trades.');
 if (busy) return;
 busy = true;
 try {
  await navigator.locks.request(key, () => {
   const current = readSession();
   const next = operation(current);
   localStorage.setItem(key, JSON.stringify(next));
   session = next;
   storageError = false;
  });
  render();
 } finally { busy = false; }
}
function table(headers, rows) {
 const table = document.createElement('table'), head = table.createTHead().insertRow();
 for (const value of headers) {
  const th = document.createElement('th'); th.textContent = value; head.append(th);
 }
 const body = table.createTBody();
 for (const values of rows) {
  const row = body.insertRow();
  for (const value of values) {
   const cell = row.insertCell();
   if (value instanceof Node) cell.append(value);
   else cell.textContent = String(value);
  }
 }
 if (!rows.length) {
  const cell = body.insertRow().insertCell();
  cell.colSpan = headers.length; cell.textContent = 'No activity yet. Place a paper order to get started.';
 }
 return table;
}
function renderLedger() {
 const account = session.account;
 let headers, rows;
 if (tab === 'positions') {
  headers = ['Fund','Units','Average cost','Mark','Unrealized P&L'];
  rows = Object.entries(account.positions).filter(([,p]) => p.quantity > 0).map(([symbol,p]) => {
   const mark = lastBar(symbol)?.[4];
   return [symbol,p.quantity,money(p.cost/p.quantity),money(mark),money(mark*p.quantity-p.cost)];
  });
 } else if (tab === 'orders') {
  headers = ['Fund',"Lado",'Units','Limit','Placed in replay','Action'];
  rows = account.orders.map(order => {
   const cancel = document.createElement('button'); cancel.textContent = 'Cancel';
   cancel.onclick = () => mutate(current => ({ ...current, account: engine.cancelOrder(current.account, order.id) })).catch(error => message(error.message));
   return [order.symbol,order.side,order.quantity,money(order.limit),formatDate(order.replayDate),cancel];
  });
 } else {
  headers = ['Fund',"Lado",'Units','Fill','Fee','Replay session'];
  rows = account.fills.slice(0,100).map(fill => [fill.symbol,fill.side,fill.quantity,money(fill.price),money(fill.fee),formatDate(fill.fillDate || fill.replayDate)]);
 }
 el('ft-ledger').replaceChildren(table(headers, rows));
}
function draw() {
 if (!session) return;
 const canvas = el('ft-chart'), width = canvas.clientWidth, height = 310;
 if (!width) return;
 const scale = devicePixelRatio || 1;
 canvas.width = width*scale; canvas.height = height*scale;
 const ctx = canvas.getContext('2d'); ctx.scale(scale,scale);
 const rows = histories.get(selected)?.filter(row => row[0] <= session.date).slice(-70) || [];
 if (!rows.length) {
  ctx.fillStyle='#64748b';ctx.font='13px system-ui';ctx.fillText('No price history at this replay date.',20,40);return;
 }
 const values = rows.map(row => row[4]), low = Math.min(...values), high = Math.max(...values);
 const pad = (high-low)*.15 || low*.02;
 const x = i => 12+i*(width-90)/Math.max(1,rows.length-1);
 const y = price => 18+(high+pad-price)/(high-low+2*pad)*255;
 ctx.font='11px system-ui';
 for (let i=0;i<5;i++) {
  const value = low-pad+(high-low+2*pad)*i/4;
  ctx.strokeStyle='#e7ede9';ctx.beginPath();ctx.moveTo(12,y(value));ctx.lineTo(width-75,y(value));ctx.stroke();
  ctx.fillStyle='#65796f';ctx.fillText(value.toFixed(2),width-68,y(value)+4);
 }
 ctx.strokeStyle='#167b59';ctx.lineWidth=2;ctx.beginPath();
 rows.forEach((row,i) => i ? ctx.lineTo(x(i),y(row[4])) : ctx.moveTo(x(i),y(row[4])));ctx.stroke();
 for (const fill of session.account.fills.filter(fill => fill.symbol === selected)) {
  const i = rows.findIndex(row => row[0] === (fill.fillDate || fill.replayDate));
  if (i < 0) continue;
  ctx.fillStyle=fill.side==='buy'?'#167b59':'#be4e4b';ctx.beginPath();ctx.arc(x(i),y(rows[i][4]),4,0,Math.PI*2);ctx.fill();
 }
 ctx.fillStyle='#65796f';ctx.fillText(formatDate(rows[0][0]),12,300);
 ctx.fillText(formatDate(rows.at(-1)[0]),Math.max(12,width-145),300);
}
function renderFunds() {
 const search = el('ft-search').value.trim().toLowerCase();
 const visible = directory.filter(fund => (fund.ticker+' '+fund.name).toLowerCase().includes(search));
 el('ft-funds').replaceChildren(...visible.map(fund => {
  const button = document.createElement('button');
  button.className = 'ft-fund'; button.setAttribute('aria-pressed', String(selected===fund.ticker));
  const text = document.createElement('span'), ticker = document.createElement('strong'), name = document.createElement('small'), price = document.createElement('b');
  ticker.textContent=fund.ticker;name.textContent=fund.name;price.textContent=money(lastBar(fund.ticker)?.[4]);
  text.append(ticker,name);button.append(text,price);
  button.onclick=()=>{selected=fund.ticker;message('');render();};
  return button;
 }));
 el('ft-count').textContent = String(visible.length);
 if (!visible.length) el('ft-funds').textContent='No matching fund.';
}
function estimate() {
 if (!session) return;
 const quantity=Number(form.elements.quantity.value), row=bar(selected);
 el('ft-notional').textContent=quantity>0&&row?money(quantity*row[4]):'—';
 const limit=form.elements.type.value==='limit';
 el('ft-limit-label').hidden=!limit;form.elements.limit.required=limit;
}
function render() {
 if (!session) return;
 el('ft-export').disabled=false;el('ft-reset').disabled=false;
 const account=session.account;
 let marketValue=0,cost=0;
 for (const [symbol,p] of Object.entries(account.positions)) {
  marketValue+=(lastBar(symbol)?.[4] || 0)*p.quantity;cost+=p.cost;
 }
 el('ft-account').replaceChildren(...[
  ['Account equity',money(account.cash+marketValue)],['Available BRL',money(engine.availableCash(account))],
  ['Unrealized P&L',money(marketValue-cost)],['Realized P&L',money(account.realized)],['Fees',money(account.fees)],
 ].map(([label,value])=>{const div=document.createElement('div'),span=document.createElement('span'),strong=document.createElement('strong');span.textContent=label;strong.textContent=value;div.append(span,strong);return div;}));
 const current=bar(selected), prior=lastBar(selected);
 el('ft-symbol').textContent=selected;
 el('ft-name').textContent=directory.find(f=>f.ticker===selected).name;
 el('ft-price').textContent=money(prior?.[4]);
 el('ft-chart-date').textContent=prior?'Last fund observation '+formatDate(prior[0]):'No observations';
 el('ft-date').textContent=formatDate(session.date)+' · '+(dates.indexOf(session.date)+1)+' / '+dates.length;
 el('ft-date').dataset.date=session.date;
 document.dispatchEvent(new CustomEvent('eventline:fiagro-date',{detail:{date:session.date}}));
 const end=session.date===dates.at(-1);
 el('ft-next').disabled=el('ft-play').disabled=storageError||end;
 el('ft-submit').disabled=storageError||!current;
 if (end) pause();
 el('ft-status').textContent=storageError?'Saved account could not be read. Reset the account to resume trading.':
  'B3 COTAHIST historical replay · '+directory.length+' funds · '+(current?'Trading at the selected historical close.':'No trade for this fund on this session. Advance or choose another fund.');
 renderFunds();renderLedger();draw();estimate();
}
async function advance() {
 await mutate(current => {
  const date=dates[dates.indexOf(current.date)+1];
  if (!date) return current;
  const now=Date.now();
  const account=engine.matchOrders(current.account,quotes(date,now),now);
  account.fills.filter(fill=>!fill.fillDate).forEach(fill=>{fill.fillDate=fill.replayDate===date?fill.replayDate:date;});
  return { ...current,date,account };
 });
}
form.onsubmit=async event=>{
 event.preventDefault();pause();
 try {
  await mutate(current=>{
   const now=Date.now(), available=quotes(current.date,now);
   const order={ id:crypto.randomUUID(),symbol:selected,side:form.elements.side.value,type:form.elements.type.value,quantity:Number(form.elements.quantity.value),limit:Number(form.elements.limit.value),replayDate:current.date };
   const account=engine.placeOrder(current.account,order,available[selected],now);
   account.fills.filter(fill=>!fill.fillDate).forEach(fill=>{fill.fillDate=current.date;});
   return {...current,account};
  });
  message('Paper order recorded.');
 }catch(error){message(error.message);}
};
el('ft-next').onclick=()=>advance().catch(error=>{pause();message(error.message);});
el('ft-play').onclick=()=>{
 if(timer){pause();return;}
 el('ft-play').textContent="Pausar";
 timer=setInterval(()=>advance().catch(error=>{pause();message(error.message);}),1500);
};
form.oninput=estimate;form.onchange=estimate;
el('ft-search').oninput=()=>{if(session)renderFunds();};
document.querySelectorAll('[data-ledger]').forEach(button=>{
 button.onclick=()=>{
  tab=button.dataset.ledger;
  document.querySelectorAll('[data-ledger]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
  if(session)renderLedger();
 };
});
el('ft-export').onclick=()=>{
 if(!session)return;
 downloadCsv('fiagro-paper-trades', [['Replay date','Ticker',"Lado",'Units','Price BRL','Fee BRL','Realized BRL'],...session.account.fills.map(f=>[formatDate(f.fillDate||f.replayDate),f.symbol,f.side,f.quantity,f.price,f.fee,f.realized])]);
};
el('ft-reset').onclick=()=>{pause();el('ft-reset-dialog').showModal();};
el('ft-reset-dialog').onclose=async()=>{
 if(el('ft-reset-dialog').returnValue!=='reset')return;
 try {
  if(!navigator.locks)throw new Error('Use localhost or HTTPS with Web Locks to save the account.');
  await navigator.locks.request(key,()=>{
   const next={version:1,date:dates[Math.min(30,dates.length-1)],account:engine.newAccount()};
   localStorage.setItem(key,JSON.stringify(next));session=next;storageError=false;
  });message('Account reset.');render();
 }catch(error){message(error.message);}
};
window.addEventListener('storage',event=>{
 if(event.key!==key||!dates.length)return;
 pause();
 try{session=readSession();storageError=false;render();}catch(error){storageError=true;render();message(error.message);}
});
window.addEventListener('pagehide',pause);
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();});
new ResizeObserver(draw).observe(el('ft-chart'));

async function load() {
 let cursor=0;
 await Promise.all(Array.from({length:4},async()=>{
  while(cursor<directory.length) {
   const fund=directory[cursor++];
   try{
    const response=await fetch('/b3-history/'+fund.ticker+'.json');
    if(!response.ok)throw new Error('History unavailable');
    const rows=await response.json();
    histories.set(fund.ticker,rows.filter(row=>/^\d{8}$/.test(row[0])&&Number.isFinite(row[4])&&row[4]>0).sort((a,b)=>a[0].localeCompare(b[0])));
   }catch{histories.set(fund.ticker,[]);}
  }
 }));
 dates=[...new Set([...histories.values()].flatMap(rows=>rows.map(row=>row[0])))].sort();
 if(!dates.length)throw new Error('Historical data unavailable. Reload to retry.');
 try{session=readSession();}catch(error){
  storageError=true;session={version:1,date:dates[30]||dates[0],account:engine.newAccount()};message(error.message);
 }
 render();
}
void load().catch(error=>{el('ft-status').textContent=error.message;});
