"""Módulo 1 — Extração de dados diários (Open-Meteo Archive / ERA5) e do índice ENSO (ONI).

Racional: séries diárias de T_max, T_min e T_mean em 2 m são a matéria-prima de
todas as métricas agrometeorológicas (GDD, estresse térmico, geada, anomalias).
Chuva, radiação, umidade do solo/ar, vento e pressão descrevem o balanço de energia
da superfície que explica POR QUE a anomalia térmica acontece.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config as cfg

ARCHIVE_URL: str = "https://archive-api.open-meteo.com/v1/archive"
TIMEOUT_S: int = 60

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("extracao")


def criar_sessao() -> requests.Session:
    """Sessão HTTP com retry exponencial (robustez a 429/5xx da API pública)."""
    retry = Retry(
        total=5,
        backoff_factor=2.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    sessao = requests.Session()
    sessao.mount("https://", HTTPAdapter(max_retries=retry))
    return sessao


def baixar_local(sessao: requests.Session, local: cfg.Local, inicio: str, fim: str) -> pd.DataFrame:
    """Baixa a série diária de um ponto, agregada no fuso local (dia agronômico real)."""
    params: dict[str, Any] = {
        "latitude": local.lat,
        "longitude": local.lon,
        "start_date": inicio,
        "end_date": fim,
        "daily": ",".join(cfg.DAILY_VARS),
        "timezone": local.timezone,
    }
    resp = sessao.get(ARCHIVE_URL, params=params, timeout=TIMEOUT_S)
    payload: dict[str, Any] = resp.json()
    if resp.status_code != 200 or payload.get("error"):
        raise RuntimeError(f"[{local.nome}] Open-Meteo erro {resp.status_code}: {payload.get('reason')}")

    daily: dict[str, list[Any]] = payload["daily"]
    df = pd.DataFrame(
        {
            cfg.COL_DATE: pd.to_datetime(daily["time"]),
            **{var: pd.to_numeric(pd.Series(daily[var]), errors="coerce") for var in cfg.DAILY_VARS},
        }
    )
    df.insert(1, cfg.COL_CIDADE, local.nome)
    df.insert(2, cfg.COL_LAT, local.lat)
    df.insert(3, cfg.COL_LON, local.lon)
    return df


def validar(df: pd.DataFrame) -> pd.DataFrame:
    """Checagens de sanidade física e remoção da cauda sem dado (latência do ERA5)."""
    n_antes = len(df)
    # ERA5 tem latência de ~5 dias: os últimos dias vêm como null -> descartar.
    df = df.dropna(subset=list(cfg.TEMP_VARS), how="all").copy()
    if len(df) < n_antes:
        log.warning("Removidas %d linhas sem dado (cauda recente do ERA5).", n_antes - len(df))

    inconsist = (df[cfg.COL_TMIN] > df[cfg.COL_TMAX]).sum()
    if inconsist:
        log.warning("%d dias com T_min > T_max (verificar).", inconsist)

    dup = df.duplicated(subset=[cfg.COL_CIDADE, cfg.COL_DATE]).sum()
    if dup:
        raise ValueError(f"{dup} datas duplicadas por cidade.")
    return df


ONI_TRIMESTRES: tuple[str, ...] = (
    "DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ",
)


def baixar_oni(sessao: requests.Session) -> pd.DataFrame:
    """Baixa o ONI (NOAA/CPC) e marca a data a partir da qual cada valor pode ser usado.

    Racional: El Niño/La Niña modulam calor e chuva no Centro-Oeste e Sul. O trimestre
    centrado no mês m (ex.: JAS -> agosto) só é usado a partir de m + ONI_DEFASAGEM_MESES,
    respeitando o atraso de publicação (anti-leakage).
    """
    resp = sessao.get(cfg.ONI_URL, timeout=TIMEOUT_S)
    resp.raise_for_status()

    linhas: list[dict[str, Any]] = []
    for linha in resp.text.splitlines()[1:]:
        partes = linha.split()
        if len(partes) != 4 or partes[0] not in ONI_TRIMESTRES:
            continue
        mes_central = ONI_TRIMESTRES.index(partes[0]) + 1  # DJF -> jan, ..., NDJ -> dez
        centro = pd.Timestamp(year=int(partes[1]), month=mes_central, day=1)
        linhas.append(
            {
                "trimestre": f"{partes[0]}-{partes[1]}",
                "mes_central": centro,
                cfg.COL_ONI_DISPONIVEL: centro + pd.DateOffset(months=cfg.ONI_DEFASAGEM_MESES),
                cfg.COL_ONI: float(partes[3]),
            }
        )
    oni = pd.DataFrame(linhas).sort_values("mes_central").reset_index(drop=True)
    if oni.empty:
        raise RuntimeError("Falha ao interpretar o arquivo ONI da NOAA.")
    return oni


def main() -> None:
    """Orquestra o download de todos os locais e grava o parquet bruto (formato longo)."""
    # A API rejeita datas futuras; limita o fim a ontem caso END_DATE ainda não tenha ocorrido.
    fim_efetivo = min(date.fromisoformat(cfg.END_DATE), date.today() - timedelta(days=1)).isoformat()
    sessao = criar_sessao()

    existente: pd.DataFrame | None = None
    if cfg.RAW_PATH.exists():
        cand = pd.read_parquet(cfg.RAW_PATH)
        if set(cfg.DAILY_VARS).issubset(cand.columns):
            existente = cand

    frames: list[pd.DataFrame] = []
    for local in cfg.LOCAIS:
        if existente is not None:
            sub = existente.loc[existente[cfg.COL_CIDADE] == local.nome]
            if not sub.empty and str(sub[cfg.COL_DATE].max().date()) >= fim_efetivo:
                log.info("Cache reutilizado para %s (%d dias)", local.nome, len(sub))
                frames.append(sub)
                continue
        log.info("Baixando %s (%.2f, %.2f) de %s a %s", local.nome, local.lat, local.lon, cfg.START_DATE, fim_efetivo)
        frames.append(baixar_local(sessao, local, cfg.START_DATE, fim_efetivo))

    bruto = validar(pd.concat(frames, ignore_index=True))
    bruto = bruto.sort_values([cfg.COL_CIDADE, cfg.COL_DATE]).reset_index(drop=True)

    cfg.DATA_DIR.mkdir(parents=True, exist_ok=True)
    bruto.to_parquet(cfg.RAW_PATH, index=False)

    resumo = bruto.groupby(cfg.COL_CIDADE)[cfg.COL_DATE].agg(["min", "max", "count"])
    log.info("Salvo em %s\n%s", cfg.RAW_PATH, resumo)
    nulos = bruto[list(cfg.DAILY_VARS)].isna().sum()
    if nulos.any():
        log.warning("Valores ausentes por variável:\n%s", nulos[nulos > 0])

    oni = baixar_oni(sessao)
    oni.to_parquet(cfg.ONI_PATH, index=False)
    log.info("ONI salvo em %s (último trimestre: %s = %.2f)", cfg.ONI_PATH, oni["trimestre"].iloc[-1], oni[cfg.COL_ONI].iloc[-1])


if __name__ == "__main__":
    main()

