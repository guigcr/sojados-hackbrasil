import { spawn } from 'node:child_process';
import { strategyMarket, supportsStrategyMarket, movingAverageSignal } from './strategy-market.mjs';
import { createInterface } from 'node:readline';
import { randomUUID } from 'node:crypto';
import { backtest } from './strategy-backtest.mjs';

const maxUpload = 2 * 1024 * 1024;
const image = 'eventline-strategy:local';
let running = false;
const enabled = () => process.env.STRATEGY_LAB_ENABLED === '1';

async function upload(req) {
 const chunks=[];
 let size=0;
 for await (const chunk of req.iterator({destroyOnReturn:false})) {
  size+=chunk.length;
  if(size>maxUpload) throw new Error('File exceeds the 2 MB upload limit.');
  chunks.push(chunk);
 }
 if(!size)throw new Error('Select a strategy file.');
 return Buffer.concat(chunks).toString('base64');
}

function dockerCleanup(name) {
 const cleanup=spawn('docker',['rm','-f',name],{stdio:'ignore',timeout:5000});
 return new Promise(resolve=>{
  cleanup.once('exit',resolve);
  cleanup.once('error',resolve);
 });
}

async function run(spec,bars,res) {
 const name='eventline-strategy-'+randomUUID();
 const child=spawn('docker',[
  'run','--rm','--name',name,'--pull=never','-i','--network=none','--read-only',
  '--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=24','--memory=384m',
  '--memory-swap=384m','--cpus=1','--log-driver=none','--tmpfs=/tmp:rw,nosuid,nodev,size=64m,mode=1777',
  '--ulimit=nofile=64:64','--ulimit=fsize=8388608:8388608','--user=65534:65534',image,
 ],{stdio:['pipe','pipe','pipe']});
 let stderr='', stdoutBytes=0, failure='';
 const output=createInterface({input:child.stdout,crlfDelay:Infinity});
 const lines=output[Symbol.asyncIterator]();
 const abort=reason=>{
  failure ||= reason;
  output.close();
  child.kill();
 };
 child.on('error',()=>abort('Docker is unavailable. Start Docker and build the runner image.'));
 child.stdin.on('error',()=>abort('The strategy stopped before completing the simulation.'));
 child.stderr.on('data',chunk=>{ if(stderr.length<2400)stderr+=chunk.toString().slice(0,2400-stderr.length); });
 child.stdout.on('data',chunk=>{
  stdoutBytes+=chunk.length;
  if(stdoutBytes>128000)abort('Strategy output exceeded the limit.');
 });
 const disconnect=()=>abort('Disconnected.');
 const timer=setTimeout(()=>abort('Strategy exceeded the 30-second time limit.'),30000);
 res.once('close',disconnect);
 try {
  child.stdin.write(JSON.stringify(spec)+'\n');
  if((await lines.next()).value!=='READY')throw new Error('Could not start the strategy.');
  return await backtest(bars, async bar=>{
   child.stdin.write([bar.date,bar.open,bar.high,bar.low,bar.close,bar.volume].join(',')+'\n');
   const next=await lines.next();
   if(next.done)throw new Error('The strategy stopped before returning all signals.');
   const value=next.value.trim();
   if(!/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value))throw new Error('Expected one numeric target weight per candle.');
   return Number(value);
  });
 } catch(error) {
  throw new Error(failure||error.message+(stderr?' '+stderr.trim():''));
 } finally {
  clearTimeout(timer);
  res.off('close',disconnect);
  output.close();
  child.stdin.destroy();
  child.kill();
  await dockerCleanup(name);
 }
}

export async function strategyApi(req,res,url) {
 const send=(status,data)=>{
  if(res.destroyed)return;
  res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});
  res.end(JSON.stringify(data));
 };
 const local=['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket.remoteAddress);
 const host=/^(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/.test(req.headers.host||'');

 if(req.method==='GET'){
  const symbol=url.searchParams.get('symbol');
  if(symbol===null)return send(200,{enabled:local&&host&&enabled()});
  if(!supportsStrategyMarket(symbol))return send(400,{error:'Unknown dataset.'});
  try {
   const market=await strategyMarket(symbol);
   if(market.bars.length<2)throw new Error('Historical data unavailable.');
   if(url.searchParams.get('preset')==='sma')return send(200,{...market,...await backtest(market.bars,movingAverageSignal())});
   return send(200,market);
  }catch{ return send(502,{error:'Historical data is temporarily unavailable for '+symbol+'.'}); }
 }
 if(!local||!host)return send(403,{error:'Strategy uploads are available on this device only.'});
 const authorizedOrigin=req.headers.origin==='http://'+req.headers.host || req.headers.origin==='https://'+req.headers.host;
 if(req.method!=='POST'||!authorizedOrigin)return send(403,{error:'Open Strategy Lab on this device to run a strategy.'});
 if(!enabled())return send(503,{error:'Enable and build the local Docker runner first.'});
 const language=url.searchParams.get('language'), symbol=url.searchParams.get('symbol');
 const kind=url.searchParams.get('kind');
 if(!['python','cpp'].includes(language)||!supportsStrategyMarket(symbol)||!['zip','source'].includes(kind))return send(400,{error:'Invalid strategy settings.'});
 if(running)return send(429,{error:'A strategy is already running. Try again when it finishes.'});
 running=true;
 try {
  const uploadDeadline=setTimeout(()=>req.destroy(),10000);
  let source;
  try { source=await upload(req); } finally { clearTimeout(uploadDeadline); }
  const market=await strategyMarket(symbol);
  const {bars}=market;
  if(bars.length<2)throw new Error('Historical data unavailable.');
  send(200,{...market,...await run({language,source,archive:kind==='zip'},bars,res)});
 } catch(error) {
  send(422,{error:error.message});
 } finally { running=false; }
}
