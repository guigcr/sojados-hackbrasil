export const SYMBOLS = ['BTC', 'ETH', 'SOL', 'AVAX'];
export const FEE = 0.001;
export const SLIPPAGE = 0.0002;
const EPSILON = 1e-8;

export function createPaperEngine({ symbols = SYMBOLS, wholeUnits = false, currency = 'USD', assetLabel = 'crypto' } = {}) {

function newAccount() {
  return { version: 1, cash: 100000, positions: {}, orders: [], fills: [], realized: 0, fees: 0 };
}

function validateAccount(account) {
  if (!account || account.version !== 1 || !Number.isFinite(account.cash) || account.cash < -EPSILON
    || !Number.isFinite(account.realized) || !Number.isFinite(account.fees)
    || !account.positions || !Array.isArray(account.orders) || !Array.isArray(account.fills)) {
    throw new Error('Saved account is invalid. Export or reset it before trading.');
  }
  for (const [symbol, position] of Object.entries(account.positions)) {
    if (!symbols.includes(symbol) || !Number.isFinite(position.quantity) || position.quantity < 0
      || (wholeUnits && !Number.isSafeInteger(position.quantity))
      || !Number.isFinite(position.cost) || position.cost < 0) throw new Error('Invalid saved position.');
  }
  for (const order of account.orders) validateOrder(order);
  return account;
}

function validateOrder(order) {
  if (!symbols.includes(order.symbol) || !['buy', 'sell'].includes(order.side)
    || !['market', 'limit'].includes(order.type)
    || !Number.isFinite(order.quantity) || order.quantity < 0.00000001
    || (wholeUnits && !Number.isSafeInteger(order.quantity))
    || (order.type === 'limit' && (!Number.isFinite(order.limit) || order.limit <= 0))) {
    throw new Error('Enter a valid asset, quantity, and price.');
  }
}

function availableCash(account) {
  return account.cash - account.orders.filter(order => order.side === 'buy')
    .reduce((total, order) => total + order.quantity * order.limit * (1 + FEE), 0);
}

function availableQuantity(account, symbol) {
  return (account.positions[symbol]?.quantity || 0) - account.orders
    .filter(order => order.side === 'sell' && order.symbol === symbol)
    .reduce((total, order) => total + order.quantity, 0);
}

function freshQuote(quote, now = Date.now()) {
  return quote && Number.isFinite(quote.bid) && Number.isFinite(quote.ask)
    && quote.bid > 0 && quote.ask >= quote.bid && Number.isFinite(quote.time)
    && now - quote.time <= 25000 && now >= quote.time;
}

function executionPrice(order, quote) {
  if (order.type === 'limit') return order.side === 'buy' ? quote.ask : quote.bid;
  return order.side === 'buy' ? quote.ask * (1 + SLIPPAGE) : quote.bid * (1 - SLIPPAGE);
}

function fill(account, order, price, now) {
  const value = order.quantity * price;
  const fee = value * FEE;
  const position = account.positions[order.symbol] || { quantity: 0, cost: 0 };
  let realized = 0;
  if (order.side === 'buy') {
    account.cash -= value + fee;
    position.cost += value + fee;
    position.quantity += order.quantity;
  } else {
    const cost = position.cost * order.quantity / position.quantity;
    account.cash += value - fee;
    realized = value - fee - cost;
    position.cost = Math.max(0, position.cost - cost);
    position.quantity = Math.max(0, position.quantity - order.quantity);
    account.realized += realized;
  }
  account.positions[order.symbol] = position;
  account.fees += fee;
  account.fills.unshift({ ...order, price, fee, realized, filledAt: now });
}

function placeOrder(input, order, quote, now = Date.now()) {
  validateAccount(input);
  validateOrder(order);
  if (!freshQuote(quote, now)) throw new Error('Price feed is stale. Wait for a fresh quote.');
  const account = structuredClone(input);
  const price = order.type === 'limit' ? order.limit : executionPrice(order, quote);
  if (order.side === 'buy' && order.quantity * price * (1 + FEE) > availableCash(account) + EPSILON) {
    throw new Error(`Insufficient available ${currency}, including fees and reserved orders.`);
  }
  if (order.side === 'sell' && order.quantity > availableQuantity(account, order.symbol) + EPSILON) {
    throw new Error(`Insufficient available ${assetLabel}. This account supports spot positions.`);
  }
  if (order.type === 'market') fill(account, order, price, now);
  else {
    account.orders.push(order);
    return matchOrders(account, { [order.symbol]: quote }, now);
  }
  return account;
}

function matchOrders(input, quotes, now = Date.now()) {
  const account = structuredClone(input);
  const pending = [];
  for (const order of account.orders) {
    const quote = quotes[order.symbol];
    if (!freshQuote(quote, now)) { pending.push(order); continue; }
    const crossed = order.side === 'buy' ? quote.ask <= order.limit : quote.bid >= order.limit;
    if (crossed) fill(account, order, executionPrice(order, quote), now);
    else pending.push(order);
  }
  account.orders = pending;
  return account;
}

function cancelOrder(input, id) {
  const account = structuredClone(input);
  account.orders = account.orders.filter(order => order.id !== id);
  return account;
}

 return { newAccount, validateAccount, availableCash, availableQuantity, freshQuote, placeOrder, matchOrders, cancelOrder };
}

export const {
 newAccount, validateAccount, availableCash, availableQuantity, freshQuote,
 placeOrder, matchOrders, cancelOrder,
} = createPaperEngine();
