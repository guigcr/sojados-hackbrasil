"""Adaptadores para fontes históricas já existentes no projeto."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MIRROR_BARS = PROJECT_ROOT / "estratégias" / "Mirror-Market" / "data" / "history" / "contract_bars.csv"


def load_mirror_market_bars(path: Path = DEFAULT_MIRROR_BARS,
                            commodity: str = "Soybeans") -> pd.DataFrame:
    """Lê o CSV de barras do Mirror Market e padroniza para o motor ZS.

    O arquivo do Mirror Market mistura commodities e usa nomes CamelCase.
    Este adaptador filtra a commodity exata e mantém `fetched_date` para auditoria.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de barras do Mirror Market não encontrado: {path}")
    raw = pd.read_csv(path, low_memory=False)
    required = {"commodity", "ticker", "Date", "Open", "High", "Low", "Close", "Volume"}
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError("CSV do Mirror Market sem colunas: " + ", ".join(sorted(missing)))
    selected = raw.loc[raw["commodity"].astype(str).str.casefold() == commodity.casefold()].copy()
    if selected.empty:
        available = sorted(raw["commodity"].dropna().astype(str).unique())
        raise ValueError(f"Commodity {commodity!r} não encontrada. Disponíveis: {available}")
    selected = selected.rename(columns={
        "Date": "date", "ticker": "contract", "Open": "open", "High": "high",
        "Low": "low", "Close": "close", "Volume": "volume",
    })
    selected["contract"] = selected["contract"].astype(str).str.replace(r"\.CBT$", "", regex=True)
    columns = ["date", "contract", "open", "high", "low", "close", "volume"]
    if "fetched_date" in selected:
        columns.append("fetched_date")
    return selected[columns].sort_values(["date", "contract"]).reset_index(drop=True)


def load_standard_bars(path: Path) -> pd.DataFrame:
    """Lê um CSV normalizado com date, contract, open, close e colunas opcionais."""
    data = pd.read_csv(path)
    required = {"date", "contract", "open", "close"}
    missing = required.difference(data.columns)
    if missing:
        raise ValueError("CSV normalizado sem colunas: " + ", ".join(sorted(missing)))
    # série contínua usa volume para selecionar o contrato e espera OHLCV.
    data["contract"] = data["contract"].astype(str).str.replace(r"\.CBT$", "", regex=True)
    for column in ("high", "low", "volume"):
        if column not in data:
            data[column] = pd.NA
    return data
