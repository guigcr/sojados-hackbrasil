const el=id=>document.getElementById(id);
const number=value=>Number.isFinite(value)?value.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
const stamp=value=>new Date(value).toLocaleString('en-GB',{timeZone:'UTC',hour12:false})+' UTC';
let data, timer, busy=false, connectionError=false;
function freshness(){
 if(!data)return;
 const age=data.quote?Math.max(0,Math.floor((Date.now()-Date.parse(data.quote.time))/1000)):null;
 el('pulse-mode').textContent=connectionError?'Connection unavailable':data.mode==='archive'?'Archived research':data.mode==='last-known'?'Last known quote':age>120?'Delayed / inactive':'Provider snapshot';
 el('pulse-mode').dataset.mode=connectionError||data.mode!=='snapshot'||age>120?'quiet':'snapshot';
 if(data.outlook){
  const labels={up:'Upward bias',down:'Downward bias',flat:'No-change bias',mixed:'Mixed'};
  const stale=connectionError||data.mode!=='snapshot'||Date.now()-Date.parse(data.outlook.cutoff)>120000;
  el('pulse-tendency').textContent=(stale?'Past observation · ':'')+labels[data.outlook.tendency];
  el('pulse-tendency').dataset.direction=stale?'mixed':data.outlook.tendency;
 }
 el('pulse-age').textContent=age===null?'':age<60?age+'s since quote':Math.floor(age/60)+'m since quote';
}
function draw(){
 const canvas=el('pulse-chart'),width=canvas.clientWidth,height=220,scale=devicePixelRatio||1;
 if(!width)return;
 canvas.width=width*scale;canvas.height=height*scale;
 const ctx=canvas.getContext('2d');ctx.scale(scale,scale);
 const points=data?.points||[];
 if(!points.length){
  ctx.font='12px system-ui';ctx.fillStyle='#81988e';
  ctx.fillText('Intraday observations unavailable.',14,100);
  ctx.fillText('The dated daily analysis is shown below.',14,123);return;
 }
 const values=points.map(p=>p.close),min=Math.min(...values),max=Math.max(...values),pad=(max-min)*.15||1;
 const x=i=>10+i*(width-75)/Math.max(1,points.length-1);
 const y=value=>12+(max+pad-value)/(max-min+pad*2)*176;
 ctx.font='10px system-ui';
 for(let i=0;i<4;i++){
  const value=min-pad+(max-min+pad*2)*i/3;
  ctx.strokeStyle='#e0e8e3';ctx.beginPath();ctx.moveTo(10,y(value));ctx.lineTo(width-60,y(value));ctx.stroke();
  ctx.fillStyle='#708479';ctx.fillText(number(value),width-55,y(value)+3);
 }
 ctx.strokeStyle='#247857';ctx.lineWidth=2;ctx.beginPath();
 points.forEach((point,i)=>i?ctx.lineTo(x(i),y(point.close)):ctx.moveTo(x(i),y(point.close)));ctx.stroke();
 ctx.fillStyle='#708479';
 const label=time=>new Date(time*1000).toISOString().slice(11,16)+' UTC';
 ctx.fillText(label(points[0].time),10,212);
 ctx.fillText(label(points.at(-1).time),Math.max(10,width-115),212);
}
async function refresh(){
 if(busy||document.hidden)return;
 busy=true;el('pulse-refresh').disabled=true;
 try{
  const response=await fetch('/api/agro/live',{signal:AbortSignal.timeout(12000)});
  const type=response.headers.get('content-type')||'';
  if(!type.includes('application/json'))throw new Error('The running server has not loaded the forecast API. Restart it with npm run dev.');
  const result=await response.json();
  if(!response.ok)throw new Error(result.error||'Research unavailable.');
  data=result;connectionError=false;
  el('pulse-contract').textContent=data.contract;
  el('pulse-source').textContent=data.source;
  el('pulse-price').textContent=data.quote?number(data.quote.price):'—';
  el('pulse-quote-time').textContent=data.quote?'Provider quote '+stamp(data.quote.time):'Local report target '+data.reportTarget;
  el('pulse-central').textContent=number(data.analysis.central);
  el('pulse-band').textContent=number(data.analysis.lower)+' – '+number(data.analysis.upper);
  el('pulse-probability').textContent=number(data.analysis.probabilityUp*100)+'%';
  const outlook=data.outlook;
  const percent=value=>(value*100).toFixed(1)+'%';
  for(const direction of ['up','down','flat']){
   const probability=outlook?.['probability'+direction[0].toUpperCase()+direction.slice(1)];
   el('pulse-'+direction).textContent=Number.isFinite(probability)?percent(probability):'—';
   el('pulse-'+direction+'-bar').style.width=Number.isFinite(probability)?percent(probability):'0%';
  }
  if(!outlook){el('pulse-tendency').textContent='Insufficient minute data';el('pulse-tendency').dataset.direction='mixed';}
  el('pulse-outlook-meta').textContent=outlook
   ? outlook.horizon+' · '+outlook.observations+' recent comparable returns · Model observation '+stamp(outlook.cutoff)+' · Mean-return projection '+number(outlook.expectedPrice)+' ¢/bu'
   : 'The feed has insufficient minute observations. Daily-model estimates remain available below.';
  el('pulse-analysis').textContent=(data.warning?data.warning+' ':'')+
   'Daily model cutoff '+data.analysis.cutoff.slice(0,10)+' · '+data.analysis.observations+' closes'+
   (Number.isFinite(data.computationMs)?' · calculation '+data.computationMs.toFixed(2)+' ms':'');
  el('pulse-check').textContent='Server check '+stamp(data.checkedAt)+' · 15s refresh';
  freshness();draw();
 }catch(error){
  connectionError=true;
  el('pulse-mode').textContent='Connection unavailable';
  el('pulse-mode').dataset.mode='quiet';
  el('pulse-analysis').textContent=error.message+' Retrying automatically.';
 }finally{busy=false;el('pulse-refresh').disabled=false;}
}
function schedule(){
 clearInterval(timer);
 if(document.hidden)return;
 void refresh();
 timer=setInterval(()=>void refresh(),15000);
}
el('pulse-refresh').onclick=()=>void refresh();
new ResizeObserver(draw).observe(el('pulse-chart'));
document.addEventListener('visibilitychange',schedule);
window.addEventListener('pagehide',()=>clearInterval(timer));
window.addEventListener('pageshow',schedule);
setInterval(freshness,1000);
schedule();
