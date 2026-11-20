import numpy as np, pandas as pd, pytest
from src import margin_model as mm

def test_feed_index_base_and_weight():
    feed = pd.DataFrame({"corn":[4.,4.4,4.], "soybean_meal":[300.,300.,330.]})
    fi = mm.feed_cost_index(feed, {"corn":0.5,"soybean_meal":0.5})
    assert fi.iloc[0] == 100.0 and pytest.approx(fi.iloc[1]) == 105.0

def test_ratio_direction():
    milk = pd.Series([18.,18.,18.]); fi = pd.Series([100.,110.,90.])
    r = mm.milk_feed_ratio(milk, fi)
    assert r.iloc[1] < r.iloc[0] < r.iloc[2]

def test_attribution_signs_and_residual():
    # milk flat, corn up -> feed-led, negative margin change, small residual
    n=30
    feed = pd.DataFrame({"corn":np.linspace(4.0,4.6,n), "soybean_meal":[350.]*n,
                         "soybeans":[13.]*n})
    milk = pd.Series([18.]*n)
    a = mm.driver_attribution(milk, feed, {"corn":0.55,"soybean_meal":0.35,"soybeans":0.10}, 20)
    assert a["milk_contrib_pct"] == pytest.approx(0.0, abs=1e-6)
    assert a["feed_total_pct"] < 0
    assert abs(a["residual_pct"]) < 0.5      # first-order approx is tight here
    assert a["read"] == "feed-led"
