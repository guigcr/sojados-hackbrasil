const calendarSource = 'https://api.nasdaq.com/api/ipo/calendar';
const newsSource = 'https://www.nasdaq.com/feed/rssoutbound?category=IPOs';
const cache = new Map();
const pending = new Map();

async function cached(url, parse) {
  const hit = cache.get(url);
  if (hit && Date.now() - hit.time < 60000) return hit;
  if (pending.has(url)) return pending.get(url).catch(error => {
    if (hit) return { ...hit, stale: true };
    throw error;
  });
  const task = (async () => {
    const response = await fetch(url, {
      headers: { 'User-Agent': 'Mozilla/5.0', Accept: '*/*', Origin: 'https://www.nasdaq.com' },
      signal: AbortSignal.timeout(12000),
    });
    if (!response.ok) throw new Error('Nasdaq data unavailable');
    const data = await parse(response);
    if (cache.size >= 120) cache.delete(cache.keys().next().value);
    const entry = { time: Date.now(), data };
    cache.set(url, entry);
    return entry;
  })();
  pending.set(url, task);
  try { return await task; } catch (error) {
    if (hit) return { ...hit, stale: true };
    throw error;
  } finally { pending.delete(url); }
}

function calendar(month) {
  return cached(calendarSource + '?date=' + month, async response => {
    const { data } = await response.json();
    if (!data || !('priced' in data)) throw new Error('Unexpected IPO calendar response');
    const sections = {
      priced: [data.priced, 'pricedDate'],
      upcoming: [data.upcoming?.upcomingTable, 'expectedPriceDate'],
      filed: [data.filed, 'filedDate'],
      withdrawn: [data.withdrawn, 'withdrawDate'],
    };
    return Object.fromEntries(Object.entries(sections).map(([stage, [table, dateField]]) => [
      stage, (table?.rows || []).filter(row => row.companyName).map(row => {
        const [mm, dd, yyyy] = String(row[dateField] || '').split('/');
        return {
          id: row.dealID,
          company: row.companyName,
          symbol: row.proposedTickerSymbol,
          exchange: row.proposedExchange,
          price: row.proposedSharePrice,
          shares: row.sharesOffered,
          proceeds: row.dollarValueOfSharesOffered,
          date: yyyy && mm && dd ? yyyy + '-' + mm.padStart(2,'0') + '-' + dd.padStart(2,'0') : '',
        };
      }),
    ]));
  });
}

function xmlField(item, field) {
  const value = item.match(new RegExp('<' + field + '(?:\\s[^>]*)?>([\\s\\S]*?)</' + field + '>'))?.[1] || '';
  return value.trim().replace(/^<!\[CDATA\[([\s\S]*)\]\]>$/, '$1').replace(/&(amp|quot|apos|lt|gt|#39);/g,
    (_, key) => ({ amp:'&', quot:'"', apos:"'", lt:'<', gt:'>', '#39':"'" })[key]);
}

function news() {
  return cached(newsSource, async response => {
    const xml = await response.text();
    if (!xml.includes('<channel>')) throw new Error('Unexpected IPO news response');
    return [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].map(([, item]) => ({
      title: xmlField(item, 'title'),
      url: xmlField(item, 'link'),
      date: xmlField(item, 'pubDate'),
      publisher: xmlField(item, 'dc:creator') || 'Nasdaq',
    })).filter(item => item.title && /^https:\/\/www\.nasdaq\.com\//.test(item.url))
      .sort((a,b) => Date.parse(b.date) - Date.parse(a.date)).slice(0,30);
  });
}

export async function ipoMiddleware(req, res) {
  const url = new URL(req.url, 'http://localhost');
  const send = (status, data) => {
    res.writeHead(status, { 'Content-Type':'application/json; charset=utf-8' });
    res.end(JSON.stringify(data));
  };
  if (req.method !== 'GET') return send(405, { error:'Method not allowed' });
  if (url.pathname !== '/api/ipos/news' && url.pathname !== '/api/ipos/calendar') return send(404, { error:'Unknown endpoint' });
  const month = url.searchParams.get('month') || '';
  if (url.pathname.endsWith('/calendar') && !/^(20[0-9]{2})-(0[1-9]|1[0-2])$/.test(month)) {
    return send(400, { error:'Select a valid month.' });
  }
  try {
    const data = url.pathname.endsWith('/news') ? await news() : await calendar(month);
    return send(200, data);
  } catch {
    return send(502, { error:'Nasdaq is temporarily unavailable. Try again shortly.' });
  }
}
