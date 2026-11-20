// Price-only baseline. Predictions and realized outcomes remain separate records.
export const FIAGRO_MODEL = 'fiagro-frequency-v1';
export const HORIZONS = {
 '1m': {bars:1, interval:'minute', label:'Next 1-minute bar'},
 '5m': {bars:5, interval:'minute', label:'Next 5 consecutive minute bars'},
 '1d': {bars:1, interval:'daily', label:'Next observed session'},
 '5d': {bars:5, interval:'daily', label:'Next 5 observed sessions'},
};
export function archivedDailyPoints(rows, now=Date.now()) {
 const unique = new Map();
 for (const row of Array.isArray(rows) ? rows : []) {
  if (!Array.isArray(row) || !/^\d{8}$/.test(row[0]) || !Number.isFinite(row[4]) || row[4]<=0) continue;
  const day=row[0].slice(0,4)+'-'+row[0].slice(4,6)+'-'+row[0].slice(6,8),time=Date.parse(day+'T23:59:59.999Z');
  if (!Number.isFinite(time) || new Date(time).toISOString().slice(0,10)!==day || time>now) continue;
  unique.set(time,{time,close:row[4],volume:Number.isFinite(row[5])?row[5]:null});
 }
 return [...unique.values()].sort((a,b)=>a.time-b.time);
}
const finite = Number.isFinite;
const direction = value => value > 1e-10 ? 'up' : value < -1e-10 ? 'down' : 'flat';
const marketFormatter = new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo',year:'numeric',month:'2-digit',day:'2-digit'});
const marketDate = time => marketFormatter.format(new Date(time));

export function comparablePath(points, start, horizon) {
 const config = HORIZONS[horizon];
 if (!config || start < 0 || start + config.bars >= points.length) return false;
 for (let i = start + 1; i <= start + config.bars; i++) {
  const gap = points[i].time - points[i-1].time;
  if (config.interval === 'minute') {
   if (gap !== 60_000 || marketDate(points[i].time) !== marketDate(points[i-1].time)) return false;
  } else if (gap < 20 * 3600_000 || gap > 7 * 86400_000) return false;
 }
 return true;
}

function quantile(values, probability) {
 const sorted = [...values].sort((a,b) => a-b), i = (sorted.length-1)*probability;
 return sorted[Math.floor(i)] + (sorted[Math.ceil(i)]-sorted[Math.floor(i)])*(i-Math.floor(i));
}

export function forecastAt(points, index, symbol, horizon) {
 const config = HORIZONS[horizon];
 if (!config || index < config.bars || !points[index]) return null;
 const samples = [];
 // Only labels whose end is already observed at this decision may enter training.
 for (let j = index-config.bars; j >= 0 && samples.length < 60; j--) {
  if (comparablePath(points,j,horizon)) samples.push({value:points[j+config.bars].close/points[j].close-1, end:points[j+config.bars].time});
 }
 if (samples.length < 40) return null;
 const returns = samples.map(sample => sample.value);
 const counts = {up:0,down:0,flat:0};
 for (const value of returns) counts[direction(value)]++;
 const probabilities = Object.fromEntries(Object.entries(counts).map(([key,n]) => [key,(n+1)/(returns.length+3)]));
 const ordered = Object.entries(probabilities).sort((a,b) => b[1]-a[1]);
 const side = ordered[0][1] === ordered[1][1] ? 'mixed' : ordered[0][0];
 const base = points[index];
 return {id:`${FIAGRO_MODEL}:${symbol}:${horizon}:${base.time}`,model:FIAGRO_MODEL,symbol,horizon,
  baseTime:base.time,cutoff:new Date(base.time).toISOString(),basePrice:base.close,
  targetTime:config.interval === 'minute' ? base.time+config.bars*60_000 : null,
  expectedPrice:base.close*(1+returns.reduce((sum,value) => sum+value,0)/returns.length),
  lower:base.close*(1+quantile(returns,.1)),upper:base.close*(1+quantile(returns,.9)),
  probabilities,direction:side,estimateCalibrated:false,trainingSamples:returns.length,
  trainingLastTime:Math.max(...samples.map(sample => sample.end)),
  status:'pending',origin:'reconstructed'};
}

