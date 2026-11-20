"""Publish separately labelled swing evidence; never promote a live strategy."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]


def swing_summary(row):
    return {"id": row["id"], "config": row["config"],
            "roundTripWinRate": row["round_trip_win_rate"],
            "trades": row["closed_trades"], "wins": row["winning_trades"],
            "profitFactor": row["profit_factor"], "netSharpe": row["sharpe"],
            "wilson95": row["wilson95"], "blockInterval95": row["block_win_rate_ci95"],
            "netExpectancyUsd": row["net_expectancy_usd"],
            "averageWinUsd": row["average_win_usd"], "averageLossUsd": row["average_loss_usd"]}


def main():
    source = ROOT / "previsao/saidas/estrategias_alternativas_soja/resultado.json"
    result = json.loads(source.read_text())
    if result["live_promoted"]:
        raise ValueError("Research export cannot promote a live strategy.")
    validations = {row["id"]: row for row in result["swing_validation"]}
    models = [{"validation": swing_summary(validations[row["id"]]),
               "comparison": swing_summary(row)} for row in result["swing_final"]]
    payload = {"version": 1, "metric": "net_profitable_closed_trades",
               "validationPeriod": result["protocol"]["validation"],
               "comparisonPeriod": result["protocol"]["comparison"],
               "prospectiveConfirmed": False, "livePromoted": False,
               "swingCriteriaMet": result["swing_historical_criteria_met"],
               "selectedSwingId": result["selected_swing"]["id"] if result["selected_swing"] else None,
               "dailyTrials": result["daily_trials_this_round"],
               "swingTrials": result["swing_trials_this_round"],
               "selectedDaily": result["selected_daily"], "models": models,
               "illustrativeId": "carry_tp0.5_sl2.5",
               "illustrativeSelection": "posthoc_example_failed_validation",
               "sourceSha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    target = ROOT / "public/soybean-alternatives-research.json"
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    print(target)


if __name__ == "__main__":
    main()
