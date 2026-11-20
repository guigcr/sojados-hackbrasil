import type {
  BacktestPoint,
  Commodity,
  CommodityInfo,
  FeatureImportance,
  ForecastPoint,
  ModelId,
  ModelInfo,
  ModelMetrics,
  PricePoint,
  StateData,
} from './types';

export const COMMODITIES: Record<Commodity, CommodityInfo> = {
  soja: {
    id: 'soja',
    name: 'Soja',
    unit: 'R$/saca 60 kg',
    contract: 'B3 SJC',
    market: 'Indicador Paranaguá (PR)',
  },
  milho: {
    id: 'milho',
    name: 'Milho',
    unit: 'R$/saca 60 kg',
    contract: 'B3 CCM',
    market: 'Indicador Campinas (SP)',
  },
};

export const MODELS: ModelInfo[] = [
  {
    id: 'ensemble',
    name: 'Ensemble Híbrido',
    short: 'Ensemble',
    family: 'Híbrido',
    description:
      'Combina as previsões dos modelos econométricos e de ML com pesos otimizados por validação cruzada temporal.',
    strengths: ['Menor erro médio', 'Robusto a quebras estruturais', 'Intervalos mais estreitos'],
  },
  {
    id: 'arima',
    name: 'ARIMA',
    short: 'ARIMA',
    family: 'Econométrico',
    description: 'Modelo autorregressivo integrado de médias móveis, baseado apenas no histórico da série.',
    strengths: ['Interpretável', 'Baseline clássico', 'Rápido de estimar'],
  },
  {
    id: 'sarimax',
    name: 'SARIMAX',
    short: 'SARIMAX',
    family: 'Econométrico',
    description: 'ARIMA sazonal com variáveis exógenas (câmbio, CBOT, clima), captando o ciclo de safra.',
    strengths: ['Captura sazonalidade da safra', 'Usa variáveis exógenas', 'Coeficientes interpretáveis'],
  },
  {
    id: 'var',
    name: 'VAR',
    short: 'VAR',
    family: 'Econométrico',
    description: 'Vetor autorregressivo que modela conjuntamente preços, câmbio e cotações internacionais.',
    strengths: ['Relações dinâmicas entre séries', 'Funções impulso-resposta', 'Causalidade de Granger'],
  },
  {
    id: 'rf',
    name: 'Random Forest',
    short: 'R. Forest',
    family: 'Machine Learning',
    description: 'Conjunto de árvores de decisão treinado com defasagens e indicadores de mercado.',
    strengths: ['Não-linearidades', 'Pouco ajuste de hiperparâmetros', 'Importância de variáveis'],
  },
  {
    id: 'xgboost',
    name: 'XGBoost',
    short: 'XGBoost',
    family: 'Machine Learning',
    description: 'Gradient boosting com features de defasagem, médias móveis, câmbio, clima e exportações.',
    strengths: ['Alta precisão', 'Explicável via SHAP', 'Lida bem com muitas features'],
  },
  {
    id: 'lstm',
    name: 'LSTM',
    short: 'LSTM',
    family: 'Machine Learning',
    description: 'Rede neural recorrente que aprende padrões de longo prazo na sequência de preços.',
    strengths: ['Dependências de longo prazo', 'Multivariada', 'Aprende padrões complexos'],
  },
];

export const MODEL_COLORS: Record<ModelId, string> = {
  ensemble: '#1f8a5b',
  arima: '#d3c99d',
  sarimax: '#8a7d4a',
  var: '#b5a35e',
  rf: '#a3c4ad',
  xgboost: '#56906b',
  lstm: '#2f5d8a',
};

const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];

