"""Configuração central do pipeline (contrato único de nomes, caminhos e datas).

Todos os módulos importam daqui para garantir que os nomes das colunas sejam
idênticos entre escrita e leitura dos arquivos parquet.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    import pandas as pd

# --------------------------------------------------------------------------- #
# Caminhos
# --------------------------------------------------------------------------- #
BASE_DIR: Final[Path] = Path(__file__).resolve().parent
DATA_DIR: Final[Path] = BASE_DIR / "data"
ARTIFACTS_DIR: Final[Path] = BASE_DIR / "artifacts"

RAW_PATH: Final[Path] = DATA_DIR / "dados_brutos.parquet"
ONI_PATH: Final[Path] = DATA_DIR / "oni_enso.parquet"
FEATURES_PATH: Final[Path] = DATA_DIR / "dataset_features.parquet"
CLIMATOLOGY_PATH: Final[Path] = ARTIFACTS_DIR / "climatologia_treino.parquet"
MODEL_PATH: Final[Path] = ARTIFACTS_DIR / "lgbm_anomalia.joblib"
MODEL_FULL_PATH: Final[Path] = ARTIFACTS_DIR / "lgbm_anomalia_producao.joblib"
MODEL_META_PATH: Final[Path] = ARTIFACTS_DIR / "lgbm_anomalia_meta.json"
SHAP_PNG_PATH: Final[Path] = ARTIFACTS_DIR / "shap_summary_beeswarm.png"
SHAP_BAR_PNG_PATH: Final[Path] = ARTIFACTS_DIR / "shap_summary_bar.png"

# --------------------------------------------------------------------------- #
# Janela temporal e split (fronteira rígida treino/teste)
# --------------------------------------------------------------------------- #
START_DATE: Final[str] = "2010-01-01"
END_DATE: Final[str] = "2026-11-08"
TRAIN_END: Final[str] = "2020-12-31"
TEST_START: Final[str] = "2021-01-01"


# --------------------------------------------------------------------------- #
# Alvos geográficos
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Local:
    """Ponto de grade agrícola consultado na API."""

    nome: str
    lat: float
    lon: float
    timezone: str  # fuso local: define a janela de agregação do "dia" meteorológico
    regiao: str = ""  # macro-polo agrícola (Centro-Oeste, Sul, MATOPIBA)


LOCAIS: Final[tuple[Local, ...]] = (
    # Soja e Milho Safrinha (Centro-Oeste)
    Local("Sorriso_MT", -12.54, -55.72, "America/Cuiaba", "Centro-Oeste"),
    Local("Rondonopolis_MT", -16.47, -54.63, "America/Cuiaba", "Centro-Oeste"),
    Local("Rio_Verde_GO", -17.79, -50.92, "America/Sao_Paulo", "Centro-Oeste"),
    Local("Dourados_MS", -22.22, -54.80, "America/Campo_Grande", "Centro-Oeste"),
    # Soja e Milho Safrinha (Sul)
    Local("Cascavel_PR", -24.95, -53.45, "America/Sao_Paulo", "Sul"),
    Local("Londrina_PR", -23.30, -51.16, "America/Sao_Paulo", "Sul"),
    Local("Passo_Fundo_RS", -28.26, -52.40, "America/Sao_Paulo", "Sul"),
    # Soja (MATOPIBA)
    Local("Luis_Eduardo_Magalhaes_BA", -12.09, -45.79, "America/Bahia", "MATOPIBA"),
    Local("Balsas_MA", -7.53, -46.03, "America/Fortaleza", "MATOPIBA"),
)
CIDADES_NOMES: Final[tuple[str, ...]] = tuple(loc.nome for loc in LOCAIS)
REGIAO_POR_CIDADE: Final[dict[str, str]] = {loc.nome: loc.regiao for loc in LOCAIS}
CIDADE_PADRAO: Final[str] = "Sorriso_MT"

# --------------------------------------------------------------------------- #
# Colunas brutas (nomes da API Open-Meteo preservados)
# --------------------------------------------------------------------------- #
COL_DATE: Final[str] = "date"
COL_CIDADE: Final[str] = "cidade"
COL_LAT: Final[str] = "lat"
COL_LON: Final[str] = "lon"
COL_TMAX: Final[str] = "temperature_2m_max"
COL_TMIN: Final[str] = "temperature_2m_min"
COL_TMEAN: Final[str] = "temperature_2m_mean"
COL_PRECIP: Final[str] = "precipitation_sum"
COL_RAD: Final[str] = "shortwave_radiation_sum"
COL_ET0: Final[str] = "et0_fao_evapotranspiration"
COL_VENTO: Final[str] = "wind_speed_10m_max"
COL_UR: Final[str] = "relative_humidity_2m_mean"
COL_ORVALHO: Final[str] = "dew_point_2m_mean"
COL_NUVEM: Final[str] = "cloud_cover_mean"
COL_PRESSAO: Final[str] = "pressure_msl_mean"
COL_SOLO: Final[str] = "soil_moisture_0_to_7cm_mean"
COL_VPD: Final[str] = "vapour_pressure_deficit_max"

TEMP_VARS: Final[tuple[str, ...]] = (COL_TMAX, COL_TMIN, COL_TMEAN)
EXTRA_VARS: Final[tuple[str, ...]] = (
    COL_PRECIP, COL_RAD, COL_ET0, COL_VENTO, COL_UR,
    COL_ORVALHO, COL_NUVEM, COL_PRESSAO, COL_SOLO, COL_VPD,
)
DAILY_VARS: Final[tuple[str, ...]] = (*TEMP_VARS, *EXTRA_VARS)

# ENSO: Oceanic Niño Index (NOAA/CPC), trimestral móvel.
ONI_URL: Final[str] = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
COL_ONI: Final[str] = "oni"
COL_ONI_DISPONIVEL: Final[str] = "disponivel_em"

# --------------------------------------------------------------------------- #
# Colunas de features / alvo
# --------------------------------------------------------------------------- #
TARGET: Final[str] = "target_anomalia_z"

FEAT_FOURIER_SIN: Final[str] = "fourier_sin"
FEAT_FOURIER_COS: Final[str] = "fourier_cos"
FEAT_GDD: Final[str] = "gdd_diario"
FEAT_GDD_15D: Final[str] = "gdd_acum_15d"
FEAT_CALOR_7D: Final[str] = "calor_extremo_7d"
FEAT_GEADA_3D: Final[str] = "risco_geada_3d"
FEAT_DTR: Final[str] = "dtr"
LAGS: Final[tuple[int, ...]] = (1, 2, 3, 7)
FEAT_LAGS: Final[tuple[str, ...]] = tuple(f"anomalia_lag_{k}" for k in LAGS)

# Exógenas físicas (balanço de energia e água da superfície).
FEAT_PRECIP_7D: Final[str] = "precip_7d"
FEAT_BALANCO_15D: Final[str] = "balanco_hidrico_15d"
FEAT_SOLO: Final[str] = "umidade_solo"
FEAT_RAD: Final[str] = "radiacao_solar"
FEAT_NUVEM: Final[str] = "nebulosidade"
FEAT_VPD: Final[str] = "vpd_max"
FEAT_UR: Final[str] = "umidade_relativa"
FEAT_ORVALHO: Final[str] = "ponto_orvalho"
FEAT_VENTO: Final[str] = "vento_max"
FEAT_PRESSAO: Final[str] = "pressao_msl"
FEAT_DPRESSAO: Final[str] = "delta_pressao_24h"
FEAT_ANOM_30D: Final[str] = "anomalia_media_30d"
FEAT_ONI: Final[str] = "oni"
EXOG_FISICAS: Final[tuple[str, ...]] = (
    FEAT_PRECIP_7D, FEAT_BALANCO_15D, FEAT_SOLO, FEAT_RAD, FEAT_NUVEM, FEAT_VPD,
    FEAT_UR, FEAT_ORVALHO, FEAT_VENTO, FEAT_PRESSAO, FEAT_DPRESSAO, FEAT_ANOM_30D, FEAT_ONI,
)
COL_HORIZONTE: Final[str] = "horizonte"

# Calendário: determinístico e conhecido ex-ante -> referente ao dia-alvo t.
CALENDAR_FEATURES: Final[tuple[str, ...]] = (FEAT_FOURIER_SIN, FEAT_FOURIER_COS)
# Observacionais: só conhecidas ao fim do dia -> deslocadas (shift(1)).
OBSERVED_FEATURES: Final[tuple[str, ...]] = (
    FEAT_GDD,
    FEAT_GDD_15D,
    FEAT_CALOR_7D,
    FEAT_GEADA_3D,
    FEAT_DTR,
    *FEAT_LAGS,
    *EXOG_FISICAS,
)
FEATURES: Final[tuple[str, ...]] = (*CALENDAR_FEATURES, *OBSERVED_FEATURES)

FEAT_CIDADE_CAT: Final[str] = "cidade_cat"
FEAT_REGIAO_CAT: Final[str] = "regiao_cat"
GLOBAL_CATEGORICAL_FEATURES: Final[tuple[str, ...]] = (FEAT_CIDADE_CAT, FEAT_REGIAO_CAT)
GLOBAL_FEATURES: Final[tuple[str, ...]] = (*FEATURES, *GLOBAL_CATEGORICAL_FEATURES)

# --------------------------------------------------------------------------- #
# Parâmetros agronômicos
# --------------------------------------------------------------------------- #
GDD_TBASE: Final[float] = 10.0   # temperatura-base (milho/soja)
GDD_TCAP: Final[float] = 30.0    # teto: acima disso não há ganho de desenvolvimento
LIMIAR_CALOR: Final[float] = 34.0  # T_max > 34 °C: estresse térmico no florescimento
LIMIAR_GEADA: Final[float] = 3.0   # T_min abrigo <= 3 °C ~ geada na relva/dossel
JANELA_CLIMATOLOGIA: Final[int] = 7  # ±7 dias de suavização da climatologia por DOY

# --------------------------------------------------------------------------- #
# Modelagem
# --------------------------------------------------------------------------- #
RANDOM_STATE: Final[int] = 42
N_SPLITS: Final[int] = 5
CV_GAP: Final[int] = 30  # = maior janela de feature (anomalia_media_30d): folga entre folds
HORIZONTE_PADRAO: Final[int] = 1  # dias à frente: alvo em t, informação até t-h
ONI_DEFASAGEM_MESES: Final[int] = 3  # trimestre centrado em m só é usado a partir de m+3 (publicação + revisão)
SHAP_ULTIMOS_DIAS: Final[int] = 500


# --------------------------------------------------------------------------- #
# Helpers compartilhados (contrato único de leitura/split)
# --------------------------------------------------------------------------- #
def carregar_features(cidade: str | None = None) -> "pd.DataFrame":
    """Lê o dataset de features ordenado por cidade e data, validando o contrato de colunas."""
    import pandas as pd

    ds = pd.read_parquet(FEATURES_PATH)
    faltantes = {TARGET, COL_CIDADE, COL_DATE, *FEATURES} - set(ds.columns)
    if faltantes:
        raise KeyError(f"Colunas ausentes em {FEATURES_PATH.name}: {sorted(faltantes)}")
    if cidade and cidade != "TODAS":
        ds = ds.loc[ds[COL_CIDADE] == cidade]
        if ds.empty:
            raise ValueError(f"Cidade '{cidade}' não encontrada em {FEATURES_PATH.name}.")
    return ds.sort_values([COL_CIDADE, COL_DATE]).reset_index(drop=True)


def split_treino_teste(ds: "pd.DataFrame") -> tuple["pd.DataFrame", "pd.DataFrame"]:
    """Fronteira temporal rígida: treino <= TRAIN_END < TEST_START <= teste."""
    treino = ds.loc[ds[COL_DATE] <= TRAIN_END].copy()
    teste = ds.loc[ds[COL_DATE] >= TEST_START].copy()
    assert treino[COL_DATE].max() < teste[COL_DATE].min(), "Sobreposição treino/teste!"
    return treino, teste
