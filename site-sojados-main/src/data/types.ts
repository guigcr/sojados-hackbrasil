export type Commodity = 'soja' | 'milho';
export type ModelId = 'arima' | 'sarimax' | 'var' | 'rf' | 'xgboost' | 'lstm' | 'ensemble';
export type ModelFamily = 'Econométrico' | 'Machine Learning' | 'Híbrido';

export interface CommodityInfo {
  id: Commodity;
  name: string;
  unit: string;
  contract: string;
  market: string;
}

export interface ModelInfo {
  id: ModelId;
  name: string;
  short: string;
  family: ModelFamily;
  description: string;
  strengths: string[];
}

export interface PricePoint {
  date: string; // ISO yyyy-mm-01
  label: string;
  price: number;
}

export interface ForecastPoint {
  date: string;
  label: string;
  mean: number;
  lower: number;
  upper: number;
}

export interface ModelMetrics {
  model: ModelId;
  mape: number;
  rmse: number;
  mae: number;
  r2: number;
  directional: number;
}

export interface FeatureImportance {
  feature: string;
  source: string;
  importance: number;
}

export interface BacktestPoint {
  label: string;
  real: number;
  [model: string]: number | string;
}

export interface StateData {
  uf: string;
  name: string;
  region: 'Norte' | 'Nordeste' | 'Centro-Oeste' | 'Sudeste' | 'Sul';
  production: Record<Commodity, number>; // milhões de toneladas
  localPrice: Record<Commodity, number>;
  expectedChange: Record<Commodity, number>; // % próximos 6 meses
  hub: string;
}
