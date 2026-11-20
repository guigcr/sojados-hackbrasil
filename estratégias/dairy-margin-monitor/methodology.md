# Methodology

## Data
- **Feed and macro** (corn, soybean meal, soybeans, wheat, USD index, WTI): daily from Yahoo Finance, resampled to a weekly (Friday) grid.
- **Milk** (Class III, butter, cheese block): from a USDA CSV, weekly.
- Everything is aligned to weekly because milk is published weekly/monthly. Forward-filling daily milk would manufacture false volatility and z-scores, so we resample instead.

## Margin proxy
- Each series is rebased to 100. The **feed-cost index** is a weighted basket of the rebased feed components (weights in `config.py`, approximating a lactating-cow ration).
- **Milk-feed ratio = milk (rebased) / feed-cost index.** A simplified stand-in for the USDA milk-feed price ratio. Higher = margins richer; lower = squeezed. The level matters less than its 1-year rolling z-score.

## Metrics
Returns (1/5/20-week equivalents), 20- and 60-day-equivalent moving averages and realised volatility (annualised by sqrt(52)), rolling z-scores (52-week), rolling milk/feed correlation, and 12-week max drawdown.

## Driver attribution
First-order log decomposition: `d ln(ratio) = d ln(milk) - d ln(feed_index)`, with the feed term split by each component's average value-share over the window. The **residual** is reported so the approximation is never hidden.

## Regimes and action flag
Regimes (Normal, Margin Squeezed/Rich, Feed Shock, Milk Momentum, High Volatility, Watchlist Only) are rule-based, thresholds in `config.py`. The action flag (No Trade / Watch / Investigate / Hedge Review) escalates with the number of aligned signals. These are transparent heuristics, not a fitted model.

## Limitations
Margin proxy, not the exact USDA formula. Continuous/proxy price series, not contract-specific futures with roll logic. A screening and monitoring tool, not a trading strategy.
