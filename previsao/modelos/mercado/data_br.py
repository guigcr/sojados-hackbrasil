from __future__ import annotations

import io
import re
import time
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests


UF_MS = 50                        # código IBGE de Mato Grosso do Sul
START_YEAR = 2000
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dados"
RAW = DATA / "raw" / "br"
PROC = DATA / "processed"
EXT = DATA / "external"           # arquivos baixados manualmente (custos, preço local, CBOT manual)
HEADERS = {"User-Agent": "Mozilla/5.0 (pesquisa academica; agri-risk-engine)"}

# Séries do SGS (Banco Central)
SGS = {
    "ptax_venda": 1,      # dólar americano (venda), diário
    "ipca_mensal": 433,   # IPCA, variação % mensal
    "igpm_mensal": 189,   # IGP-M, variação % mensal
    "selic_meta": 432,    # meta Selic, diário
}

# PAM / SIDRA: variáveis (códigos fixos nas tabelas 1612 e 5457) e produto soja (2713)
SIDRA_VARS = {
    109: "area_plantada_ha",
    216: "area_colhida_ha",
    214: "quantidade_t",
    112: "rendimento_kg_ha",
    215: "valor_mil_reais",
}
SIDRA_CLASS = {5457: "c782", 1612: "c81"}   # classificação "produto" de cada tabela
SOJA_COD = 2713

NASA_PARAMS = {
    "PRECTOTCORR": "chuva_mm",
    "T2M": "tmed",
    "T2M_MAX": "tmax",
    "T2M_MIN": "tmin",
    "RH2M": "umidade",
    "T2MDEW": "orvalho",
    "ALLSKY_SFC_SW_DWN": "rad_mj",   # MJ/m2/dia
}

MUNI_CSV = "https://raw.githubusercontent.com/kelvins/municipios-brasileiros/main/csv/municipios.csv"
ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"



def _get(url: str, params: dict | None = None, retries: int = 4,
         timeout: int = 90, backoff: float = 2.0) -> requests.Response:
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        except requests.RequestException as e:
            last = repr(e)
        time.sleep(backoff * (i + 1))
    raise RuntimeError(f"Falha ao acessar {url}\nParams: {params}\nÚltimo erro: {last}")



def fetch_sgs(code: int, start: str = f"{START_YEAR}-01-01", end: str | None = None,
              chunk_years: int = 9) -> pd.Series:
    """Baixa uma série do SGS. Divide em janelas de ~9 anos porque o BCB limita
    o período por consulta em séries diárias (limite de 10 anos)."""
    end_ts = pd.Timestamp(end or date.today())
    cur = pd.Timestamp(start)
    frames = []
    while cur <= end_ts:
        nxt = min(cur + pd.DateOffset(years=chunk_years) - pd.Timedelta(days=1), end_ts)
        r = _get(
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados",
            params={"formato": "json",
                    "dataInicial": cur.strftime("%d/%m/%Y"),
                    "dataFinal": nxt.strftime("%d/%m/%Y")},
        )
        try:
            data = r.json()
        except ValueError:
            data = []
        if data:
            frames.append(pd.DataFrame(data))
        cur = nxt + pd.Timedelta(days=1)
    if not frames:
        raise ValueError(f"SGS {code}: nenhum dado retornado")
    df = pd.concat(frames, ignore_index=True)
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    s = df.drop_duplicates("data").set_index("data")["valor"].sort_index()
    s.name = f"sgs_{code}"
    return s


def fetch_macro(start: str = f"{START_YEAR}-01-01", end: str | None = None) -> dict[str, pd.Series]:
    return {name: fetch_sgs(code, start, end).rename(name) for name, code in SGS.items()}


def build_real_factor(monthly_pct: pd.Series) -> pd.Series:
    """Fator para trazer valores nominais a reais constantes do último mês:
    valor_real = valor_nominal * fator. Entrada: variação % mensal (IPCA/IGP-M)."""
    idx = (1 + monthly_pct / 100).cumprod()
    return (idx.iloc[-1] / idx).rename("fator_real")



