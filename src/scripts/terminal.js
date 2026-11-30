import {
  SYMBOLS, FEE, SLIPPAGE, newAccount, validateAccount,
  availableCash, availableQuantity, freshQuote, placeOrder, matchOrders, cancelOrder,
} from '../lib/paper-engine.js';

const $ = id => document.getElementById(id);
const names = { BTC: 'Bitcoin', ETH: 'Ethereum', SOL: 'Solana', AVAX: 'Avalanche' };
const initialPrices = { BTC: 96500, ETH: 3250, SOL: 175, AVAX: 34 };
const usd = value => Number.isFinite(value) ? value.toLocaleString('en-US', { style: 'currency', currency: 'USD' }) : '—';
const qty = value => value.toLocaleString('en-US', { maximumFractionDigits: 8 });
let mode = 'demo';
let symbol = 'BTC';
let side = 'buy';
let ledger = 'positions';
let range = 60;
let quotes = {};
let series = {};
let account = newAccount();
let storageError = false;
let busy = false;
let generation = 0;
let pollBusy = false;
let lastPoll = 0;
const storageKey = () => `eventline-paper-v1-${mode}`;

function message(text, error = false) {
  $('order-message').textContent = text;
  $('order-message').classList.toggle('error', error);
}

function loadAccount() {
  try {
    const raw = localStorage.getItem(storageKey());
    account = raw ? validateAccount(JSON.parse(raw)) : newAccount();
    storageError = false;
  } catch {
    storageError = true;
    message('Saved account could not be read. Reset this paper account to continue.', true);
  }
}

// Re-read under a browser-wide lock before every mutation so tabs cannot double-spend.
async function mutateAccount(operation) {
  if (!navigator.locks) throw new Error('Trading requires a browser with Web Locks on localhost or HTTPS.');
  const key = storageKey();
  await navigator.locks.request(key, () => {
    if (key !== storageKey()) return;
    const raw = localStorage.getItem(key);
    const current = raw ? validateAccount(JSON.parse(raw)) : newAccount();
    const next = operation(current);
    localStorage.setItem(key, JSON.stringify(next));
    account = next;
    storageError = false;
  });
  render();
}

// Time-based synthetic prices remain consistent across reloads and browser tabs.
function simulatedPrice(asset, time) {
  const phase = SYMBOLS.indexOf(asset) * 1.7;
  const tick = Math.floor(time / 2000);
  const movement = 0.008 * Math.sin(tick / 650 + phase)
    + 0.003 * Math.sin(tick / 71 + phase)
    + 0.0004 * Math.sin(tick / 4 + phase);
  return initialPrices[asset] * Math.exp(movement);
}

function seedDemo() {
  const now = Date.now();
  for (const asset of SYMBOLS) {
    const points = [];
    for (let index = 240; index >= 0; index--) {
      const time = now - index * 60000;
      points.push({ time, price: simulatedPrice(asset, time) });
    }
    const price = points.at(-1).price;
    series[asset] = points;
    quotes[asset] = { price, bid: price * 0.9999, ask: price * 1.0001, time: now };
  }
}

function appendQuote(asset, quote) {
  quotes[asset] = quote;
  series[asset] ||= [];
  series[asset].push({ time: quote.time, price: quote.price });
  const oldest = Date.now() - 4 * 60 * 60 * 1000;
  series[asset] = series[asset].filter(point => point.time >= oldest);
}

async function refreshLive() {
  if (pollBusy || mode !== 'live') return;
  pollBusy = true;
  const requestGeneration = generation;
  try {
    await Promise.all(SYMBOLS.map(async asset => {
      try {
        const response = await fetch(`https://api.exchange.coinbase.com/products/${asset}-USD/ticker`, {
          signal: AbortSignal.timeout(8000), cache: 'no-store',
        });
        if (!response.ok) throw new Error('Quote request failed');
        const data = await response.json();
        const quote = { price: Number(data.price), bid: Number(data.bid), ask: Number(data.ask), time: Date.now() };
        if (!freshQuote(quote) || !Number.isFinite(quote.price) || quote.price <= 0) throw new Error('Invalid quote');
        if (requestGeneration === generation && mode === 'live') appendQuote(asset, quote);
      } catch {
        // Keep the last observed mark. Trading stops when it becomes stale.
      }
    }));
    if (requestGeneration === generation) await processLimits();
  } finally {
    pollBusy = false;
    render();
  }
}

