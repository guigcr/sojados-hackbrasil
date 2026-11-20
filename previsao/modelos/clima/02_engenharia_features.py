"""Módulo 2 — Engenharia de features agrometeorológicas sem data leakage.

Convenção temporal: cada linha t contém o ALVO do dia t e PREDITORES conhecidos
ao final do dia t-h (observacionais com shift(h); h=1 por padrão -> shift(1)) ou
determinísticos (calendário). Com --horizonte h o modelo prevê h dias à frente.
A climatologia do Z-Score é ajustada SOMENTE no período de treino.
"""

from __future__ import annotations

import argparse
import logging

import numpy as np
import pandas as pd

import config as cfg

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("features")


# --------------------------------------------------------------------------- #
# Utilidades de calendário
# --------------------------------------------------------------------------- #
def doy_sem_bissexto(datas: pd.DatetimeIndex) -> np.ndarray:
    """Dia do ano 1..365 (29/fev colapsa em 28/fev) para alinhar a fenologia entre anos."""
    doy = datas.day_of_year.to_numpy().copy()
    ajuste = datas.is_leap_year & (doy > 59)
    doy[ajuste] -= 1
    return doy


def fourier_anual(datas: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """Harmônico anual (sin/cos): codifica a sazonalidade solar de forma contínua e cíclica."""
    angulo = 2.0 * np.pi * datas.day_of_year.to_numpy() / 365.25
    return np.sin(angulo), np.cos(angulo)


# --------------------------------------------------------------------------- #
# Alvo: anomalia padronizada
# --------------------------------------------------------------------------- #
def ajustar_climatologia(tmean: pd.Series, fim_treino: str, janela: int) -> pd.DataFrame:
    """Média/desvio por DOY usando só o treino, suavizados em janela circular de ±`janela` dias.

    Racional: a anomalia térmica relevante para a cultura é o desvio em relação ao
    "normal" daquela época do ano. Com ~11 anos de treino, a janela evita ruído.
    """
    treino = tmean.loc[:fim_treino].dropna()
    doy = doy_sem_bissexto(treino.index)
    valores = treino.to_numpy()

    registros: list[dict[str, float]] = []
    for d in range(1, 366):
        dist = np.abs(doy - d)
        dist = np.minimum(dist, 365 - dist)  # distância circular (dez <-> jan)
        amostra = valores[dist <= janela]
        registros.append({"doy": d, "clim_media": float(amostra.mean()), "clim_std": float(amostra.std(ddof=1))})
    return pd.DataFrame(registros).set_index("doy")


def anomalia_z(tmean: pd.Series, clim: pd.DataFrame) -> pd.Series:
    """Z-Score diário: (T_mean - normal do DOY) / desvio do DOY."""
    doy = doy_sem_bissexto(tmean.index)
    media = clim["clim_media"].reindex(doy).to_numpy()
    std = clim["clim_std"].reindex(doy).to_numpy()
    return pd.Series((tmean.to_numpy() - media) / std, index=tmean.index, name=cfg.TARGET)


# --------------------------------------------------------------------------- #
# Métricas agrometeorológicas (contemporâneas: observadas ao FIM do dia t)
# --------------------------------------------------------------------------- #
def graus_dia(tmax: pd.Series, tmin: pd.Series) -> pd.Series:
    """GDD com clipping [10, 30] °C em T_max/T_min: energia térmica útil ao desenvolvimento."""
    tmax_c = tmax.clip(lower=cfg.GDD_TBASE, upper=cfg.GDD_TCAP)
    tmin_c = tmin.clip(lower=cfg.GDD_TBASE, upper=cfg.GDD_TCAP)
    return (tmax_c + tmin_c) / 2.0 - cfg.GDD_TBASE


def contagem_calor(tmax: pd.Series, janela: int = 7) -> pd.Series:
    """Dias com T_max > 34 °C na janela: estresse térmico (abortamento floral, enchimento de grãos)."""
    return (tmax > cfg.LIMIAR_CALOR).astype(float).where(tmax.notna()).rolling(janela, min_periods=janela).sum()


def contagem_geada(tmin: pd.Series, janela: int = 3) -> pd.Series:
    """Dias com T_min <= 3 °C na janela: proxy de geada (relva ~3-4 °C abaixo do abrigo)."""
    return (tmin <= cfg.LIMIAR_GEADA).astype(float).where(tmin.notna()).rolling(janela, min_periods=janela).sum()


def amplitude_termica(tmax: pd.Series, tmin: pd.Series) -> pd.Series:
    """DTR = T_max - T_min: alta amplitude indica céu limpo/solo seco; baixa, nebulosidade/umidade."""
    return tmax - tmin


def serie_oni_diaria(oni: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    """ONI vigente em cada dia: último trimestre já PUBLICADO (respeita a defasagem)."""
    mensal = oni.set_index(cfg.COL_ONI_DISPONIVEL)[cfg.COL_ONI].sort_index()
    return mensal.reindex(mensal.index.union(index)).ffill().reindex(index)


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
def construir_features(
    bruto: pd.DataFrame, oni: pd.DataFrame, cidade: str, horizonte: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monta o dataset (alvo em t, preditores até t-h) e devolve também a climatologia de treino."""
    if horizonte < 1:
        raise ValueError("horizonte deve ser >= 1.")
    df = bruto.loc[bruto[cfg.COL_CIDADE] == cidade].copy()
    if df.empty:
        raise ValueError(f"Cidade '{cidade}' não encontrada em {cfg.RAW_PATH}.")

    # Índice diário contínuo: rolling/shift passam a significar "dias de calendário".
    df = df.set_index(cfg.COL_DATE).sort_index().asfreq("D")
    tmax, tmin, tmean = df[cfg.COL_TMAX], df[cfg.COL_TMIN], df[cfg.COL_TMEAN]

    clim = ajustar_climatologia(tmean, cfg.TRAIN_END, cfg.JANELA_CLIMATOLOGIA)
    z = anomalia_z(tmean, clim)

    # 1) Bloco contemporâneo: tudo que é conhecido ao FIM do dia t.
    #    lag_k contemporâneo = z.shift(k-1)  ->  após o shift(h) global vira z.shift(h+k-1)
    #    (com h=1: exatamente z(t-k)). lag_1 é sempre o dia observado mais recente.
    contemporaneo = pd.DataFrame(
        {
            cfg.FEAT_GDD: graus_dia(tmax, tmin),
            cfg.FEAT_CALOR_7D: contagem_calor(tmax, 7),
            cfg.FEAT_GEADA_3D: contagem_geada(tmin, 3),
            cfg.FEAT_DTR: amplitude_termica(tmax, tmin),
            **{nome: z.shift(k - 1) for nome, k in zip(cfg.FEAT_LAGS, cfg.LAGS)},
            # --- Exógenas físicas -------------------------------------------------
            # Chuva recente: solo úmido gasta energia evaporando -> resfria a superfície.
            cfg.FEAT_PRECIP_7D: df[cfg.COL_PRECIP].rolling(7, min_periods=7).sum(),
            # Balanço hídrico (P - ET0): déficit acumulado -> veranico -> ondas de calor.
            cfg.FEAT_BALANCO_15D: (df[cfg.COL_PRECIP] - df[cfg.COL_ET0]).rolling(15, min_periods=15).sum(),
            # Umidade do solo 0-7 cm: controla a partição calor sensível x latente.
            cfg.FEAT_SOLO: df[cfg.COL_SOLO],
            # Radiação de onda curta: energia disponível para aquecer a superfície.
            cfg.FEAT_RAD: df[cfg.COL_RAD],
            # Nebulosidade: bloqueia radiação de dia e retém calor à noite.
            cfg.FEAT_NUVEM: df[cfg.COL_NUVEM],
            # VPD: demanda evaporativa da atmosfera (estresse hídrico da planta).
            cfg.FEAT_VPD: df[cfg.COL_VPD],
            # Umidade relativa e ponto de orvalho: massa de ar úmida x seca.
            cfg.FEAT_UR: df[cfg.COL_UR],
            cfg.FEAT_ORVALHO: df[cfg.COL_ORVALHO],
            # Vento: mistura turbulenta e advecção de massas de ar.
            cfg.FEAT_VENTO: df[cfg.COL_VENTO],
            # Pressão e sua tendência: subida brusca = passagem de frente fria / massa polar.
            cfg.FEAT_PRESSAO: df[cfg.COL_PRESSAO],
            cfg.FEAT_DPRESSAO: df[cfg.COL_PRESSAO].diff(1),
            # Regime recente: média móvel da anomalia (capta deriva/aquecimento recente).
            cfg.FEAT_ANOM_30D: z.rolling(30, min_periods=30).mean(),
            # ENSO: El Niño/La Niña modulam o regime térmico em escala sazonal.
            cfg.FEAT_ONI: serie_oni_diaria(oni, df.index),
        },
        index=df.index,
    )
    contemporaneo[cfg.FEAT_GDD_15D] = contemporaneo[cfg.FEAT_GDD].rolling(15, min_periods=15).sum()

    # 2) shift(h) único e global em TODAS as features observacionais (anti-leakage).
    #    Com h=1 (padrão) é exatamente o .shift(1) exigido.
    observadas = contemporaneo[list(cfg.OBSERVED_FEATURES)].shift(horizonte)

    # 3) Calendário do próprio dia-alvo (determinístico, conhecido com antecedência).
    f_sin, f_cos = fourier_anual(df.index)
    calendario = pd.DataFrame({cfg.FEAT_FOURIER_SIN: f_sin, cfg.FEAT_FOURIER_COS: f_cos}, index=df.index)

    out = pd.concat([z, calendario, observadas], axis=1)
    out = out[[cfg.TARGET, *cfg.FEATURES]]
    n_antes = len(out)
    nulos = out.isna().sum()
    out = out.dropna().copy()
    log.info("Linhas removidas por NaN (aquecimento das janelas/lacunas): %d", n_antes - len(out))
    if (nulos > 40).any():
        log.warning("Colunas com muitos NaN:\n%s", nulos[nulos > 40])

    out.insert(0, cfg.COL_CIDADE, cidade)
    out.insert(1, cfg.COL_HORIZONTE, horizonte)
    out = out.rename_axis(cfg.COL_DATE).reset_index()
    return out, clim


def checar_leakage(ds: pd.DataFrame, horizonte: int) -> None:
    """Teste de integridade: anomalia_lag_k(t) deve ser exatamente o alvo de t-(h+k-1)."""
    serie = ds.set_index(cfg.COL_DATE)
    alvo = serie[cfg.TARGET].asfreq("D")
    for nome, k in zip(cfg.FEAT_LAGS, cfg.LAGS):
        esperado = alvo.shift(horizonte + k - 1).reindex(serie.index)
        ok = esperado.notna()
        if not np.allclose(serie.loc[ok, nome], esperado[ok]):
            raise AssertionError(f"Leakage/desalinhamento detectado em {nome}.")
    # A média móvel de 30d não pode conter o alvo do próprio dia (nem dos h-1 anteriores).
    esperado_30d = alvo.rolling(30, min_periods=30).mean().shift(horizonte).reindex(serie.index)
    ok = esperado_30d.notna()
    if not np.allclose(serie.loc[ok, cfg.FEAT_ANOM_30D], esperado_30d[ok]):
        raise AssertionError(f"Leakage/desalinhamento detectado em {cfg.FEAT_ANOM_30D}.")
    log.info("Checagem anti-leakage (horizonte=%d): OK", horizonte)


def main() -> None:
    """Lê o bruto, gera features de todas as cidades (ou de uma específica) e persiste dataset + climatologia."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cidade",
        default="TODAS",
        choices=["TODAS", *cfg.CIDADES_NOMES],
        help="Cidade específica ou TODAS (padrão: processa as 9 cidades-polo).",
    )
    parser.add_argument("--horizonte", type=int, default=cfg.HORIZONTE_PADRAO, help="Dias à frente (>=1).")
    args = parser.parse_args()

    bruto = pd.read_parquet(cfg.RAW_PATH)
    oni = pd.read_parquet(cfg.ONI_PATH)
    cidades = list(cfg.CIDADES_NOMES) if args.cidade == "TODAS" else [args.cidade]

    frames_ds: list[pd.DataFrame] = []
    frames_clim: list[pd.DataFrame] = []
    for cid in cidades:
        ds_cid, clim_cid = construir_features(bruto, oni, cid, args.horizonte)
        checar_leakage(ds_cid, args.horizonte)
        frames_ds.append(ds_cid)
        clim_reset = clim_cid.reset_index()
        clim_reset.insert(0, cfg.COL_CIDADE, cid)
        frames_clim.append(clim_reset)

    ds = pd.concat(frames_ds, ignore_index=True)
    clim = pd.concat(frames_clim, ignore_index=True)

    cfg.DATA_DIR.mkdir(parents=True, exist_ok=True)
    cfg.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    ds.to_parquet(cfg.FEATURES_PATH, index=False)
    clim.to_parquet(cfg.CLIMATOLOGY_PATH, index=False)

    log.info(
        "Dataset consolidado: %d linhas (%d cidades) | %s -> %s | horizonte=%d",
        len(ds),
        len(cidades),
        ds[cfg.COL_DATE].min().date(),
        ds[cfg.COL_DATE].max().date(),
        args.horizonte,
    )
    log.info("Features (%d): %s", len(cfg.FEATURES), list(cfg.FEATURES))
    log.info("Salvo em %s", cfg.FEATURES_PATH)


if __name__ == "__main__":
    main()
