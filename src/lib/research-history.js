export const HISTORY_KEY = 'eventline-research-history-v1';
const DAY = 86400000;
export function cleanHistory(value, now = Date.now()) {
  return (Array.isArray(value) ? value : []).filter(e => e && typeof e.symbol === 'string' && Number.isFinite(e.time) && e.time <= now && e.time > now - 7 * DAY).slice(-2000);
}
export function recordVisit(history, symbol, now = Date.now()) {
  const entries = cleanHistory(history, now);
  if (!entries.some(e => e.symbol === symbol && now - e.time < 30 * 60000)) entries.push({ symbol, time: now });
  return entries.slice(-2000);
}
export function rankVisits(history, days = 7, now = Date.now()) {
  const counts = new Map();
  for (const e of cleanHistory(history, now)) {
    if (e.time <= now - days * DAY) continue;
    const item = counts.get(e.symbol) || { symbol: e.symbol, views: 0, lastViewed: 0 };
    item.views++; item.lastViewed = Math.max(item.lastViewed, e.time); counts.set(e.symbol, item);
  }
  return [...counts.values()].sort((a,b) => b.views - a.views || b.lastViewed - a.lastViewed || a.symbol.localeCompare(b.symbol));
}
