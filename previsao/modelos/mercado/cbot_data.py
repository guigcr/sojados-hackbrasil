"""
cbot_data.py - dados de soja CBOT (ZS) prontos para trading/quant.

Substitui cme_soybean_settlements.py, yahoo_soybean_history.py e soja_dados.py
(parsers e downloads estavam duplicados nos tres).

Fluxo:
    atualizar()                 -> baixa so o que falta (incremental) e salva em dados/raw/cbot/
    carregar_contratos()        -> long: date, contract, close, volume, open_interest, ...
    serie_continua(ctr)         -> frente por volume, retorno SEMPRE dentro do mesmo contrato
                                   (sem salto artificial de rolagem)

Unidades: precos em centavos de dolar por bushel (ex.: 1048.5 = US$ 10,485/bu).
Contrato ZS = 5.000 bushels -> 1 centavo = US$ 50.

Uso rapido:  python cbot_data.py            (atualiza)
             python cbot_data.py --refresh  (rebaixa tudo desde START)
"""
from __future__ import annotations

import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------- config
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dados" / "raw" / "cbot"
CSV_CTR = DATA / "zs_contratos.csv"             # historico por contrato (Yahoo + CME)
CSV_ZSF = DATA / "zs_continuo_yahoo.csv"        # ZS=F do Yahoo (rolagem NAO ajustada)

START = "2015-01-01"
CONTRACT_SIZE_BU = 5000
USD_PER_CENT = CONTRACT_SIZE_BU / 100           # US$ 50 por centavo

YAHOO_MONTHS = "FHKNQUX"                        # Jan Mar Mai Jul Ago Set Nov
MONTH_CODE = {"JAN": "F", "FEB": "G", "MAR": "H", "APR": "J", "MAY": "K", "JUN": "M",
              "JUL": "N", "AUG": "Q", "SEP": "U", "OCT": "V", "NOV": "X", "DEC": "Z"}
ORDEM = "FGHJKMNQUVXZ"

CME_URL = "https://www.cmegroup.com/CmeWS/mvc/Settlements/Futures/Settlements/320/FUT"
CME_HEADERS = {"Accept": "application/json, text/plain, */*",
               "Referer": "https://www.cmegroup.com/markets/agriculture/oilseeds/soybean/settlements.html"}

COLS = ["date", "contract", "open", "high", "low", "close", "volume", "open_interest", "venc"]


# ----------------------------------------------------------------------------- parsers
def parse_price(txt):
    """CME: "1048'4" -> 1048.5 (oitavos) | "+5'2" -> 5.25 | "-" -> NaN | "1048'4B" -> 1048.5"""
    if txt is None:
        return np.nan
    s = re.sub(r"[A-Za-z]+$", "", str(txt).strip().replace(",", ""))
    if s in ("", "-", "--"):
        return np.nan
    m = re.fullmatch(r"([+-]?)(\d+)(?:'(\d+))?", s)
    if not m:
        try:
            return float(s)
        except ValueError:
            return np.nan
    sign = -1 if m.group(1) == "-" else 1
    return sign * (int(m.group(2)) + (int(m.group(3)) / 8 if m.group(3) else 0))


def parse_int(txt):
    try:
        return int(str(txt).replace(",", "").strip())
    except ValueError:
        return np.nan


def to_contract(label: str):
    """'NOV 2026' / 'Nov 26' / 'NOV 2026 (ZSX6)' -> 'ZSX26' ; None se nao for contrato."""
    if "TOTAL" in label.upper():
        return None
    m = re.search(r"([A-Za-z]{3})[A-Za-z]*\s*(\d{2,4})", label)
    if not m or m.group(1).upper() not in MONTH_CODE:
        return None
    return f"ZS{MONTH_CODE[m.group(1).upper()]}{m.group(2)[-2:]}"


def venc_key(c: str) -> int:
    """'ZSX26' -> 2623 (ordena por vencimento real: ano*100 + posicao do mes)."""
    return int(c[3:]) * 100 + ORDEM.index(c[2])


def _retry(fn, tries=3, wait=3.0):
    last = None
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(wait * (i + 1))
    raise last


