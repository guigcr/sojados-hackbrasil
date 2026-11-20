import sys
import time
from datetime import date

from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dados" / "raw" / "cbot_legado"
DATA.mkdir(parents=True, exist_ok=True)

MONTHS = "FHKNQUX"  # Jan, Mar, May, Jul, Aug, Sep, Nov
KEYS = ["date", "contract"]
COLS = ["date", "contract", "settlement", "prior_settlement", "change", "volume",
        "open_interest", "prior_day_oi", "last", "estimated_volume"]


def tickers(y0, y1):
    return [f"ZS{m}{str(y)[-2:]}" for y in range(y0, y1 + 1) for m in MONTHS]


def fetch(contract, start, end):
    h = yf.Ticker(f"{contract}.CBT").history(start=start, end=end, auto_adjust=False)
    if h is None or h.empty:
        return None
    h = h.reset_index()
    h["date"] = pd.to_datetime(h["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
    h["contract"] = contract
    h = h.rename(columns={"Close": "settlement", "Volume": "volume"})
    h = h[h["settlement"].notna() & (h["settlement"] > 0)]
    h = h.sort_values("date")
    h["prior_settlement"] = h["settlement"].shift(1)
    h["change"] = h["settlement"] - h["prior_settlement"]
    return h[["date", "contract", "settlement", "prior_settlement", "change", "volume"]]


def main(start, end, out):
    y0, y1 = int(start[:4]), int(end[:4]) + 2  # inclui vencimentos futuros
    frames = []
    for c in tickers(y0, y1):
        try:
            f = fetch(c, start, end)
        except Exception as e:
            print(f"{c}: erro {e}")
            f = None
        print(f"{c}: {0 if f is None else len(f)} linhas")
        if f is not None:
            frames.append(f)
        time.sleep(1)
    if not frames:
        sys.exit("Nada baixado. Veja as mensagens acima (rate limit? atualize o yfinance).")
    yh = pd.concat(frames, ignore_index=True)

    try:  # CME (oficial) tem prioridade onde existir
        cme = pd.read_csv(DATA / "zs_master.csv")
        df = cme.set_index(KEYS).combine_first(yh.set_index(KEYS)).reset_index()
        print(f"Mesclado com CME: {len(cme)} linhas oficiais")
    except FileNotFoundError:
        df = yh
        for c in ["open_interest", "prior_day_oi", "last", "estimated_volume"]:
            df[c] = pd.NA

    df = df.sort_values(["contract", "date"])
    if "prior_day_oi" not in df:
        df["prior_day_oi"] = pd.NA
    df["prior_day_oi"] = df["prior_day_oi"].fillna(df.groupby("contract")["open_interest"].shift(1))
    df = df.reindex(columns=COLS).sort_values(["date", "contract"])
    df.to_csv(out, index=False)
    print(f"Salvo {len(df)} linhas, {df['contract'].nunique()} contratos, "
          f"{df['date'].min()} a {df['date'].max()} em {out}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main("2023-01-01", date.today().isoformat(), str(DATA / "zs_historico.csv"))
    elif len(sys.argv) == 4:
        main(*sys.argv[1:])
    else:
        sys.exit(f"uso: python {sys.argv[0]} [AAAA-MM-DD AAAA-MM-DD saida.csv]")
