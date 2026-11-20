import os
import re
import sys
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd

START = "2010-01-01"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASTA = os.path.join(ROOT, "dados", "raw", "cbot_legado")
os.makedirs(PASTA, exist_ok=True)
CSV_CONT = os.path.join(PASTA, "zs_continuo.csv")
CSV_CTR = os.path.join(PASTA, "zs_contratos.csv")
CSV_CONT_LONGO = os.path.join(PASTA, "zs_continuo_2000.csv")   # série longa usada no notebook (anual desde 2001)

MONTHS = "FHKNQUX"
MONTH_CODE = {"JAN": "F", "FEB": "G", "MAR": "H", "APR": "J", "MAY": "K", "JUN": "M",
              "JUL": "N", "AUG": "Q", "SEP": "U", "OCT": "V", "NOV": "X", "DEC": "Z"}
ORDEM = "FGHJKMNQUVXZ"
CME_URL = "https://www.cmegroup.com/CmeWS/mvc/Settlements/Futures/Settlements/320/FUT"
CME_HEADERS = {"Accept": "application/json, text/plain, */*",
               "Referer": "https://www.cmegroup.com/markets/agriculture/oilseeds/soybean/settlements.html"}



def parse_price(txt):
    """'1048'4' -> 1048.50 (oitavos) | '-' -> NaN"""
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


def to_contract(label):
    if "TOTAL" in label.upper():
        return None
    m = re.search(r"([A-Za-z]{3})[A-Za-z]*\s*(\d{2,4})", label)
    if not m or m.group(1).upper() not in MONTH_CODE:
        return None
    return f"ZS{MONTH_CODE[m.group(1).upper()]}{m.group(2)[-2:]}"



def baixar_continuo(start=START, end=None):
    import yfinance as yf
    end = end or date.today().isoformat()
    end_incl = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    h = yf.Ticker("ZS=F").history(start=start, end=end_incl, auto_adjust=False)
    if h is None or h.empty:
        return pd.DataFrame()
    h = h.copy()
    h["date"] = pd.to_datetime(h.index).tz_localize(None).strftime("%Y-%m-%d")
    h = h.rename(columns={"Open": "open", "High": "high", "Low": "low",
                          "Close": "close", "Volume": "volume"})
    return h[["date", "open", "high", "low", "close", "volume"]].reset_index(drop=True)


def baixar_yahoo_contratos(start=START, end=None):
    import yfinance as yf
    end = end or date.today().isoformat()
    end_incl = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    frames = []
    for y in range(int(start[:4]), int(end[:4]) + 3):
        for m in MONTHS:
            c = f"ZS{m}{str(y)[-2:]}"
            try:
                h = yf.Ticker(f"{c}.CBT").history(start=start, end=end_incl, auto_adjust=False)
            except Exception:
                h = None
            if h is None or h.empty:
                continue
            h = h.copy()
            h["date"] = pd.to_datetime(h.index).tz_localize(None).strftime("%Y-%m-%d")
            h["contract"] = c
            h = h.rename(columns={"Open": "open", "High": "high", "Low": "low",
                                  "Close": "close", "Volume": "volume"})
            h = h[h["close"] > 0].sort_values("date")
            frames.append(h[["date", "contract", "open", "high", "low", "close", "volume"]])
            print(f"  {c}: {len(h)} linhas")
            time.sleep(1)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def baixar_cme(dias=10):
    from curl_cffi import requests as cffi
    s = cffi.Session()
    s.get("https://www.cmegroup.com/", impersonate="chrome")
    rows = []
    for i in range(dias, -1, -1):
        d = date.today() - timedelta(days=i)
        if d.weekday() >= 5:
            continue
        try:
            r = s.get(CME_URL, params={"strategy": "DEFAULT", "tradeDate": d.strftime("%m/%d/%Y"),
                                       "pageSize": 500},
                      headers=CME_HEADERS, timeout=30, impersonate="chrome")
            r.raise_for_status()
            for it in r.json().get("settlements", []):
                c = to_contract(str(it.get("month", "")))
                if c is None:
                    continue
                rows.append({"date": d.isoformat(), "contract": c,
                             "open": parse_price(it.get("open")), "high": parse_price(it.get("high")),
                             "low": parse_price(it.get("low")), "last": parse_price(it.get("last")),
                             "change": parse_price(it.get("change")), "settle": parse_price(it.get("settle")),
                             "est_volume": parse_int(it.get("volume")),
                             "prior_day_oi": parse_int(it.get("openInterest"))})
            print(f"  CME {d}: ok")
        except Exception as e:
            print(f"  CME {d}: falhou ({e})")
        time.sleep(2)
    return pd.DataFrame(rows)