# ----------------------------------------------------------------------------- downloads
def _yf_hist(ticker, start, end):
    import yfinance as yf
    end_incl = (date.fromisoformat(end) + timedelta(days=1)).isoformat()   # end do yfinance e exclusivo
    h = yf.Ticker(ticker).history(start=start, end=end_incl, auto_adjust=False)
    if h is None or h.empty:
        return pd.DataFrame()
    h = h.reset_index()
    h["date"] = pd.to_datetime(h["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
    h = h.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"})
    return h[h["close"] > 0][["date", "open", "high", "low", "close", "volume"]]


def baixar_zsf(start=START, end=None) -> pd.DataFrame:
    """ZS=F (Yahoo). Atencao: cada rolagem vira um salto no preco."""
    return _retry(lambda: _yf_hist("ZS=F", start, end or date.today().isoformat()))


def baixar_contrato(ticker: str, inicio: str, fim: str) -> pd.DataFrame:
    """Baixa o histórico de um vencimento específico, com data final inclusiva."""
    historico = _yf_hist(ticker, inicio, fim)
    if historico.empty:
        raise ValueError(f"Yahoo Finance não retornou barras para {ticker}.")
    return historico.assign(contract=ticker, source="Yahoo Finance")


def baixar_yahoo_contratos(start=START, end=None, verbose=True) -> pd.DataFrame:
    end = end or date.today().isoformat()
    frames = []
    for y in range(int(start[:4]), int(end[:4]) + 2):
        for m in YAHOO_MONTHS:
            c = f"ZS{m}{str(y)[-2:]}"
            try:
                h = _retry(lambda: _yf_hist(f"{c}.CBT", start, end), tries=2, wait=2)
            except Exception:  # noqa: BLE001
                h = pd.DataFrame()
            if h.empty:
                continue
            h["contract"] = c
            frames.append(h)
            if verbose:
                print(f"  Yahoo {c}: {len(h)} linhas")
            time.sleep(1)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def baixar_cme(d0: date, d1: date, verbose=True) -> pd.DataFrame:
    """Settlements oficiais da CME (precisam de curl_cffi por causa do anti-bot)."""
    from curl_cffi import requests as cffi
    s = cffi.Session()
    s.get("https://www.cmegroup.com/", impersonate="chrome")
    rows, d = [], d0
    while d <= d1:
        if d.weekday() < 5:
            try:
                def _go(d=d):
                    r = s.get(CME_URL, params={"strategy": "DEFAULT", "tradeDate": d.strftime("%m/%d/%Y"),
                                               "pageSize": 500},
                              headers=CME_HEADERS, timeout=30, impersonate="chrome")
                    r.raise_for_status()
                    return r.json().get("settlements", [])
                items = _retry(_go, tries=2)
                n = 0
                for it in items:
                    c = to_contract(str(it.get("month", "")))
                    if c is None:
                        continue
                    close = parse_price(it.get("settle"))
                    if np.isnan(close):                       # sem settle = dia sem dado (feriado)
                        continue
                    rows.append({"date": d.isoformat(), "contract": c,
                                 "open": parse_price(it.get("open")), "high": parse_price(it.get("high")),
                                 "low": parse_price(it.get("low")), "close": close,
                                 "volume": parse_int(it.get("volume")),
                                 "open_interest": parse_int(it.get("openInterest"))})
                    n += 1
                if verbose:
                    print(f"  CME {d}: {n} contratos")
            except Exception as e:  # noqa: BLE001
                print(f"  CME {d}: falhou ({e})")
            time.sleep(2)
        d += timedelta(days=1)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- montagem
def _finalizar(df: pd.DataFrame) -> pd.DataFrame:
    for c in COLS:
        if c not in df:
            df[c] = np.nan
    df = df.drop_duplicates(["date", "contract"], keep="last")
    df["venc"] = df["contract"].map(venc_key)
    return df[COLS].sort_values(["date", "venc"]).reset_index(drop=True)


def montar_contratos(yh: pd.DataFrame, cme: pd.DataFrame) -> pd.DataFrame:
    """CME (oficial) tem prioridade onde existir; Yahoo preenche o resto."""
    keys = ["date", "contract"]
    if yh.empty and cme.empty:
        return pd.DataFrame(columns=COLS)
    if yh.empty:
        return _finalizar(cme.copy())
    if cme.empty:
        return _finalizar(yh.copy())
    df = cme.set_index(keys).combine_first(yh.set_index(keys)).reset_index()
    return _finalizar(df)


def atualizar(refresh=False, start=START, cme_dias=10, usar_cme=True) -> pd.DataFrame:
    """Incremental: se ja existe cache, baixa so a partir da ultima data (com folga de 5 dias)."""
    DATA.mkdir(parents=True, exist_ok=True)
    hoje = date.today()
    antigo = pd.DataFrame()
    if CSV_CTR.exists() and not refresh:
        antigo = pd.read_csv(CSV_CTR)
        ini = (pd.to_datetime(antigo["date"].max()) - pd.Timedelta(days=5)).date().isoformat()
    else:
        ini = start
    print(f"Yahoo contratos desde {ini}...")
    yh = baixar_yahoo_contratos(ini, hoje.isoformat())
    cme = pd.DataFrame()
    if usar_cme:
        print("CME settlements recentes...")
        try:
            cme = baixar_cme(hoje - timedelta(days=cme_dias), hoje)
        except Exception as e:  # noqa: BLE001
            print(f"  CME indisponivel ({e}); seguindo so com Yahoo.")
    novo = montar_contratos(yh, cme)
    if not antigo.empty:
        # novo vem depois -> keep="last" deixa o dado mais recente ganhar
        novo = _finalizar(pd.concat([antigo, novo], ignore_index=True))
    novo.to_csv(CSV_CTR, index=False)
    try:
        baixar_zsf(start).to_csv(CSV_ZSF, index=False)
    except Exception as e:  # noqa: BLE001
        print(f"ZS=F falhou: {e}")
    print(f"Salvo {CSV_CTR}: {len(novo)} linhas, ate {novo['date'].max()}")
    return novo


def carregar_contratos() -> pd.DataFrame:
    if not CSV_CTR.exists():
        raise FileNotFoundError(f"{CSV_CTR} nao existe. Rode atualizar() primeiro.")
    return pd.read_csv(CSV_CTR)


def carregar_zsf() -> pd.DataFrame:
    if not CSV_ZSF.exists():
        raise FileNotFoundError(f"{CSV_ZSF} nao existe. Rode atualizar() primeiro.")
    return pd.read_csv(CSV_ZSF)


# ----------------------------------------------------------------------------- serie continua
def serie_continua(ctr: pd.DataFrame, min_volume=0) -> pd.DataFrame:
    """Contrato da frente = o de maior volume no dia, sem nunca voltar para um vencimento anterior.
    O retorno do dia e calculado entre o fechamento de hoje e o de ontem DO MESMO contrato,
    entao a rolagem nao cria retorno falso.

    Saida: date, contract, open, high, low, close, volume, ret, roll (True no dia da troca)."""
    c = ctr.dropna(subset=["close"]).copy()
    close = c.pivot(index="date", columns="contract", values="close").sort_index()
    vol = c.pivot(index="date", columns="contract", values="volume").reindex(close.index)
    vol = vol.where(vol > min_volume)
    venc = pd.Series({k: venc_key(k) for k in close.columns})

    # contrato escolhido por dia: maior volume; sem volume -> menor vencimento disponivel
    # Evita idxmax em linhas inteiramente NA (deprecated no pandas e será erro
    # em versões futuras). O fallback por vencimento cobre essas sessões.
    escolha = vol.fillna(-np.inf).idxmax(axis=1)
    escolha = escolha.where(vol.notna().any(axis=1))
    fallback = close.apply(lambda r: venc[r.dropna().index].idxmin() if r.notna().any() else None, axis=1)
    escolha = escolha.fillna(fallback)
    ordem = escolha.map(venc)
    escolha = ordem.cummax().map({v: k for k, v in venc.items()})      # monotono: so avanca

    prev = close.shift(1)
    idx = np.arange(len(close))
    col = pd.Index(close.columns).get_indexer(escolha)
    ok = col >= 0
    px = np.where(ok, close.to_numpy()[idx, np.where(ok, col, 0)], np.nan)
    px_prev = np.where(ok, prev.to_numpy()[idx, np.where(ok, col, 0)], np.nan)

    out = pd.DataFrame({"date": close.index, "contract": escolha.values, "close": px, "ret": px / px_prev - 1})
    out["roll"] = out["contract"] != out["contract"].shift(1)
    ohlv = c.set_index(["date", "contract"])[["open", "high", "low", "volume"]]
    out = out.join(ohlv, on=["date", "contract"])
    out = out.dropna(subset=["close"]).reset_index(drop=True)
    return out[["date", "contract", "open", "high", "low", "close", "volume", "ret", "roll"]]


def serie_zsf(zsf: pd.DataFrame, limite_roll=0.06) -> pd.DataFrame:
    """Fallback quando so ha o ZS=F: retorno simples, zerando saltos > limite_roll (provavel rolagem)."""
    d = zsf.sort_values("date").reset_index(drop=True).copy()
    d["contract"] = "ZS=F"
    d["ret"] = d["close"].pct_change()
    d["roll"] = d["ret"].abs() > limite_roll
    d.loc[d["roll"], "ret"] = np.nan
    return d[["date", "contract", "open", "high", "low", "close", "volume", "ret", "roll"]]


# ----------------------------------------------------------------------------- demo (sem internet)
def dados_sinteticos(n=1500, seed=7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Passeio aleatorio com leve momentum, so para testar o notebook sem rede.
    Devolve (continua, contratos). NAO e dado real."""
    rng = np.random.default_rng(seed)
    datas = pd.bdate_range(end=date.today(), periods=n).strftime("%Y-%m-%d")
    r = np.zeros(n)
    for i in range(1, n):
        r[i] = 0.03 * r[i - 1] + rng.normal(0.0001, 0.012)
    close = 1000 * np.exp(np.cumsum(r))
    cont = pd.DataFrame({"date": datas, "contract": "SINT", "open": close, "high": close * 1.006,
                         "low": close * 0.994, "close": close,
                         "volume": rng.integers(50_000, 150_000, n), "ret": pd.Series(close).pct_change().values,
                         "roll": False})
    return cont, pd.DataFrame()


if __name__ == "__main__":
    atualizar(refresh="--refresh" in sys.argv)