async function processLimits() {
  if (storageError || !navigator.locks) return;
  try {
    // Read pending orders inside the lock, including orders entered in another tab.
    await mutateAccount(current => matchOrders(current, quotes));
  } catch {
    storageError = true;
    message('Account could not be saved. Trading is paused until storage is available.', true);
  }
}

function profitClass(value) { return value < 0 ? 'negative' : 'positive'; }

function renderMarkets() {
  $('markets').innerHTML = SYMBOLS.map(asset => {
    const quote = quotes[asset];
    const first = series[asset]?.[0]?.price;
    const change = first && quote ? (quote.price / first - 1) * 100 : 0;
    return `<button class="market-row ${asset === symbol ? 'selected' : ''}" data-asset="${asset}" aria-pressed="${asset === symbol}"><span><b>${asset}</b><small>${names[asset]}</small></span><span><b>${usd(quote?.price)}</b><small class="${profitClass(change)}">${quote ? `${change >= 0 ? '+' : ''}${change.toFixed(2)}% session` : 'Awaiting feed'}</small></span></button>`;
  }).join('');
}

function renderAccount() {
  let value = 0;
  let cost = 0;
  let incomplete = false;
  for (const [asset, position] of Object.entries(account.positions)) {
    if (position.quantity <= 0) continue;
    if (!quotes[asset]) incomplete = true;
    else {
      value += position.quantity * quotes[asset].price;
      cost += position.cost;
      if (!freshQuote(quotes[asset])) incomplete = true;
    }
  }
  $('equity').textContent = incomplete ? 'Awaiting fresh marks' : usd(account.cash + value);
  $('cash').textContent = usd(availableCash(account));
  $('unrealized').textContent = incomplete ? '—' : usd(value - cost);
  $('unrealized').className = profitClass(value - cost);
  $('realized').textContent = usd(account.realized);
  $('realized').className = profitClass(account.realized);
  $('fees').textContent = usd(account.fees);
  $('order-count').textContent = account.orders.length;
  $('storage-state').textContent = storageError ? 'Storage error · trading paused' : "Salvo neste dispositivo";
}

function renderOrder() {
  const quote = quotes[symbol];
  const type = $('order-type').value;
  const quantity = Number($('quantity').value);
  const price = type === 'limit' ? Number($('limit-price').value)
    : side === 'buy' ? quote?.ask * (1 + SLIPPAGE) : quote?.bid * (1 - SLIPPAGE);
  const value = quantity * price;
  $('quantity-symbol').textContent = symbol;
  $('limit-field').hidden = type !== 'limit';
  $('limit-price').required = type === 'limit';
  $('order-available').textContent = side === 'buy' ? usd(availableCash(account)) : `${qty(availableQuantity(account, symbol))} ${symbol}`;
  $('order-value').textContent = usd(value);
  $('order-fee').textContent = usd(value * FEE);
  $('order-total').textContent = usd(value * (side === 'buy' ? 1 + FEE : 1 - FEE));
  $('submit-order').textContent = `${side === 'buy' ? "Comprar" : "Vender"} ${symbol}`;
  $('submit-order').className = `submit ${side}`;
  $('submit-order').disabled = busy || storageError || !freshQuote(quote) || !navigator.locks;
}

