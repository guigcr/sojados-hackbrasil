/**
 * Camada de acesso aos dados.
 * Se VITE_API_URL estiver definida, as funções consultam a API real do backend
 * (ex.: FastAPI servindo os modelos). Caso contrário, usam os dados simulados de src/data/mock.ts.
 */
import * as mock from '../data/mock';
import type {
  BacktestPoint,
  Commodity,
  FeatureImportance,
  ForecastPoint,
  ModelId,
  ModelMetrics,
  PricePoint,
  StateData,
} from '../data/types';

const API_URL = import.meta.env.VITE_API_URL as string | undefined;
export const USING_MOCK = !API_URL;

async function get<T>(path: string, fallback: () => T): Promise<T> {
  if (!API_URL) {
    await new Promise((r) => setTimeout(r, 250));
    return fallback();
  }
  const res = await fetch(`${API_URL.replace(/\/$/, '')}${path}`);
  if (!res.ok) throw new Error(`Erro ${res.status} ao buscar ${path}`);
  return (await res.json()) as T;
}

export const api = {
  history: (c: Commodity) => get<PricePoint[]>(`/history/${c}`, () => mock.getHistory(c)),
  forecast: (c: Commodity, model: ModelId, horizon: number) =>
    get<ForecastPoint[]>(`/forecast/${c}?model=${model}&horizon=${horizon}`, () =>
      mock.getForecast(c, model, horizon),
    ),
  metrics: (c: Commodity) => get<ModelMetrics[]>(`/metrics/${c}`, () => mock.getMetrics(c)),
  features: (c: Commodity) =>
    get<FeatureImportance[]>(`/features/${c}`, () => mock.getFeatureImportance(c)),
  backtest: (c: Commodity) => get<BacktestPoint[]>(`/backtest/${c}`, () => mock.getBacktest(c)),
  states: () => get<StateData[]>(`/states`, () => mock.STATES),
};
