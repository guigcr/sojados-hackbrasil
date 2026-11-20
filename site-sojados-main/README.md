# AgroFuturo — Front-end

Front-end do projeto de hackathon **"Predição dos futuros de milho e soja em solo brasileiro via modelos econométricos e machine learning"**.

React + TypeScript + Vite + Tailwind CSS + Recharts. Tema escuro em tons de azul e roxo, responsivo (celular, tablet e desktop).

## Páginas
- **Início** — resumo de preços atuais de soja e milho e previsão de 6 meses.
- **Previsões** — escolha commodity, modelo (ARIMA, SARIMAX, VAR, Random Forest, XGBoost, LSTM, Ensemble) e horizonte (3/6/12 meses); gráfico com intervalo de confiança 95%, indicadores, fatores de influência (SHAP), tabela e exportação CSV.
- **Modelos** — ranking por MAPE/RMSE/MAE/R²/acerto direcional e backtest previsto vs. observado.
- **Regiões** — mapa em grade dos estados, produção, preço local e variação esperada.
- **Metodologia** — pipeline, fontes de dados, tecnologias e métricas.

## Rodando
```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # gera a pasta dist/ (site estático)
```

## Conectando ao backend
Hoje os dados são **simulados** (`src/data/mock.ts`). Para usar a API real (ex.: FastAPI com os modelos), crie um `.env`:
```
VITE_API_URL=http://localhost:8000
```
Endpoints esperados (JSON nos formatos de `src/data/types.ts`), definidos em `src/services/api.ts`:

| Endpoint | Retorno |
|---|---|
| `GET /history/{soja\|milho}` | `PricePoint[]` |
| `GET /forecast/{c}?model=xgboost&horizon=6` | `ForecastPoint[]` |
| `GET /metrics/{c}` | `ModelMetrics[]` (ordenado do melhor para o pior) |
| `GET /features/{c}` | `FeatureImportance[]` |
| `GET /backtest/{c}` | `BacktestPoint[]` |
| `GET /states` | `StateData[]` |
