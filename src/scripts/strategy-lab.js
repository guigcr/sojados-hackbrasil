import { downloadCsv } from './market-csv.js';

const el = id => document.getElementById(id);
const form = el('strategy-form');
const market = form.elements.namedItem('symbol');
const mode = form.elements.namedItem('mode');
const run = el('strategy-run');
const status = el('strategy-status');
const seek = el('lab-seek');
const play = el('lab-play');
const liveButton = el('lab-live-chart');
let snapshot, report, index=0, timer, socket, reconnect, attempt=0, lastTick=0;
let requestVersion=0, busy=false, enabled=false;
let liveChart=false, liveFrame, lastSample=0;
const ticks=[];
const pct = value => (value*100).toFixed(2)+'%';
const money = (value,currency='USD') => new Intl.NumberFormat('en-US',{style:'currency',currency}).format(value);
const timeLabel = value => value.includes('T') ? value.slice(0,16).replace('T',' ')+' UTC' : value;

function draw(canvas, points, candles=false, fills=[], currency=snapshot?.currency||'USD') {
 const {width,height}=canvas.getBoundingClientRect();
 if(!width||!height)return;
 const scale=window.devicePixelRatio||1;
 canvas.width=Math.round(width*scale);
 canvas.height=Math.round(height*scale);
 const ctx=canvas.getContext('2d');
 ctx.scale(scale,scale);
 if(!points.length){
  ctx.fillStyle='#566b62';ctx.font='13px system-ui';
  ctx.fillText(liveChart?'Waiting for Coinbase trades…':'Waiting for historical candles…',14,26);
  return;
 }
 const left=10, right=width-80, top=16, bottom=height-26;
 if(right<=left||bottom<=top)return;
 const values=points.flatMap(row=>candles?[row.low,row.high]:[row.value]);
 const minimum=Math.min(...values);
 const span=Math.max(...values)-minimum||Math.max(minimum*.002,1);
 const low=minimum-span*.08, high=minimum+span*1.08;
 const slot=(right-left)/points.length;
 const x=i=>left+slot*(i+.5);
 const y=value=>top+(bottom-top)*(high-value)/(high-low);
 ctx.font='11px system-ui';
 for(let i=0;i<=4;i++){
  const line=top+(bottom-top)*i/4;
  ctx.strokeStyle='#e5ebe7';ctx.beginPath();ctx.moveTo(left,line);ctx.lineTo(right,line);ctx.stroke();
  ctx.fillStyle='#566b62';ctx.fillText(money(high-(high-low)*i/4,currency),right+5,line+4);
 }
 const byDate=new Map(fills.map(fill=>[fill.date,fill]));
 if(candles){
  points.forEach((bar,i)=>{
   const center=x(i);
   ctx.fillStyle=ctx.strokeStyle=bar.close>=bar.open?'#087857':'#b34246';
   ctx.beginPath();ctx.moveTo(center,y(bar.high));ctx.lineTo(center,y(bar.low));ctx.stroke();
   const size=Math.min(9,Math.max(1,slot*.62));
   ctx.fillRect(center-size/2,Math.min(y(bar.open),y(bar.close)),size,Math.max(1,Math.abs(y(bar.open)-y(bar.close))));
   const fill=byDate.get(bar.date);
   if(fill){
    const buy=fill.side==="Comprar", marker=y(fill.price)+(buy?10:-8);
    ctx.fillStyle=buy?'#046649':'#a73137';
    ctx.beginPath();ctx.moveTo(center,marker+(buy?-5:5));ctx.lineTo(center-5,marker+(buy?4:-4));ctx.lineTo(center+5,marker+(buy?4:-4));ctx.closePath();ctx.fill();
   }
  });
 }else{
  ctx.strokeStyle='#087857';ctx.lineWidth=2;ctx.beginPath();
  points.forEach((row,i)=>i?ctx.lineTo(x(i),y(row.value)):ctx.moveTo(x(i),y(row.value)));
  ctx.stroke();
  if(points.length===1){ctx.fillStyle='#087857';ctx.fillRect(x(0)-2,y(points[0].value)-2,4,4);}
 }
 ctx.fillStyle='#566b62';
 ctx.fillText(timeLabel(points[0].date),left,height-6);
 if(points.length>1&&width>340){
  const last=timeLabel(points.at(-1).date);
  ctx.fillText(last,Math.max(left,right-ctx.measureText(last).width),height-6);
 }
}

