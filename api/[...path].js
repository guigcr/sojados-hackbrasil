import { marketApiMiddleware } from '../server/market-api.mjs';

// Native Vercel Node function. Static Astro pages stay on the CDN; API requests
// reuse the same data adapters as npm run dev and the standalone Node server.
export default async function handler(req, res) {
  const url = new URL(req.url || '/', 'http://localhost');
  const send = (status, data, extra = {}) => {
    res.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      ...extra,
    });
    res.end(JSON.stringify(data));
  };

  if (req.method !== 'GET') {
    return send(405, { error: 'Esta API pública aceita somente consultas GET.' }, { Allow: 'GET' });
  }
  if (url.pathname === '/api/health') {
    return send(200, { status: 'ok', service: 'Sojados', runtime: 'vercel-node' });
  }
  if (url.pathname === '/api/agro/research') {
    return send(503, {
      code: 'LOCAL_RESEARCH_ONLY',
      error: 'A pesquisa RAG exige o serviço Python e um banco persistente. Ela está disponível na instalação local; as cotações, notícias e evidências históricas continuam independentes.',
    });
  }
  if (url.pathname === '/api/markets/stream') {
    res.writeHead(200, {
      'Content-Type': 'text/event-stream; charset=utf-8',
      'Cache-Control': 'no-store, no-transform',
      'X-Content-Type-Options': 'nosniff',
    });
    return res.end('event: status\ndata: ' + JSON.stringify({
      state: 'unconfigured',
      message: 'Modo de consultas periódicas. O stream persistente Alpaca está disponível no servidor Node local.',
    }) + '\n\n');
  }

  // Several Connect adapters intentionally return before their asynchronous
  // response ends. Keep the serverless invocation alive until finish/close.
  return new Promise(resolve => {
    const done = () => {
      res.off('finish', done);
      res.off('close', done);
      resolve();
    };
    res.once('finish', done);
    res.once('close', done);
    Promise.resolve().then(() => marketApiMiddleware(req, res, () => {
      send(404, { error: 'Endpoint não encontrado.' });
    })).catch(() => {
      if (!res.headersSent) send(500, { error: 'Não foi possível concluir a consulta.' });
      else res.end();
    });
  });
}
