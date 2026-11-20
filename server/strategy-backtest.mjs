const feeRate = 0.001;
export const startingCash = 100000;

export async function backtest(bars, signal) {
 let cash = startingCash, shares = 0, peak = startingCash, maxDrawdown = 0;
 let target = 0;
 const equity = [], trades = [];
 for (const [i, bar] of bars.entries()) {
  if (i > 0) {
   const total = cash + shares * bar.open;
   const difference = target * total - shares * bar.open;
   const amount = difference >= 0
    ? Math.min(difference / (1 + target * feeRate), cash / (1 + feeRate))
    : difference / (1 - target * feeRate);
   if (Math.abs(amount) >= 0.01) {
    const fee = Math.abs(amount) * feeRate;
    cash -= amount + fee;
    shares += amount / bar.open;
    trades.push({ date:bar.date, side:amount>0?'Buy':'Sell', price:bar.open, quantity:Math.abs(amount)/bar.open, fee });
   }
  }
  const value = cash + shares * bar.close;
  peak = Math.max(peak, value);
  maxDrawdown = Math.max(maxDrawdown, 1 - value / peak);
  equity.push({date:bar.date,value});
  target = await signal(bar);
  if (!Number.isFinite(target) || target < 0 || target > 1) throw new Error('Strategy must return a number between 0 and 1.');
 }
 return { initial:startingCash, final:equity.at(-1).value, maxDrawdown, equity, trades };
}