def _sidra_to_df(rows: list[dict]) -> pd.DataFrame:
    """Converte a resposta JSON da API SIDRA (1ª linha = cabeçalho) em DataFrame longo.
    Lê a ordem das dimensões pelo cabeçalho, não por posição fixa."""
    if not rows or len(rows) < 2:
        return pd.DataFrame()
    header = rows[0]
    df = pd.DataFrame(rows[1:]).rename(columns=header)

    def col(*needles: str) -> str:
        for c in df.columns:
            if all(n.lower() in c.lower() for n in needles):
                return c
        raise KeyError(f"Coluna {needles} não encontrada em {list(df.columns)}")

    out = pd.DataFrame({
        "codigo_ibge": pd.to_numeric(df[col("município", "código")], errors="coerce"),
        "municipio": df[next(c for c in df.columns if c.strip().lower() == "município")],
        "var_cod": pd.to_numeric(df[col("variável", "código")], errors="coerce"),
        "ano": pd.to_numeric(df[col("ano", "código")], errors="coerce"),
        "valor": pd.to_numeric(df["Valor"], errors="coerce"),   # "-", "...", "X" viram NaN
    })
    return out.dropna(subset=["codigo_ibge", "var_cod", "ano"])


def fetch_pam_soja(uf: int = UF_MS, table: int = 5457, cache: bool = True) -> pd.DataFrame:
    """PAM da soja por município: área plantada/colhida, produção, rendimento, valor.
    Retorna formato largo: uma linha por município x ano (ano = ano da colheita)."""
    RAW.mkdir(parents=True, exist_ok=True)
    cache_f = RAW / f"pam_soja_uf{uf}_t{table}.csv"
    if cache and cache_f.exists():
        return pd.read_csv(cache_f)

    cls = SIDRA_CLASS[table]
    vars_ = ",".join(str(v) for v in SIDRA_VARS)
    url = (f"https://apisidra.ibge.gov.br/values/t/{table}/n6/in n3 {uf}"
           f"/v/{vars_}/p/all/{cls}/{SOJA_COD}")
    rows = _get(url).json()
    long = _sidra_to_df(rows)
    if long.empty:
        raise ValueError(f"SIDRA tabela {table} não retornou dados. Confira código da tabela/classificação "
                         f"({cls}) com check_sidra_table({table}).")
    long["variavel"] = long["var_cod"].astype(int).map(SIDRA_VARS)
    wide = (long.pivot_table(index=["codigo_ibge", "ano"], columns="variavel",
                             values="valor", aggfunc="first")
            .reset_index())
    names = (long.drop_duplicates("codigo_ibge").set_index("codigo_ibge")["municipio"]
             .str.replace(r"\s*-\s*[A-Z]{2}$", "", regex=True))   # "Dourados - MS" -> "Dourados"
    wide["municipio"] = wide["codigo_ibge"].map(names)
    wide["codigo_ibge"] = wide["codigo_ibge"].astype(int)
    wide["ano"] = wide["ano"].astype(int)
    wide = wide[wide["ano"] >= START_YEAR].sort_values(["codigo_ibge", "ano"]).reset_index(drop=True)

    # Preço implícito realizado: valor (mil R$) / quantidade (t) -> R$/saca de 60 kg
    wide["preco_implicito_rs_saca"] = wide["valor_mil_reais"] * 60 / wide["quantidade_t"]
    wide.loc[~np.isfinite(wide["preco_implicito_rs_saca"]), "preco_implicito_rs_saca"] = np.nan
    wide.to_csv(cache_f, index=False)
    return wide


def check_sidra_table(table: int = 5457) -> None:
    """Imprime classificações e variáveis da tabela (API de metadados do IBGE)
    para você conferir códigos como c782 e 2713 (soja)."""
    meta = _get(f"https://servicodados.ibge.gov.br/api/v3/agregados/{table}/metadados").json()
    print(meta.get("nome"))
    print("Variáveis:", {v["id"]: v["nome"] for v in meta.get("variaveis", [])})
    for c in meta.get("classificacoes", []):
        cats = [(x["id"], x["nome"]) for x in c.get("categorias", []) if "soja" in x["nome"].lower()]
        print(f"Classificação {c['id']} - {c['nome']}: {cats or '(sem soja)'}")


def pam_soja_sidra_fallback(uf: int = UF_MS) -> pd.DataFrame:
    """Tenta a tabela 5457; se falhar, usa a 1612."""
    try:
        return fetch_pam_soja(uf, table=5457)
    except Exception as e:  # noqa: BLE001
        print(f"[aviso] tabela 5457 falhou ({e}); tentando 1612")
        return fetch_pam_soja(uf, table=1612)