def montar_contratos(yh, cme):
    keys = ["date", "contract"]
    if not cme.empty and not yh.empty:
        cme2 = cme.copy()
        cme2["close"] = cme2["settle"]
        cme2["volume"] = cme2["est_volume"]
        df = cme2.set_index(keys).combine_first(yh.set_index(keys)).reset_index()
    else:
        df = yh if cme.empty else cme
    for c in ["open", "high", "low", "close", "volume", "settle", "change",
              "last", "est_volume", "prior_day_oi"]:
        if c not in df:
            df[c] = np.nan
    df["settle"] = df["settle"].fillna(df["close"])
    df["est_volume"] = df["est_volume"].fillna(df["volume"])
    df["venc"] = df["contract"].map(lambda c: int(c[3:]) * 100 + ORDEM.index(c[2]))
    cols = ["date", "contract", "open", "high", "low", "close", "volume", "settle",
            "change", "last", "est_volume", "prior_day_oi", "venc"]
    return df[cols].sort_values(["date", "venc"]).reset_index(drop=True)


def carregar(refresh=False, start=START, cme_dias=10):
    """Devolve {'continuo': df, 'contratos': df}. Usa cache em CSV salvo ao lado deste arquivo."""
    if not refresh and os.path.exists(CSV_CONT) and os.path.exists(CSV_CTR):
        return {"continuo": pd.read_csv(CSV_CONT), "contratos": pd.read_csv(CSV_CTR)}
    print("Baixando serie continua (2010-hoje)...")
    cont = baixar_continuo(start)
    print("Baixando contratos (Yahoo)...")
    yh = baixar_yahoo_contratos(start)
    print("Baixando dias recentes (CME)...")
    cme = baixar_cme(cme_dias)
    ctr = montar_contratos(yh, cme)
    cont.to_csv(CSV_CONT, index=False)
    ctr.to_csv(CSV_CTR, index=False)
    print(f"Salvo: {CSV_CONT} ({len(cont)} linhas) | {CSV_CTR} ({len(ctr)} linhas)")
    return {"continuo": cont, "contratos": ctr}


def carregar_continuo(refresh=False, start="2000-01-01"):
    """So a serie continua (ZS=F) desde `start`, com cache em CSV. Usada no notebook para a media
    anual da CBOT. Nao baixa contratos nem CME, entao e rapida (1 requisicao)."""
    if not refresh and os.path.exists(CSV_CONT_LONGO):
        return pd.read_csv(CSV_CONT_LONGO)
    cont = baixar_continuo(start)
    if cont.empty:
        raise RuntimeError("Yahoo nao retornou ZS=F (rate limit? atualize o yfinance).")
    cont.to_csv(CSV_CONT_LONGO, index=False)
    return cont



def retornos(df, col="close", por=None, log=False):
    """Retorno diario. por='contract' calcula dentro de cada vencimento (sem salto de roll).
    log=True -> retorno logaritmico. Assume df ordenado por data (ordena internamente por 'date')."""
    d = df.sort_values(["date"] if por is None else [por, "date"])
    if por is None:
        r = np.log(d[col]).diff() if log else d[col].pct_change()
    else:
        g = d.groupby(por)[col]
        r = g.transform(lambda s: np.log(s).diff()) if log else g.pct_change()
    return r.reindex(df.index)


def retorno_acumulado(r):
    """Retorno acumulado a partir de uma serie de retornos simples."""
    return (1 + r.fillna(0)).cumprod() - 1


def vol_anualizada(r, janela=21, dias_ano=252):
    """Volatilidade anualizada em janela movel (desvio padrao dos retornos * raiz(252))."""
    return r.rolling(janela).std() * np.sqrt(dias_ano)


def resumo_por_ano(cont):
    """Retorno do ano e vol anualizada, a partir da serie continua."""
    c = cont.copy()
    c["ret"] = retornos(c, "close")
    c["ano"] = c["date"].str[:4]
    return c.groupby("ano")["ret"].agg(
        retorno_ano=lambda r: (1 + r.fillna(0)).prod() - 1,
        vol_anual=lambda r: r.std() * np.sqrt(252),
        pregoes="count")


if __name__ == "__main__":
    d = carregar(refresh="--refresh" in sys.argv)
    print("\nContinuo:", d["continuo"].shape, "| Contratos:", d["contratos"].shape)
    print("\nRetorno e vol por ano (serie continua; inclui saltos de roll):")
    print(resumo_por_ano(d["continuo"]).round(4))