function mulberry32(seed: number) {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussian(rand: () => number) {
  const u = Math.max(rand(), 1e-9);
  const v = rand();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

function monthLabel(year: number, month: number) {
  return `${MONTHS[month]}/${String(year).slice(2)}`;
}

function addMonths(year: number, month: number, n: number) {
  const total = year * 12 + month + n;
  return { year: Math.floor(total / 12), month: total % 12 };
}

const LAST = { year: 2026, month: 9 }; // out/2026 = último dado observado
const HISTORY_MONTHS = 36;

const PROFILE: Record<Commodity, { base: number; trend: number; amp: number; low: number; vol: number }> = {
  soja: { base: 124, trend: 0.0025, amp: 6.5, low: 2, vol: 0.022 },
  milho: { base: 58, trend: 0.003, amp: 5, low: 6, vol: 0.03 },
};

function seasonal(c: Commodity, month: number) {
  const p = PROFILE[c];
  return -p.amp * Math.cos((2 * Math.PI * (month - p.low)) / 12);
}

function structural(c: Commodity, t: number, month: number) {
  const p = PROFILE[c];
  return p.base * (1 + p.trend * t) + seasonal(c, month);
}

const historyCache: Partial<Record<Commodity, PricePoint[]>> = {};

export function getHistory(c: Commodity): PricePoint[] {
  if (historyCache[c]) return historyCache[c]!;
  const rand = mulberry32(c === 'soja' ? 42 : 7);
  const p = PROFILE[c];
  const out: PricePoint[] = [];
  let shock = 0;
  for (let i = HISTORY_MONTHS - 1; i >= 0; i--) {
    const { year, month } = addMonths(LAST.year, LAST.month, -i);
    const t = HISTORY_MONTHS - 1 - i;
    shock = 0.7 * shock + gaussian(rand) * p.vol * p.base;
    const price = structural(c, t, month) + shock;
    out.push({
      date: `${year}-${String(month + 1).padStart(2, '0')}-01`,
      label: monthLabel(year, month),
      price: round(price),
    });
  }
  historyCache[c] = out;
  return out;
}

const MODEL_PARAMS: Record<ModelId, { bias: number; sigma: number; seed: number }> = {
  ensemble: { bias: 0.0, sigma: 0.018, seed: 1 },
  arima: { bias: -0.002, sigma: 0.034, seed: 2 },
  sarimax: { bias: 0.001, sigma: 0.026, seed: 3 },
  var: { bias: 0.002, sigma: 0.029, seed: 4 },
  rf: { bias: -0.001, sigma: 0.025, seed: 5 },
  xgboost: { bias: 0.0015, sigma: 0.021, seed: 6 },
  lstm: { bias: 0.003, sigma: 0.023, seed: 7 },
};

export function getForecast(c: Commodity, model: ModelId, horizon: number): ForecastPoint[] {
  const hist = getHistory(c);
  const last = hist[hist.length - 1].price;
  const lastStruct = structural(c, HISTORY_MONTHS - 1, LAST.month);
  const gap = last - lastStruct;
  const mp = MODEL_PARAMS[model];
  const rand = mulberry32(mp.seed * 100 + (c === 'soja' ? 1 : 2));
  const out: ForecastPoint[] = [];
  for (let h = 1; h <= horizon; h++) {
    const { year, month } = addMonths(LAST.year, LAST.month, h);
    const t = HISTORY_MONTHS - 1 + h;
    const base = structural(c, t, month) + gap * Math.pow(0.75, h);
    const mean = base * (1 + mp.bias * h) + gaussian(rand) * 0.004 * base;
    const sd = mp.sigma * base * Math.sqrt(h);
    out.push({
      date: `${year}-${String(month + 1).padStart(2, '0')}-01`,
      label: monthLabel(year, month),
      mean: round(mean),
      lower: round(mean - 1.96 * sd),
      upper: round(mean + 1.96 * sd),
    });
  }
  return out;
}

const METRICS: Record<Commodity, ModelMetrics[]> = {
  soja: [
    { model: 'ensemble', mape: 2.9, rmse: 4.6, mae: 3.6, r2: 0.93, directional: 78 },
    { model: 'xgboost', mape: 3.4, rmse: 5.3, mae: 4.2, r2: 0.91, directional: 74 },
    { model: 'lstm', mape: 3.7, rmse: 5.8, mae: 4.6, r2: 0.89, directional: 72 },
    { model: 'sarimax', mape: 3.9, rmse: 6.0, mae: 4.8, r2: 0.88, directional: 70 },
    { model: 'rf', mape: 4.1, rmse: 6.3, mae: 5.0, r2: 0.87, directional: 69 },
    { model: 'var', mape: 4.4, rmse: 6.7, mae: 5.4, r2: 0.85, directional: 66 },
    { model: 'arima', mape: 5.2, rmse: 7.9, mae: 6.3, r2: 0.80, directional: 61 },
  ],
  milho: [
    { model: 'ensemble', mape: 3.8, rmse: 2.9, mae: 2.3, r2: 0.91, directional: 76 },
    { model: 'xgboost', mape: 4.3, rmse: 3.3, mae: 2.6, r2: 0.89, directional: 73 },
    { model: 'sarimax', mape: 4.6, rmse: 3.5, mae: 2.8, r2: 0.87, directional: 71 },
    { model: 'lstm', mape: 4.8, rmse: 3.6, mae: 2.9, r2: 0.86, directional: 70 },
    { model: 'rf', mape: 5.0, rmse: 3.8, mae: 3.0, r2: 0.85, directional: 67 },
    { model: 'var', mape: 5.5, rmse: 4.1, mae: 3.3, r2: 0.82, directional: 64 },
    { model: 'arima', mape: 6.4, rmse: 4.8, mae: 3.9, r2: 0.77, directional: 59 },
  ],
};

export function getMetrics(c: Commodity): ModelMetrics[] {
  return METRICS[c];
}

const FEATURES: Record<Commodity, FeatureImportance[]> = {
  soja: [
    { feature: 'Soja CBOT (Chicago)', source: 'CME Group', importance: 0.31 },
    { feature: 'Câmbio USD/BRL', source: 'Banco Central', importance: 0.24 },
    { feature: 'Exportações (China)', source: 'Comex Stat', importance: 0.14 },
    { feature: 'Precipitação MT/PR', source: 'INMET', importance: 0.11 },
    { feature: 'Estoques finais', source: 'CONAB / USDA', importance: 0.09 },
    { feature: 'Petróleo Brent', source: 'EIA', importance: 0.06 },
    { feature: 'Taxa Selic', source: 'Banco Central', importance: 0.05 },
  ],
  milho: [
    { feature: 'Câmbio USD/BRL', source: 'Banco Central', importance: 0.22 },
    { feature: 'Milho CBOT (Chicago)', source: 'CME Group', importance: 0.21 },
    { feature: 'Precipitação safrinha', source: 'INMET', importance: 0.18 },
    { feature: 'Demanda etanol de milho', source: 'UNEM', importance: 0.13 },
    { feature: 'Estoques finais', source: 'CONAB', importance: 0.11 },
    { feature: 'Frete rodoviário', source: 'ESALQ-LOG', importance: 0.09 },
    { feature: 'Exportações', source: 'Comex Stat', importance: 0.06 },
  ],
};

export function getFeatureImportance(c: Commodity): FeatureImportance[] {
  return FEATURES[c];
}

export function getBacktest(c: Commodity): BacktestPoint[] {
  const hist = getHistory(c).slice(-12);
  const metrics = METRICS[c];
  return hist.map((p, i) => {
    const row: BacktestPoint = { label: p.label, real: p.price };
    for (const m of metrics) {
      const rand = mulberry32(i * 31 + m.model.length * 7 + (c === 'soja' ? 3 : 9) + m.mape * 10);
      row[m.model] = round(p.price * (1 + gaussian(rand) * (m.mape / 100) * 0.9));
    }
    return row;
  });
}

export const STATES: StateData[] = [
  { uf: 'MT', name: 'Mato Grosso', region: 'Centro-Oeste', production: { soja: 44.1, milho: 49.6 }, localPrice: { soja: 118.4, milho: 49.8 }, expectedChange: { soja: 4.2, milho: 6.1 }, hub: 'Sorriso' },
  { uf: 'PR', name: 'Paraná', region: 'Sul', production: { soja: 21.8, milho: 16.9 }, localPrice: { soja: 131.2, milho: 61.5 }, expectedChange: { soja: 3.1, milho: 4.8 }, hub: 'Cascavel' },
  { uf: 'GO', name: 'Goiás', region: 'Centro-Oeste', production: { soja: 18.7, milho: 12.8 }, localPrice: { soja: 124.6, milho: 55.2 }, expectedChange: { soja: 3.8, milho: 5.4 }, hub: 'Rio Verde' },
  { uf: 'RS', name: 'Rio Grande do Sul', region: 'Sul', production: { soja: 15.2, milho: 4.9 }, localPrice: { soja: 129.8, milho: 63.0 }, expectedChange: { soja: 2.4, milho: 3.9 }, hub: 'Passo Fundo' },
  { uf: 'MS', name: 'Mato Grosso do Sul', region: 'Centro-Oeste', production: { soja: 14.3, milho: 11.6 }, localPrice: { soja: 123.1, milho: 53.7 }, expectedChange: { soja: 3.6, milho: 5.7 }, hub: 'Dourados' },
  { uf: 'BA', name: 'Bahia', region: 'Nordeste', production: { soja: 8.2, milho: 3.1 }, localPrice: { soja: 121.9, milho: 57.4 }, expectedChange: { soja: 3.9, milho: 4.1 }, hub: 'Luís Eduardo Magalhães' },
  { uf: 'MG', name: 'Minas Gerais', region: 'Sudeste', production: { soja: 8.0, milho: 7.9 }, localPrice: { soja: 125.7, milho: 60.1 }, expectedChange: { soja: 3.3, milho: 4.4 }, hub: 'Uberlândia' },
  { uf: 'SP', name: 'São Paulo', region: 'Sudeste', production: { soja: 4.3, milho: 4.2 }, localPrice: { soja: 128.9, milho: 64.3 }, expectedChange: { soja: 2.9, milho: 3.6 }, hub: 'Campinas' },
  { uf: 'TO', name: 'Tocantins', region: 'Norte', production: { soja: 5.1, milho: 1.6 }, localPrice: { soja: 119.6, milho: 52.4 }, expectedChange: { soja: 4.4, milho: 5.0 }, hub: 'Palmas' },
  { uf: 'MA', name: 'Maranhão', region: 'Nordeste', production: { soja: 4.2, milho: 2.4 }, localPrice: { soja: 120.3, milho: 54.6 }, expectedChange: { soja: 4.0, milho: 4.6 }, hub: 'Balsas' },
  { uf: 'PI', name: 'Piauí', region: 'Nordeste', production: { soja: 3.6, milho: 2.6 }, localPrice: { soja: 119.9, milho: 54.1 }, expectedChange: { soja: 4.1, milho: 4.7 }, hub: 'Uruçuí' },
  { uf: 'SC', name: 'Santa Catarina', region: 'Sul', production: { soja: 2.9, milho: 2.6 }, localPrice: { soja: 130.4, milho: 66.2 }, expectedChange: { soja: 2.6, milho: 3.4 }, hub: 'Chapecó' },
  { uf: 'PA', name: 'Pará', region: 'Norte', production: { soja: 2.8, milho: 1.2 }, localPrice: { soja: 117.8, milho: 51.3 }, expectedChange: { soja: 4.6, milho: 5.2 }, hub: 'Paragominas' },
  { uf: 'RO', name: 'Rondônia', region: 'Norte', production: { soja: 2.2, milho: 1.3 }, localPrice: { soja: 116.9, milho: 50.2 }, expectedChange: { soja: 4.7, milho: 5.5 }, hub: 'Vilhena' },
  { uf: 'DF', name: 'Distrito Federal', region: 'Centro-Oeste', production: { soja: 0.3, milho: 0.4 }, localPrice: { soja: 124.0, milho: 56.0 }, expectedChange: { soja: 3.5, milho: 4.9 }, hub: 'Brasília' },
  { uf: 'RR', name: 'Roraima', region: 'Norte', production: { soja: 0.3, milho: 0.1 }, localPrice: { soja: 115.2, milho: 52.0 }, expectedChange: { soja: 4.8, milho: 5.0 }, hub: 'Boa Vista' },
  { uf: 'AP', name: 'Amapá', region: 'Norte', production: { soja: 0.05, milho: 0.02 }, localPrice: { soja: 114.8, milho: 53.0 }, expectedChange: { soja: 4.5, milho: 4.8 }, hub: 'Macapá' },
  { uf: 'AM', name: 'Amazonas', region: 'Norte', production: { soja: 0.02, milho: 0.03 }, localPrice: { soja: 114.0, milho: 54.0 }, expectedChange: { soja: 4.3, milho: 4.6 }, hub: 'Humaitá' },
  { uf: 'AC', name: 'Acre', region: 'Norte', production: { soja: 0.02, milho: 0.08 }, localPrice: { soja: 113.5, milho: 53.5 }, expectedChange: { soja: 4.2, milho: 4.4 }, hub: 'Rio Branco' },
  { uf: 'CE', name: 'Ceará', region: 'Nordeste', production: { soja: 0.0, milho: 0.5 }, localPrice: { soja: 0, milho: 62.0 }, expectedChange: { soja: 0, milho: 3.8 }, hub: 'Fortaleza' },
  { uf: 'RN', name: 'Rio Grande do Norte', region: 'Nordeste', production: { soja: 0.0, milho: 0.05 }, localPrice: { soja: 0, milho: 63.0 }, expectedChange: { soja: 0, milho: 3.5 }, hub: 'Natal' },
  { uf: 'PB', name: 'Paraíba', region: 'Nordeste', production: { soja: 0.0, milho: 0.07 }, localPrice: { soja: 0, milho: 63.5 }, expectedChange: { soja: 0, milho: 3.4 }, hub: 'Campina Grande' },
  { uf: 'PE', name: 'Pernambuco', region: 'Nordeste', production: { soja: 0.0, milho: 0.1 }, localPrice: { soja: 0, milho: 64.0 }, expectedChange: { soja: 0, milho: 3.3 }, hub: 'Petrolina' },
  { uf: 'AL', name: 'Alagoas', region: 'Nordeste', production: { soja: 0.0, milho: 0.04 }, localPrice: { soja: 0, milho: 64.2 }, expectedChange: { soja: 0, milho: 3.2 }, hub: 'Arapiraca' },
  { uf: 'SE', name: 'Sergipe', region: 'Nordeste', production: { soja: 0.0, milho: 0.8 }, localPrice: { soja: 0, milho: 61.8 }, expectedChange: { soja: 0, milho: 3.7 }, hub: 'Carira' },
  { uf: 'ES', name: 'Espírito Santo', region: 'Sudeste', production: { soja: 0.0, milho: 0.06 }, localPrice: { soja: 0, milho: 65.0 }, expectedChange: { soja: 0, milho: 3.1 }, hub: 'Vitória' },
  { uf: 'RJ', name: 'Rio de Janeiro', region: 'Sudeste', production: { soja: 0.0, milho: 0.02 }, localPrice: { soja: 0, milho: 66.0 }, expectedChange: { soja: 0, milho: 3.0 }, hub: 'Campos' },
];

/** Posições [coluna, linha] do mapa em grade do Brasil. */
export const TILE_POSITIONS: Record<string, [number, number]> = {
  RR: [1, 0], AP: [3, 0],
  AM: [1, 1], PA: [2, 1], MA: [3, 1], CE: [4, 1], RN: [5, 1],
  AC: [0, 2], RO: [1, 2], TO: [2, 2], PI: [3, 2], PE: [4, 2], PB: [5, 2],
  MT: [1, 3], GO: [2, 3], BA: [3, 3], SE: [4, 3], AL: [5, 3],
  MS: [1, 4], DF: [2, 4], MG: [3, 4], ES: [4, 4],
  PR: [1, 5], SP: [2, 5], RJ: [3, 5],
  SC: [1, 6],
  RS: [1, 7],
};

function round(n: number) {
  return Math.round(n * 100) / 100;
}
