// Shared, read-only market-data stream. Credentials never leave this server.
const clients = new Set();
let socket, authenticated = false, retry, attempts = 0;
let subscribed = new Set();
let status = { state: 'connecting', message: 'Connecting to market data…' };
const feed = process.env.ALPACA_DATA_FEED === 'sip' ? 'sip' : 'iex';
const configured = () => Boolean(process.env.ALPACA_API_KEY && process.env.ALPACA_SECRET_KEY);
export function normalizeTrade(message) {
  if (message?.T !== 't' || !/^[A-Z0-9][A-Z0-9.\-]{0,14}$/.test(message.S) || !Number.isFinite(message.p) || message.p <= 0 || !Number.isFinite(Date.parse(message.t))) return null;
  return { symbol: message.S, price: message.p, timestamp: message.t, receivedAt: Date.now(), feed };
}
function send(client, event, value) {
  if (!client.res.destroyed && !client.res.write(`event: ${event}\ndata: ${JSON.stringify(value)}\n\n`)) client.res.destroy();
}
function broadcast(next) { status = next; for (const client of clients) send(client, 'status', { ...status, feed }); }
function desired() { return new Set([...clients].flatMap(client => [...client.symbols])); }
function sync() {
  if (!authenticated || socket?.readyState !== WebSocket.OPEN) return;
  const wanted = desired();
  const remove = [...subscribed].filter(s => !wanted.has(s));
  const add = [...wanted].filter(s => !subscribed.has(s));
  if (remove.length) socket.send(JSON.stringify({ action:'unsubscribe', trades:remove }));
  if (add.length) socket.send(JSON.stringify({ action:'subscribe', trades:add }));
  subscribed = wanted;
}
function connect() {
  if (!clients.size || socket || !configured()) return;
  broadcast({ state:'connecting', message:'Connecting to Alpaca…' });
  const ws = new WebSocket(`wss://stream.data.alpaca.markets/v2/${feed}`);
  socket = ws;
  const timeout = setTimeout(()=>{if(!authenticated)ws.close();},15000);
  ws.onopen = () => ws.send(JSON.stringify({action:'auth',key:process.env.ALPACA_API_KEY,secret:process.env.ALPACA_SECRET_KEY}));
  ws.onmessage = event => {
    let messages;try { messages=JSON.parse(event.data); } catch { return; }
    if (!Array.isArray(messages)) return;
    for (const msg of messages) {
      if (msg.T==='success' && msg.msg==='authenticated') {
        clearTimeout(timeout);authenticated=true;attempts=0;
        broadcast({state:'connected',message:`${feed.toUpperCase()} stream connected · awaiting trades`});sync();
      } else if (msg.T==='error') {
        // Never relay upstream text that might include credential or account details.
        broadcast({state:'error',message:`Market-data access error (${Number(msg.code)||'unknown'}). Check credentials, feed entitlement, and account connection limits.`});
        authenticated=false;ws.close();
      } else {
        const trade=normalizeTrade(msg);if(!trade)continue;
        for(const client of clients)if(client.symbols.has(trade.symbol))send(client,'trade',trade);
      }
    }
  };
  ws.onerror = () => broadcast({state:'error',message:'Market stream unavailable. Snapshot data remains available.'});
  ws.onclose = () => {
    clearTimeout(timeout);if(socket!==ws)return;socket=null;authenticated=false;subscribed.clear();
    if(clients.size){broadcast({state:'reconnecting',message:'Stream disconnected · retrying with backoff'});retry=setTimeout(connect,Math.min(60000,2000*2**Math.min(attempts++,5)));}
  };
}
export function stockStreamMiddleware(req,res,next) {
  const url=new URL(req.url||'/','http://localhost');
  if(url.pathname!=='/api/markets/stream')return next();
  if(req.method!=='GET'){res.writeHead(405);return res.end();}
  // The data server is local by default. Do not allow another site's EventSource to use it.
  if(req.headers.origin && req.headers.origin!==`http://${req.headers.host}` && req.headers.origin!==`https://${req.headers.host}`){res.writeHead(403);return res.end();}
  const symbols=new Set((url.searchParams.get('symbols')||'').split(',').filter(s=>/^[A-Z0-9][A-Z0-9.\-]{0,14}$/.test(s)));
  if(!symbols.size || new Set([...desired(),...symbols]).size>30){res.writeHead(400);return res.end('Stream supports up to 30 simultaneous visible symbols.');}
  res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-cache, no-transform','Connection':'keep-alive','X-Accel-Buffering':'no'});
  res.flushHeaders?.();
  const client={res,symbols};
  if(!configured()){send(client,'status',{state:'unconfigured',message:'Snapshot mode · 60s refresh · live feed not configured'});return res.end();}
  clients.add(client);send(client,'status',{...status,feed});connect();sync();
  const heartbeat=setInterval(()=>{if(!res.destroyed)res.write(': heartbeat\n\n');},15000);
  res.on('close',()=>{clearInterval(heartbeat);clients.delete(client);if(!clients.size){clearTimeout(retry);retry=null;const ws=socket;socket=null;authenticated=false;subscribed.clear();ws?.close();}else sync();});
}
