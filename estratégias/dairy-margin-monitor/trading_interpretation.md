# Trading interpretation

The tool answers five questions each day:

1. **Are margins squeezed or rich vs history?** -> milk-feed ratio z-score.
2. **Milk-led or feed-led?** -> driver attribution (which side moved the ratio).
3. **Is the move statistically unusual?** -> return z-scores and the >2sd flag.
4. **Is volatility rising enough to require caution?** -> short vs medium realised vol.
5. **What should the trader watch today?** -> regime, action flag, watchpoints.

## Reading the action flag
- **No Trade** nothing unusual.
- **Watch** one metric abnormal; wait for confirmation.
- **Investigate** several signals aligned; look before the move extends.
- **Hedge Review** margin at an extreme *and* unstable; review downside protection or spread exposure.

The tool never issues buy/sell calls. It surfaces setups for a human to judge.

## Why milk-led vs feed-led matters
A squeezed margin driven by falling milk is a demand/price story; one driven by rising feed is a cost story. They call for different responses (output/hedging vs feed-cost hedging or spread trades), so attribution changes the action, not just the headline.
