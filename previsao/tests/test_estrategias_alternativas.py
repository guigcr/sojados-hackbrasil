"""Delayed swing fills, net trade outcomes and seasonal label availability."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchmark_soja import ASSETS,CAPITAL,MULT
from estrategias_alternativas_soja import choose_swing,seasonal_signal,swing_backtest


class AlternativeStrategyTests(unittest.TestCase):
    def fixture(self,tail):
        values=np.r_[100+np.sin(np.arange(140)),tail]
        index=pd.bdate_range('2020-01-01',periods=len(values))
        price=pd.DataFrame({a:values for a in ASSETS},index=index)
        market={'price':price,'adjusted':price.copy(),
                'unit_pnl':price.diff().mul(MULT),
                'contract':pd.DataFrame(20201100,index=index,columns=ASSETS)}
        direction=pd.Series(1.,index=index)
        period=(str(index[140].date()),str(index[-1].date()))
        return market,direction,period

    def config(self,take=.1,stop=100):
        return {'id':'fixture','entry':'carry','take':take,'stop':stop,'max_hold':100}

    def test_target_observed_today_fills_tomorrow_and_can_still_lose(self):
        market,direction,period=self.fixture([100,101,105,99,102,100])
        _,bt,trades=swing_backtest(market,direction,self.config(),period)
        first=trades.iloc[0]
        self.assertEqual(first.entry_date,str(bt.index[1].date()))
        self.assertEqual(first.exit_date,str(bt.index[3].date()))
        self.assertEqual(first.reason,'target')
        self.assertLess(first.net_usd,0)
        self.assertEqual(bt.gross.iloc[:2].sum(),0)

    def test_trade_ledger_reconciles_and_costs_cannot_improve_results(self):
        market,direction,period=self.fixture([100,101,105,99,102,100])
        _,free,free_trades=swing_backtest(market,direction,self.config(),period,bps=0,commission=0)
        _,paid,trades=swing_backtest(market,direction,self.config(),period)
        self.assertAlmostEqual(trades.net_usd.sum(),paid.net.sum()*CAPITAL)
        self.assertTrue((trades.net_usd<free_trades.net_usd).all())
        self.assertLess(paid.net.sum(),free.net.sum())

    def test_roll_charges_close_and_open_with_no_price_profit(self):
        market,direction,period=self.fixture([100,101,101,101,101,101])
        market['contract'].iloc[143:,0]=20211100
        stats,_,trades=swing_backtest(market,direction,self.config(take=1000,stop=1000),period,bps=0,commission=2.5)
        self.assertEqual(len(trades),1)
        q=abs(trades.quantity.iloc[0])
        self.assertAlmostEqual(trades.cost_usd.iloc[0],4*2.5*q)
        self.assertEqual(trades.gross_usd.iloc[0],0)
        self.assertEqual(stats['winning_trades'],0)

    def test_entry_direction_is_not_changed_after_the_result(self):
        market,direction,period=self.fixture([100,101,105,99,102,100])
        direction*=-1
        _,_,trades=swing_backtest(market,direction,self.config(take=1000,stop=1000),period)
        self.assertTrue(trades.side.eq(-1).all())
        self.assertTrue(trades.quantity.lt(0).all())

    def test_future_label_mutation_cannot_rewrite_past_seasonal_signals(self):
        index=pd.bdate_range('2000-01-01',periods=2000)
        moves=pd.Series(np.where(np.arange(2000)%4==0,-1.,1.),index=index)
        first=seasonal_signal(index,moves,'weekday',.55)
        changed=moves.copy();changed.iloc[1500:]*=-1
        second=seasonal_signal(index,changed,'weekday',.55)
        pd.testing.assert_series_equal(first.iloc[:1500],second.iloc[:1500])
        self.assertTrue(first.ne(0).any())

    def test_losing_validation_cannot_select_a_high_win_rate_rule(self):
        rows=[{'closed_trades':200,'round_trip_win_rate':.8,'sharpe':-.5,
               'profit_factor':.8,'wilson95':[.73,.85]}]
        self.assertIsNone(choose_swing(rows))

    def test_tiny_perfect_trade_sample_is_not_selected(self):
        rows=[{'closed_trades':10,'round_trip_win_rate':1.,'sharpe':2.,
               'profit_factor':3.,'wilson95':[.72,1.]}]
        self.assertIsNone(choose_swing(rows))


if __name__=='__main__':unittest.main()