def load_municipios(uf: int = UF_MS) -> pd.DataFrame:
    df = pd.read_csv(MUNI_CSV)
    df = df[df["codigo_uf"] == uf][["codigo_ibge", "nome", "latitude", "longitude"]]
    return df.reset_index(drop=True)


def select_soy_municipios(pam: pd.DataFrame, muni: pd.DataFrame,
                          min_area_ha: float = 5000, last_years: int = 10,
                          top_n: int | None = None) -> pd.DataFrame:
    """Municípios com área média de soja relevante nos últimos anos, com coordenadas."""
    ult = pam[pam["ano"] > pam["ano"].max() - last_years]
    area = ult.groupby("codigo_ibge")["area_plantada_ha"].mean().rename("area_media_ha")
    sel = area[area >= min_area_ha].sort_values(ascending=False)
    if top_n:
        sel = sel.head(top_n)
    out = muni.merge(sel.reset_index(), on="codigo_ibge", how="inner")
    return out.sort_values("area_media_ha", ascending=False).reset_index(drop=True)


def fetch_nasa_power(lat: float, lon: float, start: str = f"{START_YEAR}0101",
                     end: str | None = None, key: str | None = None) -> pd.DataFrame:
    """Clima diário de um ponto. Resolução espacial nativa ~0,5 grau: municípios
    próximos recebem valores iguais ou muito parecidos."""
    end = end or date.today().strftime("%Y%m%d")
    cache_f = RAW / "nasa" / f"{key or f'{lat:.3f}_{lon:.3f}'}_{start}_{end}.csv"
    cache_f.parent.mkdir(parents=True, exist_ok=True)
    if cache_f.exists():
        return pd.read_csv(cache_f, index_col="date", parse_dates=True)

    r = _get("https://power.larc.nasa.gov/api/temporal/daily/point", params={
        "parameters": ",".join(NASA_PARAMS), "community": "AG",
        "longitude": lon, "latitude": lat, "start": start, "end": end, "format": "JSON",
    })
    par = r.json()["properties"]["parameter"]
    df = pd.DataFrame({NASA_PARAMS[k]: pd.Series(v) for k, v in par.items() if k in NASA_PARAMS})
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    df.index.name = "date"
    df = df.replace(-999, np.nan).sort_index()
    df.to_csv(cache_f)
    return df


def fetch_climate_municipios(muni_sel: pd.DataFrame, start: str = f"{START_YEAR}0101",
                             end: str | None = None, pause: float = 1.0) -> pd.DataFrame:
    """Baixa o clima de cada município selecionado (com cache em disco).
    Retorna formato longo: codigo_ibge, date, variáveis."""
    frames = []
    n = len(muni_sel)
    for i, row in muni_sel.iterrows():
        print(f"  NASA POWER {i + 1}/{n}: {row['nome']}", end="\r")
        d = fetch_nasa_power(row["latitude"], row["longitude"], start, end, key=str(int(row["codigo_ibge"])))
        d = d.copy()
        d["codigo_ibge"] = int(row["codigo_ibge"])
        d["lat"] = row["latitude"]
        frames.append(d.reset_index())
        time.sleep(pause)
    print()
    return pd.concat(frames, ignore_index=True)


def _sat_vapor_pressure(t_c: pd.Series) -> pd.Series:
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))   # kPa


def _extraterrestrial_radiation(lat_deg: float, doy: np.ndarray) -> np.ndarray:
    """Ra em MJ/m2/dia (FAO-56)."""
    phi = np.radians(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    delta = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1, 1))
    return (24 * 60 / np.pi) * 0.0820 * dr * (
        ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws))


def assign_safra(index: pd.DatetimeIndex) -> np.ndarray:
    """Safra identificada pelo ano da colheita: out-dez de Y-1 e jan-abr de Y -> safra Y.
    Alinha com o ano da PAM. Meses de maio a setembro ficam NaN (entressafra)."""
    m, y = index.month, index.year
    return np.where(m >= 10, y + 1, np.where(m <= 4, y, np.nan))


