# Dairy Margin & Hedge Signal Monitor

A Python decision-support tool for dairy and soft-commodity market monitoring. It tracks the milk-feed margin, computes returns, volatility, moving averages, z-scores, and correlations, classifies the margin regime, and writes a daily market note a trader can read in 30 seconds. Not a trading strategy and not a buy/sell call: it flags whether the dairy margin setup deserves review.

## Sample output

**Latest regime:** Margin Squeezed + Milk Momentum + High Volatility  |  **Action flag: Hedge Review**

**Why:** The milk-feed ratio is at a -1.7 one-year z-score while short-horizon volatility is above its medium-horizon average.

**Driver read:** The four-week margin move (-7.1%) is primarily milk-led: milk contributed -5.6pp versus feed -1.8pp, so this is not a broad feed-cost shock.

**Desk use:** Not a buy/sell signal. It flags whether the dairy margin setup deserves trader review, hedge discussion, or deeper fundamental research.

[Read the full sample daily market note](latest_market_note.md)

![Milk-feed margin ratio with regime bands](dashboard_snapshot.png)

## Quick read for recruiters / traders

This project demonstrates:
- commodity-market curiosity: milk-feed margin, feed-cost basket, dairy pricing drivers
- analytical ability: returns, volatility, z-scores, correlations, moving averages
- Python ability: clean pandas modules, a CLI, a notebook, and unit tests
- trading-desk judgment: flags abnormal regimes and attributes the driver without pretending to generate buy/sell calls
- communication: a daily market note written for a trader, not a data scientist
- The notebook is only the walkthrough; the core logic lives in plain Python modules and can be run from the CLI.

## Why it matters to a dairy desk

Dairy producer margins are driven by feed costs, mostly corn and soybean meal. The milk-feed ratio (a simplified version of the USDA milk-feed price ratio) is something dairy participants actually watch. This tool turns raw prices into a daily read on whether margins are normal, squeezed, rich, or worth investigating, and crucially whether the move is milk-led or feed-led, which changes the trade response.

## How it works

- Pulls the feed and macro complex (corn, soybean meal, soybeans, wheat, USD index, WTI) live from Yahoo Finance; reads milk from a USDA CSV. Everything is aligned to a weekly grid so volatility and correlations are honest.
- Computes returns, annualised volatility, moving averages, rolling z-scores, and correlations.
- Builds the milk-feed ratio, attributes the margin move into milk vs feed contributions (with the residual shown), classifies the regime, assigns a conservative action flag, and writes the daily note.

```
src/        fetch_data, indicators, margin_model, regimes, note_writer, cli
config.py   tickers, feed weights, and every threshold (editable)
notebooks/  narrative walkthrough (renders on GitHub)
tests/      unit tests for indicators, margin model, regimes
docs/       methodology, trading interpretation, contract/roll notes, case study
```

## How to run

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.cli --sample                                  # offline demo
python -m src.cli --live --milk-csv data/usda_milk.csv      # real feed/macro + your milk file
pytest -q
jupyter notebook notebooks/dairy_margin_monitor.ipynb
```

## Method notes

- The margin proxy is a simplified milk-feed price ratio, not the exact USDA formula; feed-ration weights are editable in `config.py`.
- The driver attribution is a first-order log decomposition; the residual is reported so the approximation is never hidden.
- Regime and action rules are transparent heuristics, not a fitted model. Every threshold is visible in `config.py`.

## Limitations

- Sample data is synthetic and labelled; only `--live` returns real market numbers.
- This is a screening and monitoring tool, not a trading strategy. See `docs/contracts.md` for the CME Class III/IV futures and contract-roll extension a production version would need.
