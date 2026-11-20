# Pipeline Quantitativo de Predição de Anomalias Térmicas em Commodities Agrícolas

Sistema modular de machine learning para predição de desvios térmicos (Z-Score) diários em 9 cidades-polo agrícolas do Brasil (Centro-Oeste, Sul e MATOPIBA), com garantia de **zero data leakage** e alinhamento à dinâmica agrometeorológica.

---

## 1. Estrutura do Projeto

```
├── config.py                 # Contrato único de caminhos, colunas, polos e hiperparâmetros
├── pipeline.py               # Orquestrador end-to-end
├── 01_extracao_dados.py      # Download Open-Meteo Archive (ERA5) + NOAA CPC ONI (ENSO)
├── 02_engenharia_features.py # Climatologia isolada, GDD, DTR, extremos, balanço e shift(h)
├── 03_baseline_sarimax.py    # SARIMAX(1,0,1) com exógenas de Fourier (h-step filtrado)
├── 04_treino_walkforward.py  # Walk-Forward CV (5 folds, gap=30d) + Holdout 2021-2026
├── 05_explicabilidade_shap.py# TreeExplainer SHAP individual e consolidado (300 DPI)
├── 06_inferencia.py          # Emissão do boletim quantitativo com probabilidade analítica
├── tests/
│   └── test_pipeline.py      # Testes formais anti-leakage e de integridade
├── data/                     # Parquets brutos, tratados e séries do ONI
└── artifacts/                # Modelos .joblib, metadados JSON e gráficos SHAP por praça
```

---

## 2. Instalação e Execução

```bash
# 1. Criação do ambiente virtual e instalação das dependências
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Execução de testes de integridade e anti-leakage
pytest

# 3. Execução completa do pipeline (todas as 9 cidades-polo)
python pipeline.py --pular-extracao --horizonte 1 --refit-full

# 4. Emissão do boletim operacional de inferência
python 06_inferencia.py
```

---

## 3. Cobertura Geográfica e Polos Agrícolas

| Região | Cultura Principal | Polos Monitorados | Coordenadas |
|---|---|---|---|
| **Centro-Oeste** | Soja e Milho Safrinha | Sorriso (MT), Rondonópolis (MT), Rio Verde (GO), Dourados (MS) | -12.54 / -16.47 / -17.79 / -22.22 |
| **Sul** | Soja, Milho Safrinha e Trigo | Cascavel (PR), Londrina (PR), Passo Fundo (RS) | -24.95 / -23.30 / -28.26 |
| **MATOPIBA** | Soja | Luís Eduardo Magalhães (BA), Balsas (MA) | -12.09 / -7.53 |

---

## 4. Benchmark e Resultados (Holdout 2021–2026, $h=1$)

| Região | Praça | CV RMSE LGBM (2010–2020) | Holdout RMSE LGBM | Holdout RMSE SARIMAX | Holdout RMSE Persistência |
|---|---|---|---|---|---|
| Centro-Oeste | Sorriso-MT | 0.6473 | **0.7546** | 0.7726 | 0.8326 |
| Centro-Oeste | Rondonópolis-MT | 0.5840 | **0.6382** | 0.6540 | 0.7028 |
| Centro-Oeste | Rio Verde-GO | 0.5897 | **0.6784** | 0.7067 | 0.7625 |
| Centro-Oeste | Dourados-MS | 0.5800 | **0.6923** | 0.6997 | 0.7761 |
| Sul | Cascavel-PR | 0.5864 | **0.6516** | 0.6739 | 0.7427 |
| Sul | Londrina-PR | 0.5771 | **0.6667** | 0.6747 | 0.7487 |
| Sul | Passo Fundo-RS | 0.6066 | **0.6273** | 0.6763 | 0.7579 |
| MATOPIBA | LEM-BA | 0.5170 | **0.5321** | 0.5649 | 0.5886 |
| MATOPIBA | Balsas-MA | 0.6339 | **0.6961** | 0.7122 | 0.7488 |
| **Média** | **9 Praças** | **0.5913** | **0.6597** | **0.6817** | **0.7401** |

