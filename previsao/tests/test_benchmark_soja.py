"""Accounting and time-boundary checks for the soybean benchmark."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmark_soja import (ASSETS, CAPITAL, MULT, bootstrap_ci, carry_signal,
                            causal_predictions, daily_rows, metrics, simulate)


class BenchmarkTests(unittest.TestCase):
    def market(self, n=8):
        index = pd.bdate_range("2020-01-01", periods=n)
        price = pd.DataFrame(100., index=index, columns=ASSETS)
        pnl = pd.DataFrame(0., index=index, columns=ASSETS)
        contract = pd.DataFrame(20201100, index=index, columns=ASSETS)
        return {"price": price, "unit_pnl": pnl, "contract": contract}

    def test_signal_needs_full_session_before_execution(self):
        market = self.market()
        q = market["price"]*0
        q.iloc[0, 0] = 1
        market["unit_pnl"].iloc[:, 0] = 100
        bt = simulate(market, q, "2020", "2021", bps=0, commission=0)
        self.assertEqual(bt.gross.iloc[:2].sum(), 0)
        self.assertAlmostEqual(bt.gross.iloc[2], 100/CAPITAL)
        self.assertAlmostEqual(bt.gross.sum(), 100/CAPITAL)

    def test_fees_worsen_a_loss_and_charge_entry_exit(self):
        market = self.market()
        q = market["price"]*0
        q["SOYBEAN"] = 1.
        market["unit_pnl"]["SOYBEAN"] = -100.
        free = simulate(market, q, "2020", "2021", bps=0, commission=0)
        paid = simulate(market, q, "2020", "2021", bps=2, commission=2.5)
        self.assertLess(paid.net.sum(), free.net.sum())
        expected = 2*(100*MULT.SOYBEAN*2/10000+2.5)/CAPITAL
        self.assertAlmostEqual(paid.cost.sum(), expected)

    def test_new_window_inherits_no_pre_cutoff_position(self):
        market=self.market()
        q=market["price"]*0
        q["SOYBEAN"]=1.
        bt=simulate(market,q,str(q.index[3].date()),"2021",bps=0,commission=0)
        self.assertEqual(bt.active.iloc[:2].sum(),0)
        self.assertEqual(bt.active.iloc[2],1)

    def test_roll_charges_both_legs_without_fabricating_pnl(self):
        market = self.market()
        market["contract"].iloc[4:, 0] = 20211100
        q = market["price"]*0
        q["SOYBEAN"] = 1.
        bt = simulate(market, q, "2020", "2021", bps=0, commission=2.5)
        # Initial entry + roll close/open + final exit = four sides.
        self.assertAlmostEqual(bt.cost.sum(), 4*2.5/CAPITAL)
        self.assertEqual(bt.gross.sum(), 0)

    def test_changing_hedge_ratio_cannot_create_price_profit(self):
        market = self.market()
        q = market["price"]*0
        q["SOYBEAN"] = np.linspace(-1, -2, len(q))
        q["SOYMEAL"] = 1.
        bt = simulate(market,q,"2020","2021",bps=0,commission=0)
        self.assertEqual(bt.net.sum(),0)

    def test_additive_fixed_capital_not_implicit_compounding(self):
        market = self.market()
        q = market["price"]*0
        q["SOYBEAN"] = 1.
        market["unit_pnl"]["SOYBEAN"] = 1000.
        bt = simulate(market,q,"2020","2021",bps=0,commission=0)
        self.assertAlmostEqual(bt.equity.iloc[-1],1.06)

    def test_first_loss_counts_in_drawdown(self):
        bt = pd.DataFrame({"net":[-.1,0.],"cost":[0.,0.],"active":[1,1],
                           "turnover":[0.,0.],"equity":[.9,.9]},
                          index=pd.bdate_range("2020-01-01",periods=2))
        self.assertAlmostEqual(metrics(bt)["max_drawdown"],-.1)

    def test_training_labels_must_be_realized_by_fit_time(self):
        index = pd.bdate_range("2020-01-01",periods=12)
        x = pd.DataFrame({"time": np.arange(12.)},index=index)
        # Each label contains its realization time, two sessions later.
        y = pd.Series(np.arange(12.)+2,index=index)
        class Audit:
            def fit(self, X, target):
                self.latest_realization = target.max()
                return self
            def predict(self, X):
                if self.latest_realization > X[0,0]:
                    raise AssertionError("Training label crosses the fit cutoff")
                return np.zeros(len(X))
        p = causal_predictions(x,y,Audit,min_train=3,window=6,step=2,horizon=2)
        self.assertTrue(p.notna().any())

    def test_future_mutation_does_not_change_earlier_predictions(self):
        index = pd.bdate_range("2020-01-01",periods=30)
        x = pd.DataFrame({"time":np.arange(30.)},index=index)
        y = pd.Series(np.arange(30.),index=index)
        class Mean:
            def fit(self, X, target): self.mean = target.mean(); return self
            def predict(self, X): return np.full(len(X),self.mean)
        first=causal_predictions(x,y,Mean,min_train=3,step=3)
        changed=x.copy(); changed.iloc[20:]=99999
        target=y.copy(); target.iloc[20:]=99999
        second=causal_predictions(changed,target,Mean,min_train=3,step=3)
        pd.testing.assert_series_equal(first.iloc[:20],second.iloc[:20])

    def test_daily_row_does_not_fill_from_another_time(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"quotes.csv"
            path.write_text("DATETIME,PRICE,CARRY\n2020-01-02 18:00:00,100,99\n2020-01-02 23:00:00,101,\n")
            row=daily_rows(path).iloc[0]
            self.assertEqual(row.PRICE,101)
            self.assertTrue(pd.isna(row.CARRY))

    def test_carry_sign_accounts_for_earlier_reference_month(self):
        index=pd.bdate_range("2020-01-01",periods=100)
        backward=pd.DataFrame({"PRICE":100.,"CARRY":110.,
                               "PRICE_CONTRACT":20201100,"CARRY_CONTRACT":20200900},index=index)
        self.assertEqual(carry_signal(backward,index).iloc[-1],1.)
        backward["CARRY"]=90.
        self.assertEqual(carry_signal(backward,index).iloc[-1],-1.)

    def test_bootstrap_pairing_cancels_identical_returns(self):
        a=np.linspace(-.02,.03,100)
        result=bootstrap_ci(a,a,reps=100)
        self.assertEqual(result["annual_return_difference_ci95"],[0.,0.])


if __name__ == "__main__":
    unittest.main()
