"""Export dated benchmark evidence for the web strategy monitor."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "previsao"))
from benchmark_soja import HOLDOUT, LABELS, load_market


def main():
    folder = ROOT / "previsao/saidas/benchmark_soja"
    result = json.loads((folder / "resultado.json").read_text())
    market, curves, _ = load_market()
    price = market["price"]
    rows = []
    for key in ("trend", "carry", "trend_carry"):
        path = folder / f"quantidades_{key}.csv"
        q = pd.read_csv(path, parse_dates=["signal_date"]).set_index("signal_date")
        side = np.sign(q.SOYBEAN)
        outcome = market["unit_pnl"].SOYBEAN.shift(-2).reindex(q.index)
        outcome_dates = pd.Series(price.index, index=price.index).shift(-2).reindex(q.index)
        mask = (q.index >= HOLDOUT[0]) & outcome_dates.le(HOLDOUT[1]) & outcome.notna() & side.ne(0)
        records = []
        for date in q.index[mask]:
            records.append({"signalDate": str(date.date()),
                            "outcomeDate": str(outcome_dates.loc[date].date()),
                            "side": int(side.loc[date]),
                            "correct": bool(side.loc[date]*outcome.loc[date] > 0),
                            "flatPrice": bool(outcome.loc[date] == 0)})
        metrics = next(r for r in result["metrics"] if r["strategy"] == key and r["period"] == "holdout")
        rows.append({"id": key, "label": LABELS[key], "side": int(side.iloc[-1]),
                     "strength": float(side.iloc[-1]), "records": records,
                     "metrics": metrics, "quantitiesSha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    last = price.index[-1]
    def symbol(code):
        text = str(int(code))
        return "ZS" + {1:"F",3:"H",5:"K",7:"N",8:"Q",9:"U",11:"X"}[int(text[4:6])] + text[2:4] + ".CBT"
    soy = curves["SOYBEAN"].loc[last]
    export = {"version": 1, "start": HOLDOUT[0], "end": str(last.date()),
              "contract": symbol(soy.PRICE_CONTRACT), "comparisonContract": symbol(soy.CARRY_CONTRACT),
              "price": float(soy.PRICE), "source": "pysystemtrade local CSVs · dated research benchmark",
              "benchmarkSha256": hashlib.sha256((folder/"resultado.json").read_bytes()).hexdigest(),
              "definition": "Direction of adjusted futures move from t+1 close to t+2 close; flat prices are misses; flat signals excluded. Costs do not enter directional hit rate.",
              "strategies": rows}
    target = ROOT / "public/soybean-strategy-benchmark.json"
    target.write_text(json.dumps(export, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n")
    print(f"Exported {sum(len(r['records']) for r in rows)} scored decisions to {target}")


if __name__ == "__main__":
    main()