function table(headers, rows) {
  return `<table><thead><tr>${headers.map(header => `<th scope="col">${header}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`;
}

function renderLedger() {
  let rows;
  if (ledger === 'positions') {
    rows = Object.entries(account.positions).filter(([, position]) => position.quantity > 1e-10).map(([asset, position]) => {
      const mark = quotes[asset]?.price;
      const pnl = position.quantity * mark - position.cost;
      return `<tr><td>${asset} / USD</td><td>${qty(position.quantity)}</td><td>${usd(position.cost / position.quantity)}</td><td>${usd(mark)}</td><td class="${profitClass(pnl)}">${usd(pnl)}</td><td><button data-close="${asset}">Vender available</button></td></tr>`;
    });
    $('ledger').innerHTML = rows.length ? table(['Asset', 'Quantity', 'Avg. cost incl. fees', 'Last mark', 'Unrealized P&L', 'Action'], rows)
      : '<div class="empty"><strong>Your next idea starts here.</strong>Place a paper buy to open your first crypto position.</div>';
  } else if (ledger === 'orders') {
    rows = account.orders.map(order => `<tr><td>${order.symbol}</td><td class="${order.side === 'buy' ? 'positive' : 'negative'}">${order.side.toUpperCase()}</td><td>${qty(order.quantity)}</td><td>${usd(order.limit)}</td><td>Limit · open</td><td><button data-cancel="${order.id}">Cancel</button></td></tr>`);
    $('ledger').innerHTML = rows.length ? table(['Asset', "Lado", 'Quantity', 'Limit price', 'Status', 'Action'], rows)
      : '<div class="empty"><strong>No open orders.</strong>Limit orders reserve funds or crypto until filled or canceled.</div>';
  } else {
    rows = account.fills.slice(0,200).map(fill => `<tr><td>${new Date(fill.filledAt).toLocaleString()}</td><td>${fill.symbol}</td><td class="${fill.side === 'buy' ? 'positive' : 'negative'}">${fill.side.toUpperCase()}</td><td>${qty(fill.quantity)}</td><td>${usd(fill.price)}</td><td>${usd(fill.fee)}</td><td>${fill.side === 'sell' ? usd(fill.realized) : '—'}</td></tr>`);
    $('ledger').innerHTML = rows.length ? table(['Time', 'Asset', "Lado", 'Quantity', 'Fill price', 'Fee', 'Realized P&L'], rows)
      : '<div class="empty"><strong>A clean trading journal.</strong>Your simulated fills will appear here. Export includes all trades.</div>';
  }
}

function chartPoints() {
  return (series[symbol] || []).filter(point => point.time >= Date.now() - range * 60000);
}

function drawChart() {
  const canvas = $('price-chart');
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const context = canvas.getContext('2d');
  context.scale(ratio, ratio);
  const points = chartPoints();
  context.font = '10px DM Sans, sans-serif';
  context.fillStyle = '#64748b';
  if (points.length < 2) {
    context.textAlign = 'center';
    context.fillText(mode === 'live' ? 'Collecting live observations. Chart starts with this session.' : 'Waiting for prices…', width / 2, height / 2);
    return;
  }
  const prices = points.map(point => point.price);
  const minimum = Math.min(...prices);
  const maximum = Math.max(...prices);
  const padding = Math.max((maximum - minimum) * .15, maximum * .0001);
  const low = minimum - padding;
  const high = maximum + padding;
  const plotWidth = width - 85;
  const plotHeight = height - 38;
  const start = points[0].time;
  const end = points.at(-1).time;
  const x = point => 10 + (point.time - start) / Math.max(1,end - start) * (plotWidth - 10);
  const y = point => 8 + (high - point.price) / (high - low) * (plotHeight - 16);
  for (let index = 0; index < 5; index++) {
    const level = 8 + index * (plotHeight - 16) / 4;
    context.strokeStyle = '#e4e9ef';
    context.beginPath(); context.moveTo(10,level); context.lineTo(plotWidth,level); context.stroke();
    context.fillStyle = '#64748b';
    context.fillText(usd(high - index * (high-low) / 4), plotWidth + 8, level + 3);
  }
  context.beginPath();
  points.forEach((point,index) => index ? context.lineTo(x(point),y(point)) : context.moveTo(x(point),y(point)));
  context.strokeStyle = '#13765d'; context.lineWidth = 1.8; context.stroke();
  context.lineTo(x(points.at(-1)),plotHeight); context.lineTo(x(points[0]),plotHeight); context.closePath();
  const gradient = context.createLinearGradient(0,0,0,plotHeight);
  gradient.addColorStop(0,'#13765d25'); gradient.addColorStop(1,'#13765d00');
  context.fillStyle = gradient; context.fill();
  context.fillStyle = '#64748b';
  for (let index = 0; index < 4; index++) {
    const time = start + (end-start) * index / 3;
    context.fillText(new Date(time).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}),10 + index*(plotWidth-45)/3,height-10);
  }
}

function render() {
  const quote = quotes[symbol];
  $('asset-name').innerHTML = `${symbol} <span>/ USD</span>`;
  $('asset-description').textContent = names[symbol];
  $('last-price').textContent = usd(quote?.price);
  const first = series[symbol]?.[0]?.price;
  const change = quote && first ? (quote.price/first-1)*100 : 0;
  $('price-change').textContent = `${change >= 0 ? '+' : ''}${change.toFixed(2)}% since first observation`;
  $('price-change').className = profitClass(change);
  $('best-bid').textContent = usd(quote?.bid);
  $('best-ask').textContent = usd(quote?.ask);
  $('spread').textContent = usd(quote ? quote.ask - quote.bid : NaN);
  $('quote-time').textContent = quote ? `Received ${new Date(quote.time).toLocaleTimeString()}` : 'No quote';
  $('feed-status').textContent = mode === 'demo' ? 'Simulated prices · updating' : freshQuote(quote) ? 'Coinbase · 10s polling' : 'Feed unavailable / stale · trading paused';
  $('chart-label').textContent = mode === 'demo' ? 'Synthetic price history' : 'Observed prices · this session';
  $('mode-note').textContent = mode === 'demo' ? 'Simulation mode · Generated prices, virtual executions.' : 'Coinbase public quotes · Virtual executions · No exchange account connected.';
  renderMarkets(); renderAccount(); renderOrder(); renderLedger(); drawChart();
}

$('markets').addEventListener('click', event => {
  const button = event.target.closest('[data-asset]');
  if (!button) return;
  symbol = button.dataset.asset;
  $('quantity').value = '';
  $('limit-price').value = quotes[symbol]?.price.toFixed(2) || '';
  message(''); render();
});

document.querySelectorAll('[data-side]').forEach(button => button.addEventListener('click', () => {
  side = button.dataset.side;
  document.querySelectorAll('[data-side]').forEach(item => {
    item.classList.toggle('active',item.dataset.side === side);
    item.setAttribute('aria-pressed', String(item.dataset.side === side));
  });
  message(''); renderOrder();
}));

for (const id of ['order-type','quantity','limit-price']) $(id).addEventListener('input',renderOrder);

document.querySelectorAll('[data-size]').forEach(button => button.addEventListener('click', () => {
  const quote = quotes[symbol];
  if (!freshQuote(quote)) { message('Wait for a fresh quote.',true); return; }
  const price = $('order-type').value === 'limit' ? Number($('limit-price').value) : quote.ask*(1+SLIPPAGE);
  if (side === 'buy' && !(price > 0)) { message('Enter a limit price first.',true); return; }
  const maximum = side === 'buy' ? availableCash(account)/(price*(1+FEE)) : availableQuantity(account,symbol);
  $('quantity').value = (Math.floor(maximum*Number(button.dataset.size)*1e8)/1e8).toFixed(8);
  renderOrder();
}));

$('order-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (busy) return;
  busy = true; renderOrder();
  try {
    const order = { id: crypto.randomUUID(), symbol, side, type: $('order-type').value,
      quantity: Number($('quantity').value), limit: Number($('limit-price').value), createdAt: Date.now() };
    await mutateAccount(current => placeOrder(current,order,quotes[order.symbol]));
    message(account.orders.some(item => item.id === order.id) ? "Limit order placed. Fundos are reserved." : 'Paper order filled. Your account has been updated.');
    $('quantity').value = '';
  } catch (error) { message(error.message,true); }
  finally { busy = false; render(); }
});

document.querySelectorAll('[data-ledger]').forEach(button => button.addEventListener('click', () => {
  ledger = button.dataset.ledger;
  document.querySelectorAll('[data-ledger]').forEach(item => {
    item.classList.toggle('selected',item === button);
    item.setAttribute('aria-pressed',String(item === button));
  });
  renderLedger();
}));

$('ledger').addEventListener('click', async event => {
  const cancel = event.target.closest('[data-cancel]');
  const close = event.target.closest('[data-close]');
  if (cancel) {
    try { await mutateAccount(current => cancelOrder(current,cancel.dataset.cancel)); message('Order canceled. Reserved funds released.'); }
    catch (error) { message(error.message,true); }
  }
  if (close) {
    symbol = close.dataset.close;
    document.querySelector('[data-side="sell"]').click();
    $('order-type').value = 'market';
    $('quantity').value = Math.max(0,availableQuantity(account,symbol)).toFixed(8);
    render(); $('quantity').focus();
    message('Review the quantity and submit to close the available position.');
  }
});

document.querySelectorAll('[data-range]').forEach(button => button.addEventListener('click', () => {
  range = Number(button.dataset.range);
  document.querySelectorAll('[data-range]').forEach(item => item.classList.toggle('selected',item === button));
  drawChart();
}));

$('price-chart').addEventListener('pointermove', event => {
  const points = chartPoints();
  if (!points.length) return;
  const rect = $('price-chart').getBoundingClientRect();
  const fraction = Math.max(0,Math.min(1,(event.clientX-rect.left-10)/(rect.width-95)));
  const point = points[Math.round(fraction*(points.length-1))];
  $('chart-tooltip').hidden = false;
  $('chart-tooltip').textContent = `${new Date(point.time).toLocaleTimeString()} · ${usd(point.price)}`;
});
$('price-chart').addEventListener('pointerleave', () => { $('chart-tooltip').hidden = true; });
new ResizeObserver(drawChart).observe($('price-chart').parentElement);

$('feed-mode').addEventListener('change', () => {
  mode = $('feed-mode').value;
  generation++;
  quotes = {}; series = {};
  $('quantity').value = ''; $('limit-price').value = '';
  message(''); loadAccount();
  if (mode === 'demo') seedDemo();
  else { lastPoll = 0; refreshLive(); }
  render();
});

$('reset-account').addEventListener('click', () => $('reset-dialog').showModal());
$('reset-dialog').addEventListener('close', async () => {
  if ($('reset-dialog').returnValue !== 'reset') return;
  try {
    await navigator.locks.request(storageKey(), () => {
      const next = newAccount();
      localStorage.setItem(storageKey(),JSON.stringify(next));
      account = next; storageError = false;
    });
    message("Conta simulada reset to $100,000."); render();
  } catch { message('Unable to reset account. Check browser storage permissions.',true); }
});

$('export-ledger').addEventListener('click', () => {
  const headers = ['filledAt','symbol','side','type','quantity','price','fee','realized','id'];
  const csv = [headers.join(','),...account.fills.map(fill => headers.map(key => JSON.stringify(String(fill[key]))).join(','))].join('\r\n');
  const url = URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
  const link = document.createElement('a'); link.href = url; link.download = `eventline-${mode}-trades.csv`;
  link.click(); setTimeout(() => URL.revokeObjectURL(url),1000);
});
window.addEventListener('storage', event => {
  if (event.key === storageKey()) { loadAccount(); render(); }
});
loadAccount(); seedDemo(); $('limit-price').value = quotes[symbol].price.toFixed(2); render();
setInterval(async () => {
  if (mode === 'demo') {
    for (const asset of SYMBOLS) {
      const price = simulatedPrice(asset, Date.now());
      appendQuote(asset,{price,bid:price*.9999,ask:price*1.0001,time:Date.now()});
    }
    await processLimits();
  } else if (Date.now()-lastPoll >= 10000) {
    lastPoll = Date.now(); refreshLive();
  }
  render();
},2000);
