import re
import sys
import time
from datetime import date, datetime, timedelta

import pandas as pd
from pathlib import Path

from curl_cffi import requests

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dados" / "raw" / "cbot_legado"
DATA.mkdir(parents=True, exist_ok=True)

PRODUCT_ID = 320  # Soybean futures
URL = f"https://www.cmegroup.com/CmeWS/mvc/Settlements/Futures/Settlements/{PRODUCT_ID}/FUT"
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.cmegroup.com/markets/agriculture/oilseeds/soybean/settlements.html",
}
MONTH_CODE = {"JAN": "F", "FEB": "G", "MAR": "H", "APR": "J", "MAY": "K", "JUN": "M",
              "JUL": "N", "AUG": "Q", "SEP": "U", "OCT": "V", "NOV": "X", "DEC": "Z"}


def parse_price(txt):
    """'1048'4' -> 1048.50 | '+5'2' -> 5.25 | '-' / '' -> None. Fracao em oitavos."""
    if txt is None:
        return None
    s = str(txt).strip().replace(",", "")
    s = re.sub(r"[A-Za-z]+$", "", s)  # remove sufixos B/A (bid/ask)
    if s in ("", "-", "--", "UNCH"):
        return None
    m = re.fullmatch(r"([+-]?)(\d+)(?:'(\d+))?", s)
    if not m:
        try:
            return float(s)
        except ValueError:
            return None
    sign = -1 if m.group(1) == "-" else 1
    return sign * (int(m.group(2)) + (int(m.group(3)) / 8 if m.group(3) else 0))


def parse_int(txt):
    try:
        return int(str(txt).replace(",", "").strip())
    except ValueError:
        return None


def to_contract(label):
    """'NOV 2026' / 'Nov 26' / 'NOV 2026 (ZSX6)' -> 'ZSX26'. None se nao for contrato."""
    if "TOTAL" in label.upper():
        return None
    m = re.search(r"([A-Za-z]{3})[A-Za-z]*\s*(\d{2,4})", label)
    if not m or m.group(1).upper() not in MONTH_CODE:
        return None
    return f"ZS{MONTH_CODE[m.group(1).upper()]}{m.group(2)[-2:]}"


def fetch_day(session, d):
    params = {"strategy": "DEFAULT", "tradeDate": d.strftime("%m/%d/%Y"), "pageSize": 500}
    r = session.get(URL, params=params, headers=HEADERS, timeout=30, impersonate="chrome")
    if r.status_code != 200:
        print(f"  URL: {r.url}\n  STATUS: {r.status_code}\n  CORPO: {r.text[:300]!r}")
        r.raise_for_status()
    js = r.json()
    items = js.get("settlements", [])
    rows = []
    for s in items:
        contract = to_contract(str(s.get("month", "")))
        if contract is None:
            continue
        settle, change = parse_price(s.get("settle")), parse_price(s.get("change"))
        vol = parse_int(s.get("volume"))
        rows.append({
            "date": d.isoformat(),
            "contract": contract,
            "settlement": settle,
            "prior_settlement": (settle - change) if settle is not None and change is not None else None,
            "change": change,
            "volume": vol,
            "open_interest": parse_int(s.get("openInterest")),
            "last": parse_price(s.get("last")),
            "estimated_volume": vol,
        })
    if items and not rows:
        print("  Nenhum contrato reconhecido. Exemplo bruto:", items[0])
    return rows


COLS = ["date", "contract", "settlement", "prior_settlement", "change", "volume",
        "open_interest", "prior_day_oi", "last", "estimated_volume"]


def main(start, end, out):
    d0 = datetime.strptime(start, "%Y-%m-%d").date()
    d1 = datetime.strptime(end, "%Y-%m-%d").date()
    session = requests.Session()
    session.get("https://www.cmegroup.com/", impersonate="chrome")
    all_rows, d = [], d0
    while d <= d1:
        if d.weekday() < 5:
            try:
                rows = fetch_day(session, d)
                all_rows += rows
                print(f"{d} -> {len(rows)} contratos")
            except Exception as e:
                print(f"{d} falhou: {e}")
            time.sleep(2)
        d += timedelta(days=1)
    new = pd.DataFrame(all_rows)
    try:  # MODO ACUMULAR: junta com o que ja existe no arquivo, sem duplicar
        old = pd.read_csv(out)
        df = pd.concat([old, new], ignore_index=True) if not new.empty else old
    except FileNotFoundError:
        df = new
    if not df.empty:
        df = df.drop_duplicates(["date", "contract"], keep="last")
        df = df.sort_values(["contract", "date"])
        df["prior_day_oi"] = df.groupby("contract")["open_interest"].shift(1)
        df = df[COLS].sort_values(["date", "contract"])
    df.to_csv(out, index=False)
    print(f"Arquivo {out}: {len(df)} linhas, {df['date'].nunique() if not df.empty else 0} datas")


if __name__ == "__main__":
    # Sem argumentos: pega os ultimos 10 dias e acumula em zs_master.csv
    if len(sys.argv) == 1:
        hoje = date.today()
        main((hoje - timedelta(days=10)).isoformat(), hoje.isoformat(), str(DATA / "zs_master.csv"))
    elif len(sys.argv) == 4:
        main(*sys.argv[1:])
    else:
        sys.exit(f"uso: python {sys.argv[0]} [AAAA-MM-DD AAAA-MM-DD saida.csv]")
