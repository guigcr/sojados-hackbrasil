"""Configuration: tickers, feed-ration weights, window lengths, and every
regime/action threshold. These are transparent heuristics, not a fitted model.
Change them here and the whole tool changes. Nothing is hidden downstream.
"""

# Yahoo Finance symbols for the feed + macro complex (all on the free feed).
FEED_TICKERS = {
    "ZC=F": "corn",          # corn, $/bushel
    "ZM=F": "soybean_meal",  # soybean meal, $/short ton
    "ZS=F": "soybeans",      # soybeans, $/bushel
    "ZW=F": "wheat",         # wheat, $/bushel
}
MACRO_TICKERS = {
    "DX-Y.NYB": "usd_index",  # US dollar index
    "CL=F": "wti_oil",        # WTI crude, $/bbl
}

# Feed-ration weights for the cost basket (approximate, configurable).
FEED_WEIGHTS = {"corn": 0.55, "soybean_meal": 0.35, "soybeans": 0.10}

MILK_PRICE_COL = "class_iii"   # Class III milk, $/cwt (the margin driver)

# --- frequency and windows (weekly-aligned: milk data is weekly/monthly) ---
RESAMPLE = "W-FRI"
PERIODS_PER_YEAR = 52
W_SHORT = 4     # ~1 month
W_MED = 12      # ~1 quarter
W_LONG = 52     # ~1 year

# --- regime thresholds (all explicit, all editable) ---
RATIO_Z_SQUEEZE = -1.5     # milk-feed ratio z below this -> margins squeezed
RATIO_Z_RICH = 1.5         # ... above this -> margins rich
FEED_SHOCK_4W_RET = 0.04   # feed basket up >4% over 4 weeks -> feed shock
MILK_MOMENTUM_4W_RET = 0.05  # |milk 4w return| above this -> milk momentum
HIGHVOL_RATIO = 1.15       # short vol / medium vol above this -> high-vol regime
MOVE_Z_THRESHOLD = 2.0     # |weekly-return z| above this -> unusual move