function update(){
 if(liveChart){
  draw(el('lab-price'),ticks,false,[],'USD');
  return;
 }
 const bars=snapshot?.bars||[];
 const end=bars.length?Math.min(index,bars.length-1):0;
 const visible=bars.slice(Math.max(0,end-79),end+1);
 const bar=bars[end];
 const fills=report&&bar?report.trades.filter(fill=>fill.date<=bar.date):[];
 draw(el('lab-price'),visible,true,fills);
 el('lab-candle').textContent=bar?timeLabel(bar.date)+' · Close '+money(bar.close,snapshot.currency):'';
 if(!report)return;
 const equity=report.equity.slice(0,end+1);
 const value=equity.at(-1)?.value??report.initial;
 let peak=report.initial, drawdown=0;
 for(const point of equity){peak=Math.max(peak,point.value);drawdown=Math.max(drawdown,1-point.value/peak);}
 el('lab-metrics').innerHTML=[
  ['Equity',money(value,report.currency)],['Return',pct(value/report.initial-1)],
  ['Max drawdown',pct(drawdown)],['Fills',fills.length],
 ].map(([label,number])=>'<div><span>'+label+'</span><strong>'+number+'</strong></div>').join('');
 draw(el('lab-equity'),equity);
 el('lab-fills').replaceChildren(...fills.slice(-20).reverse().map(fill=>{
  const row=document.createElement('tr');
  for(const value of [timeLabel(fill.date),fill.side,money(fill.price,report.currency),fill.quantity.toFixed(4),money(fill.fee,report.currency)])row.insertCell().textContent=value;
  return row;
 }));
}

function pause(){
 clearTimeout(timer);timer=undefined;play.textContent="Reproduzir";
}
function showLive(active){
 pause();
 liveChart=active;
 liveButton.setAttribute('aria-pressed',String(active));
 liveButton.textContent=active?'Back to candles':'Live BTC';
 el('lab-price').setAttribute('aria-label',active?'Bitcoin live trade prices':'Price candles with buy and sell markers');
 play.disabled=seek.disabled=el('lab-step').disabled=el('lab-speed').disabled=active||!report;
 if(active){
  el('lab-source').textContent='Coinbase · recent BTC-USD trades';
  el('lab-candle').textContent='';
  el('lab-mode').textContent='Live price chart';
  update();
 }else{
  el('lab-source').textContent=snapshot?.source||'Loading historical candles…';
  if(report)move(index);
  else{el('lab-mode').textContent='Historical price chart';update();}
 }
}
liveButton.onclick=()=>showLive(!liveChart);
function move(to){
 index=Math.min(snapshot.bars.length-1,Math.max(0,to));
 seek.value=String(index);
 el('lab-mode').textContent='Replay · '+(index+1)+' / '+snapshot.bars.length;
 update();
}
function toggle(){
 if(timer){pause();return;}
 if(index===snapshot.bars.length-1)move(0);
 play.textContent="Pausar";
 const tick=()=>{
  move(index+1);
  if(index===snapshot.bars.length-1){pause();return;}
  timer=setTimeout(tick,250/Number(el('lab-speed').value));
 };
 timer=setTimeout(tick,250/Number(el('lab-speed').value));
}
play.onclick=toggle;
el('lab-step').onclick=()=>{pause();if(report)move(index+1);};
seek.oninput=()=>{pause();if(report)move(Number(seek.value));};
new ResizeObserver(update).observe(el('lab-price'));

function disconnect(){
 clearTimeout(reconnect);
 const previous=socket;socket=undefined;previous?.close();
}
function liveStatus(text,live=false){
 el('lab-feed').textContent=text;
 el('lab-feed').dataset.live=String(live);
}
function connect(){
 disconnect();
 if(market.value!=='BTC-USD')return;
 liveStatus("Conectando to Coinbase…");
 const ws=new WebSocket('wss://ws-feed.exchange.coinbase.com');
 socket=ws;
 const deadline=setTimeout(()=>ws.close(),10000);
 ws.onopen=()=>ws.send(JSON.stringify({type:'subscribe',product_ids:['BTC-USD'],channels:['ticker']}));
 ws.onmessage=event=>{
  if(socket!==ws)return;
  let tick;
  try{tick=JSON.parse(event.data);}catch{return;}
  if(tick.type==='error'){ws.close();return;}
  const price=Number(tick.price), stamp=Date.parse(tick.time);
  if(tick.type!=='ticker'||tick.product_id!=='BTC-USD'||!Number.isFinite(price)||price<=0||!Number.isFinite(stamp)||stamp<lastTick)return;
  clearTimeout(deadline);
  attempt=0;lastTick=stamp;
  if(stamp-lastSample>=500){
   lastSample=stamp;
   ticks.push({date:new Date(stamp).toISOString(),value:price});
   if(ticks.length>120)ticks.shift();
   if(liveChart&&!liveFrame)liveFrame=requestAnimationFrame(()=>{liveFrame=undefined;update();});
  }
  el('lab-quote').textContent=money(price);
  liveStatus('Coinbase · last trade '+new Date(stamp).toISOString().slice(11,19)+' UTC',Date.now()-stamp<15000);
 };
 ws.onerror=()=>ws.close();
 ws.onclose=()=>{
  clearTimeout(deadline);
  if(socket!==ws)return;
  liveStatus('Coinbase feed disconnected · retrying');
  reconnect=setTimeout(connect,Math.min(30000,2000*2**Math.min(attempt++,4)));
 };
}
setInterval(()=>{
 if(market.value==='BTC-USD'&&lastTick&&Date.now()-lastTick>15000&&el('lab-feed').dataset.live==='true'){
  liveStatus('Coinbase · last quote is stale');
 }
},5000);
window.addEventListener('pagehide',disconnect);
window.addEventListener('pageshow',event=>{if(event.persisted&&market.value==='BTC-USD')connect();});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&market.value==='BTC-USD'&&!socket)connect();});

