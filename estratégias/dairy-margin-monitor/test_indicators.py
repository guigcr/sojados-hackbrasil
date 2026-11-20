import numpy as np, pandas as pd, pytest
from src import indicators as ind

def test_pct_returns():
    s = pd.Series([100., 110., 99.])
    r = ind.pct_returns(s)
    assert pytest.approx(r.iloc[1]) == 0.10 and pytest.approx(r.iloc[2]) == -0.10

def test_zscore_known():
    s = pd.Series([1.,2.,3.,4.,5.])
    z = ind.rolling_zscore(s, 3)
    assert pytest.approx(z.iloc[2]) == 1.0 and pytest.approx(z.iloc[4]) == 1.0

def test_window_return():
    s = pd.Series([100.,101.,102.,103.,104.,110.])
    assert pytest.approx(ind.window_return(s, 5)) == 0.10

def test_max_drawdown():
    s = pd.Series([100., 120., 90., 95.])
    assert pytest.approx(ind.max_drawdown(s, 4)) == 90/120 - 1
