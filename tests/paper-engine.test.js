import { test } from 'node:test';
import assert from 'node:assert/strict';
import { newAccount, placeOrder, matchOrders, cancelOrder, availableCash, availableQuantity, freshQuote, createPaperEngine } from '../src/lib/paper-engine.js';

const now = 100000;
const quote = { bid: 99, ask: 100, time: now };
const order = overrides => ({ id: 'test', symbol: 'BTC', side: 'buy', type: 'market', quantity: 10, ...overrides });
const near = (actual, expected) => assert.ok(Math.abs(actual-expected)<1e-7, `${actual} != ${expected}`);

test('market buys include slippage and fees; selling realizes correct net P&L', () => {
  const bought = placeOrder(newAccount(), order({}), quote, now);
  near(bought.cash, 100000 - 1000.2 * 1.001);
  near(bought.positions.BTC.cost, 1000.2 * 1.001);
  const sold = placeOrder(bought, order({ side: 'sell' }), quote, now);
  near(sold.positions.BTC.quantity, 0);
  near(sold.positions.BTC.cost, 0);
  near(sold.realized, 990 * .9998 * .999 - 1000.2 * 1.001);
  near(sold.cash, 100000 + sold.realized);
  assert.equal(newAccount().cash, 100000);
});

test('limit buys reserve funds and cancel releases them', () => {
  const account = placeOrder(newAccount(), order({ type: 'limit', limit: 90, quantity: 1000 }), quote, now);
  near(availableCash(account), 9910);
  assert.throws(() => placeOrder(account, order({ quantity: 100 }), quote, now), /Insufficient/);
  const canceled = cancelOrder(account, 'test');
  near(availableCash(canceled), 100000);
  assert.equal(account.orders.length, 1);
});

test('limit matches get price improvement and fill exactly once', () => {
  const pending = placeOrder(newAccount(), order({ type: 'limit', limit: 90 }), quote, now);
  const filled = matchOrders(pending, { BTC: { bid: 88, ask: 89, time: now } }, now);
  near(filled.cash, 100000 - 890 * 1.001);
  assert.equal(filled.orders.length, 0);
  assert.equal(filled.fills.length, 1);
  assert.equal(matchOrders(filled, { BTC: quote }, now).fills.length, 1);
});

test('sell orders reserve holdings and forbid uncovered selling', () => {
  const bought = placeOrder(newAccount(),order({}),quote,now);
  const pending = placeOrder(bought,order({side:'sell',type:'limit',limit:110,quantity:8}),quote,now);
  near(availableQuantity(pending,'BTC'),2);
  assert.throws(()=>placeOrder(pending,order({side:'sell',quantity:3}),quote,now),/Insufficient/);
  const filled = matchOrders(pending,{BTC:{bid:111,ask:112,time:now}},now);
  near(filled.positions.BTC.quantity,2);
  near(filled.positions.BTC.cost,bought.positions.BTC.cost*.2);
});

test('stale and invalid prices cannot execute orders', () => {
  assert.equal(freshQuote({...quote,time:now-26000},now),false);
  assert.equal(freshQuote({...quote,ask:98},now),false);
  assert.throws(()=>placeOrder(newAccount(),order({}),{...quote,time:0},now),/stale/);
  for(const quantity of [NaN,Infinity,0,-1]) assert.throws(()=>placeOrder(newAccount(),order({quantity}),quote,now));
  const pending = placeOrder(newAccount(),order({type:'limit',limit:90}),quote,now);
  assert.equal(matchOrders(pending,{BTC:{bid:88,ask:89,time:0}},now).orders.length,1);
});


test('Fiagro engine keeps BRL accounts separate and enforces whole fund units', () => {
  const funds = createPaperEngine({ symbols: ['KNCA11'], wholeUnits: true, currency: 'BRL', assetLabel: 'fund units' });
  const buy = order({ symbol: 'KNCA11', quantity: 10 });
  const account = funds.placeOrder(funds.newAccount(), buy, quote, now);
  assert.equal(account.positions.KNCA11.quantity, 10);
  assert.throws(() => placeOrder(account, order({}), quote, now));
  assert.throws(() => funds.placeOrder(account, { ...buy, quantity: 1.5 }, quote, now));
  assert.throws(() => funds.placeOrder(account, order({}), quote, now));
  const restored = funds.validateAccount(JSON.parse(JSON.stringify(account)));
  near(restored.cash, account.cash);
  const invalid = structuredClone(account);
  invalid.positions.KNCA11.quantity = 0.5;
  assert.throws(() => funds.validateAccount(invalid));
});

test('Fiagro limit orders retain reservations until a qualifying replay close', () => {
  const funds = createPaperEngine({ symbols: ['KNCA11'], wholeUnits: true, currency: 'BRL' });
  const pending = funds.placeOrder(funds.newAccount(), order({ symbol: 'KNCA11', type: 'limit', limit: 90 }), quote, now);
  assert.equal(pending.orders.length, 1);
  near(funds.availableCash(pending), 100000 - 900 * 1.001);
  const matched = funds.matchOrders(pending, { KNCA11: { bid: 88, ask: 89, time: now } }, now);
  assert.equal(matched.orders.length, 0);
  assert.equal(matched.positions.KNCA11.quantity, 10);
  const again = funds.matchOrders(matched, { KNCA11: { bid: 88, ask: 89, time: now } }, now);
  assert.equal(again.fills.length, 1);
});