def climate_features_one(daily: pd.DataFrame, lat: float) -> pd.DataFrame:
    """Features por safra para UM município. `daily` tem índice de datas e colunas
    chuva_mm, tmed, tmax, tmin, umidade, orvalho, rad_mj."""
    d = daily.sort_index().copy()
    doy = d.index.dayofyear.values
    ra = _extraterrestrial_radiation(lat, doy)
    # ET0 de Hargreaves-Samani (mm/dia)
    d["et0"] = 0.0023 * (d["tmed"] + 17.8) * np.sqrt((d["tmax"] - d["tmin"]).clip(lower=0)) * 0.408 * ra
    d["vpd_kpa"] = (_sat_vapor_pressure(d["tmax"]) - _sat_vapor_pressure(d["orvalho"])).clip(lower=0)
    d["deficit_mm"] = d["et0"] - d["chuva_mm"]

    d["safra"] = assign_safra(d.index)
    d = d.dropna(subset=["safra"])
    d["safra"] = d["safra"].astype(int)
    m = pd.Series(d.index.month, index=d.index)
    jf = m.isin([1, 2])        # floração / enchimento de grão
    dez = m == 12              # vegetativo
    ond = m.isin([10, 11])     # plantio / emergência
    mar = m == 3               # maturação

    g = d.groupby("safra")

    def agg(series: pd.Series, how: str, mask: pd.Series | None = None) -> pd.Series:
        s = series.where(mask) if mask is not None else series
        grp = s.groupby(d["safra"])
        return grp.sum(min_count=1) if how == "sum" else grp.mean()

    out = pd.DataFrame({
        "dias_obs": g["chuva_mm"].count(),
        "chuva_safra_mm": agg(d["chuva_mm"], "sum"),
        "chuva_out_nov_mm": agg(d["chuva_mm"], "sum", ond),
        "chuva_dez_mm": agg(d["chuva_mm"], "sum", dez),
        "chuva_jan_fev_mm": agg(d["chuva_mm"], "sum", jf),
        "chuva_mar_mm": agg(d["chuva_mm"], "sum", mar),
        "tmax_media_jan_fev": agg(d["tmax"], "mean", jf),
        "tmin_media_jan_fev": agg(d["tmin"], "mean", jf),
        "dias_tmax_gt32_jan_fev": agg((d["tmax"] > 32).astype(float).where(d["tmax"].notna()), "sum", jf),
        "dias_tmax_gt35_jan_fev": agg((d["tmax"] > 35).astype(float).where(d["tmax"].notna()), "sum", jf),
        "umidade_media_jan_fev": agg(d["umidade"], "mean", jf),
        "rad_media_jan_fev": agg(d["rad_mj"], "mean", jf),
        "vpd_media_jan_fev_kpa": agg(d["vpd_kpa"], "mean", jf),
        "et0_jan_fev_mm": agg(d["et0"], "sum", jf),
        "deficit_hidrico_jan_fev_mm": agg(d["deficit_mm"], "sum", jf),
        "deficit_hidrico_safra_mm": agg(d["deficit_mm"], "sum"),
    })
    out = out[out["dias_obs"] >= 0.9 * 212]   # out-abr tem ~212 dias; exige 90% de cobertura
    return out.reset_index()