export function resolveForecast(record, points) {
 // A scored outcome is immutable when the provider later revises its history.
 if (record.status === 'resolved' || record.status === 'unscored') return record;
 const index = points.findIndex(point => point.time === record.baseTime);
 const config = HORIZONS[record.horizon];
 if (index<0 && points.length && points[0].time>record.baseTime) return {...record,status:'unscored',reason:'Outside the provider history window'};
 if (index < 0 || !config || index+config.bars >= points.length) return record;
 const observed = points[index+config.bars];
 if (!comparablePath(points,index,record.horizon)) return {...record,status:'unscored',reason:'Missing comparable bars or a session gap'};
 // A historical rebuild cannot evaluate a captured forecast made after its target.
 if (record.origin === 'captured' && record.capturedAt >= observed.time) return {...record,status:'unscored',reason:'Outcome predates capture'};
 const realizedDirection = direction(observed.close/record.basePrice-1);
 return {...record,status:'resolved',observedAt:observed.time,actualPrice:observed.close,realizedDirection,
  directionCorrect:record.direction === 'mixed' ? null : record.direction === realizedDirection};
}

export function predictionSeries(points, symbol, horizon, limit=160) {
 const rows = [];
 for (let i = Math.max(0,points.length-limit-1); i < points.length; i++) {
  const record = forecastAt(points,i,symbol,horizon);
  if (record) rows.push(resolveForecast(record,points));
 }
 return rows.slice(-limit);
}

export function predictionStats(records) {
 const scored = records.filter(row => row.status === 'resolved' && row.direction !== 'mixed');
 const active = scored.filter(row => ['up','down'].includes(row.direction));
 const wins = active.filter(row => row.directionCorrect).length;
 return {directionalN:active.length,directionalWins:wins,directionalRate:active.length ? wins/active.length : null,
  allClassN:scored.length,allClassRate:scored.length ? scored.filter(row => row.directionCorrect).length/scored.length : null,
  flatCalls:scored.filter(row => row.direction === 'flat').length,
  pending:records.filter(row => row.status === 'pending').length};
}

export function cleanCaptures(value, now=Date.now()) {
 const unique = new Map();
 for (const row of (Array.isArray(value) ? value : []).slice(-1000)) {
  if (!row || row.model !== FIAGRO_MODEL || !/^[A-Z0-9]{4}11$/.test(row.symbol || '') || !Object.hasOwn(HORIZONS,row.horizon)
   || !finite(row.baseTime) || !finite(row.capturedAt) || row.capturedAt < row.baseTime || row.capturedAt > now+1000
   || !['up','down','flat','mixed'].includes(row.direction) || !['pending','resolved','unscored'].includes(row.status)
   || ![row.basePrice,row.expectedPrice,row.lower,row.upper].every(value => finite(value) && value>0)
   || !['up','down','flat'].every(key => finite(row.probabilities?.[key]) && row.probabilities[key]>=0 && row.probabilities[key]<=1)
   || Math.abs(Object.values(row.probabilities).reduce((a,b)=>a+b,0)-1)>1e-6
   || row.id !== `${FIAGRO_MODEL}:${row.symbol}:${row.horizon}:${row.baseTime}`) continue;
  if (row.status === 'resolved' && (!finite(row.observedAt) || row.observedAt<=row.capturedAt || !finite(row.actualPrice) || row.actualPrice<=0)) continue;
  if (!unique.has(row.id)) unique.set(row.id,{...row,origin:'captured'});
 }
 return [...unique.values()].sort((a,b)=>a.capturedAt-b.capturedAt).slice(-1000);
}

export function captureSnapshot(stored, data, now=Date.now()) {
 let records = cleanCaptures(stored,now).map(row => row.symbol === data.symbol && row.horizon === data.horizon ? resolveForecast(row,data.points) : row);
 const current = data.latest;
 if (data.captureEligible && data.mode === 'snapshot' && current && current.status === 'pending'
  && current.baseTime<=now && (!current.targetTime || current.targetTime>now) && !records.some(row=>row.id===current.id)) {
  records.push({...current,origin:'captured',capturedAt:now,source:data.source,dataMode:data.mode});
 }
 return records.slice(-1000);
}