async function json(url,options){
 const response=await fetch(url,options);
 const data=await response.json();
 if(!response.ok)throw new Error(data.error||'Backtest unavailable.');
 return data;
}
function updateForm(){
 const upload=mode.value==='upload';
 el('lab-upload').hidden=!upload;
 run.disabled=busy||(upload&&!enabled);
 if(!busy)status.textContent=upload?(enabled?'Choose a strategy file.':'Upload requires the local Docker runner. See setup below.'):'The built-in strategy runs without Docker.';
}
async function preview(){
 const version=++requestVersion, symbol=market.value;
 pause();report=undefined;snapshot=undefined;index=0;
 el('strategy-results').hidden=true;
 liveButton.hidden=symbol!=='BTC-USD';
 showLive(false);
 el('lab-symbol').textContent=symbol;
 el('lab-quote').textContent='—';
 el('lab-source').textContent='Loading historical candles…';
 el('lab-mode').textContent='Historical price chart';
 lastTick=0;lastSample=0;ticks.length=0;attempt=0;
 if(symbol==='BTC-USD')connect();else{disconnect();liveStatus('Historical market data');}
 update();
 try{
  const data=await json('/api/strategy?'+new URLSearchParams({symbol}));
  if(version!==requestVersion||report)return;
  snapshot=data;index=data.bars.length-1;
  if(!liveChart)el('lab-source').textContent=data.source;
  if(symbol!=='BTC-USD')el('lab-quote').textContent=money(data.bars.at(-1).close,data.currency);
  update();
 }catch(error){if(version===requestVersion&&!report&&!liveChart)el('lab-source').textContent=error.message;}
}

el('equity-export').onclick=()=>downloadCsv(report.symbol+'-equity',[['Time','Equity', 'Currency'],...report.equity.map(p=>[p.date,p.value,report.currency])]);
el('fills-export').onclick=()=>downloadCsv(report.symbol+'-fills',[['Time',"Lado",'Price','Quantity','Fee','Currency'],...report.trades.map(t=>[t.date,t.side,t.price,t.quantity,t.fee,report.currency])]);
form.onsubmit=async event=>{
 event.preventDefault();
 if(run.disabled)return;
 const inputs=new FormData(form), symbol=inputs.get('symbol');
 const query=new URLSearchParams({symbol});
 let options;
 if(mode.value==='upload'){
  const file=inputs.get('source'), language=inputs.get('language');
  const ext=file.name.split('.').at(-1).toLowerCase();
  if(!file.size||file.size>2*1024*1024||!['zip',language==='python'?'py':'cpp'].includes(ext)){
   status.textContent='Select a ZIP or matching source file up to 2 MB.';return;
  }
  query.set('language',language);query.set('kind',ext==='zip'?'zip':'source');
  options={method:'POST',body:file};
 }else query.set('preset','sma');
 pause();busy=true;run.disabled=market.disabled=mode.disabled=true;
 status.textContent='Running strategy on historical candles…';
 try{
  const data=await json('/api/strategy?'+query,options);
  requestVersion++;
  report=snapshot=data;
  el('strategy-results').hidden=false;
  seek.max=String(data.bars.length-1);
  index=0;showLive(false);toggle();
  status.textContent='Replay ready · '+data.bars.length+' closed candles · Simulated fills';
 }catch(error){status.textContent=error.message;}
 finally{busy=false;market.disabled=mode.disabled=false;run.disabled=mode.value==='upload'&&!enabled;}
};
market.onchange=preview;
mode.onchange=updateForm;
json('/api/strategy').then(data=>{enabled=data.enabled===true;updateForm();}).catch(()=>updateForm());
void preview();