def climate_features(clima_long: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for cod, d in clima_long.groupby("codigo_ibge"):
        lat = float(d["lat"].iloc[0])
        f = climate_features_one(d.set_index("date")[list(NASA_PARAMS.values())], lat)
        f.insert(0, "codigo_ibge", int(cod))
        frames.append(f)
    return pd.concat(frames, ignore_index=True)

def fetch_oni() -> pd.DataFrame:
    """ONI trimestral e features por safra: oni_djf (jan-fev, floração) e oni_son_prev (plantio)."""
    txt = _get(ONI_URL).text
    df = pd.read_csv(io.StringIO(txt), sep=r"\s+")
    df.columns = [c.upper() for c in df.columns]          # SEAS YR TOTAL ANOM
    df = df.rename(columns={"YR": "ano", "ANOM": "oni"})
    wide = df.pivot_table(index="ano", columns="SEAS", values="oni")
    out = pd.DataFrame({"safra": wide.index})
    out["oni_djf"] = wide["DJF"].values
    out["oni_jfm"] = wide["JFM"].values
    out["oni_son_prev"] = wide["SON"].shift(1).values     # SON do ano anterior = plantio
    return out.reset_index(drop=True)


def macro_by_safra(ptax: pd.Series, ipca_pct: pd.Series) -> pd.DataFrame:
    """Câmbio médio na safra (out-mar) e fator de correção do IPCA por ano."""
    p = ptax.dropna().to_frame("ptax")
    p["safra"] = assign_safra(p.index)
    p = p.dropna(subset=["safra"])
    p = p[p.index.month.isin([10, 11, 12, 1, 2, 3])]
    cambio = p.groupby(p["safra"].astype(int))["ptax"].mean().rename("ptax_medio_safra")

    fator = build_real_factor(ipca_pct)
    fator_ano = fator.groupby(fator.index.year).mean().rename("fator_ipca_real")
    out = pd.concat([cambio, fator_ano], axis=1).rename_axis("safra").reset_index()
    return out


def build_panel(pam: pd.DataFrame, clima_feat: pd.DataFrame, oni: pd.DataFrame,
                macro: pd.DataFrame, muni_sel: pd.DataFrame) -> pd.DataFrame:
    p = pam[pam["codigo_ibge"].isin(muni_sel["codigo_ibge"])].copy()
    p = p.rename(columns={"ano": "safra"})
    p = p.merge(clima_feat, on=["codigo_ibge", "safra"], how="inner")
    p = p.merge(oni, on="safra", how="left").merge(macro, on="safra", how="left")
    p["preco_implicito_real_rs_saca"] = p["preco_implicito_rs_saca"] * p["fator_ipca_real"]
    p["preco_implicito_usd_saca"] = p["preco_implicito_rs_saca"] / p["ptax_medio_safra"]
    p["log_rendimento"] = np.log(p["rendimento_kg_ha"].where(p["rendimento_kg_ha"] > 0))
    p["sacas_ha"] = p["rendimento_kg_ha"] / 60
    return p.sort_values(["codigo_ibge", "safra"]).reset_index(drop=True)



def write_templates() -> None:
    """Cria modelos de CSV em data/external/ para você preencher com dados da CONAB/CEPEA."""
    EXT.mkdir(parents=True, exist_ok=True)
    (EXT / "custos_conab_ms.csv").write_text(
        "safra,custo_total_rs_ha,parcela_dolarizada\n"
        "# safra = ano da colheita (ex.: 2024 = safra 2023/24); parcela_dolarizada entre 0 e 1\n"
        "# preencha com os custos de produção da CONAB (região/estado de MS) e apague estas linhas\n")
    (EXT / "preco_local_ms.csv").write_text(
        "data,preco_rs_saca\n"
        "# preco recebido pelo produtor (CEPEA/CONAB), mensal ou diario; apague estas linhas\n")


def load_custos(path: str | Path = EXT / "custos_conab_ms.csv") -> pd.DataFrame:
    df = pd.read_csv(path, comment="#")
    if df.empty:
        raise ValueError(f"{path} está vazio. Preencha com os custos da CONAB (ver write_templates()).")
    return df


def load_preco_local(path: str | Path = EXT / "preco_local_ms.csv") -> pd.Series:
    df = pd.read_csv(path, comment="#", parse_dates=["data"])
    if df.empty:
        raise ValueError(f"{path} está vazio. Preencha com preços CEPEA/CONAB (ver write_templates()).")
    return df.set_index("data")["preco_rs_saca"].sort_index()


def estimate_basis(preco_local_rs_saca: pd.Series, cbot_cents_bu: pd.Series, usdbrl: pd.Series) -> pd.Series:
    """Basis implícito em US$/saca: preço local convertido - CBOT convertido (mensal)."""
    bu_per_saca = 60 / 27.2155
    cbot_usd_saca = (cbot_cents_bu / 100) * bu_per_saca
    df = pd.concat({"loc": preco_local_rs_saca, "cbot": cbot_usd_saca, "fx": usdbrl}, axis=1).dropna()
    return (df["loc"] / df["fx"] - df["cbot"]).rename("basis_usd_saca")



_INMET_MAP = [   # (palavras-chave no cabeçalho, nome final)
    (("precipita",), "chuva_mm"),
    (("bulbo seco",), "temp_ar"),
    (("máxima", "ant"), "temp_max"),
    (("maxima", "ant"), "temp_max"),
    (("mínima", "ant"), "temp_min"),
    (("minima", "ant"), "temp_min"),
    (("umidade", "relativa", "hor"), "umidade"),
    (("radia",), "radiacao_kj_m2"),
    (("orvalho", "ponto"), "ponto_orvalho"),
]


def _rename_inmet(cols: list[str]) -> dict[str, str]:
    ren, used = {}, set()
    for c in cols:
        cl = c.lower()
        if cl.startswith("data"):
            ren[c] = "data"
        elif cl.startswith("hora"):
            ren[c] = "hora_utc"
        else:
            for keys, name in _INMET_MAP:
                # "ponto de orvalho" exclui as colunas de máx/mín de orvalho
                if all(k in cl for k in keys) and name not in used:
                    if name == "ponto_orvalho" and ("max" in cl or "máx" in cl or "min" in cl or "mín" in cl):
                        continue
                    ren[c] = name
                    used.add(name)
                    break
    return ren


def fetch_inmet_year_ms(year: int, uf: str = "MS") -> pd.DataFrame:
    """Baixa o ZIP anual do INMET e devolve as estações da UF. Arquivos são grandes
    (centenas de MB); use com parcimônia. Valores -9999 viram NaN; horário em UTC."""
    url = f"https://portal.inmet.gov.br/uploads/dadoshistoricos/{year}.zip"
    r = _get(url, timeout=600)
    frames = []
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        for name in z.namelist():
            if f"_{uf}_" not in name.upper() or not name.lower().endswith(".csv"):
                continue
            with z.open(name) as fh:
                df = pd.read_csv(fh, sep=";", skiprows=8, decimal=",",
                                 encoding="latin-1", na_values=["-9999", "-9999,0"])
            df = df.loc[:, ~df.columns.str.contains("^Unnamed")]
            df = df.rename(columns=_rename_inmet(list(df.columns)))
            keep = [c for c in ["data", "hora_utc", "chuva_mm", "temp_ar", "temp_max", "temp_min",
                                "umidade", "radiacao_kj_m2", "ponto_orvalho"] if c in df.columns]
            df = df[keep].copy()
            hora = df["hora_utc"].astype(str).str.extract(r"(\d{2}):?(\d{2})")
            data = df["data"].astype(str).str.replace("/", "-")
            df["datetime_utc"] = pd.to_datetime(data + " " + hora[0] + ":" + hora[1], errors="coerce")
            df["estacao"] = re.search(r"_([AS]\d{3})_", name).group(1) if re.search(r"_([AS]\d{3})_", name) else name
            frames.append(df)
    if not frames:
        raise ValueError(f"Nenhuma estação {uf} encontrada no ZIP de {year}")
    return pd.concat(frames, ignore_index=True)



def run_all(smoke_test: bool = True, min_area_ha: float = 5000,
            start: str = f"{START_YEAR}-01-01", end: str | None = None) -> dict:
    """Pipeline completo. smoke_test=True usa só 5 municípios (rápido, para validar as APIs)."""
    PROC.mkdir(parents=True, exist_ok=True)

    print("1/6 Macro (BCB SGS)...")
    macro_raw = fetch_macro(start, end)
    macro = macro_by_safra(macro_raw["ptax_venda"], macro_raw["ipca_mensal"])

    print("2/6 PAM soja (IBGE SIDRA)...")
    pam = pam_soja_sidra_fallback(UF_MS)

    print("3/6 Municípios e seleção...")
    muni = load_municipios(UF_MS)
    sel = select_soy_municipios(pam, muni, min_area_ha=min_area_ha, top_n=5 if smoke_test else None)
    print(f"   {len(sel)} municípios selecionados")

    print("4/6 Clima (NASA POWER)...")
    clima = fetch_climate_municipios(sel, start=start.replace("-", ""),
                                     end=end.replace("-", "") if end else None)
    clima_feat = climate_features(clima)

    print("5/6 ONI (NOAA)...")
    oni = fetch_oni()

    print("6/6 Painel...")
    painel = build_panel(pam, clima_feat, oni, macro, sel)
    out_f = PROC / ("painel_soja_ms_smoke.csv" if smoke_test else "painel_soja_ms.csv")
    painel.to_csv(out_f, index=False)
    print(f"Painel salvo em {out_f}: {painel.shape[0]} linhas x {painel.shape[1]} colunas")

    return {"painel": painel, "pam": pam, "clima": clima, "clima_feat": clima_feat,
            "oni": oni, "macro_raw": macro_raw, "macro": macro, "municipios": sel}


if __name__ == "__main__":
    res = run_all(smoke_test=True)
    print(res["painel"].head())
