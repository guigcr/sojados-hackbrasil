"""Time boundaries, abstention and directional scoring of the accuracy trial."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from melhorar_acuracia import (ContextualQBandit, block_accuracy, class_probabilities,
    features, paired_accuracy, score, select_validation, signal, temporal_split, wilson)
from benchmark_soja import ASSETS, MULT


class AccuracyTests(unittest.TestCase):
    def fixture(self,n=600):
        index=pd.bdate_range('2020-01-01',periods=n)
        price=pd.DataFrame({asset:1000+np.arange(n)*.1+np.sin(np.arange(n)/5) for asset in ASSETS},index=index)
        adjusted=price-1200
        market={'price':price,'adjusted':adjusted,'unit_pnl':adjusted.diff().mul(MULT),
                'contract':pd.DataFrame(20201100,index=index,columns=ASSETS)}
        curve=pd.DataFrame({'PRICE':price.SOYBEAN,'CARRY':price.SOYBEAN+5,
            'PRICE_CONTRACT':20201100,'CARRY_CONTRACT':20200900},index=index)
        return market,{'SOYBEAN':curve}

    def test_base_calibration_and_test_labels_are_separated(self):
        eligible=np.delete(np.arange(2200),np.arange(900,950))
        train,cal=temporal_split(eligible,1800)
        self.assertEqual(len(cal),252)
        self.assertEqual(len(train),1260)
        self.assertLessEqual(train[-1]+2,cal[0])
        self.assertLessEqual(cal[-1]+2,1800)
        self.assertEqual(len(np.intersect1d(train,cal)),0)

    def test_incomplete_calibration_does_not_create_a_training_set(self):
        train,cal=temporal_split(np.arange(200),100)
        self.assertEqual(len(train),0)
        self.assertLess(len(cal),252)

    def test_feature_prefix_is_invariant_to_future_market_mutations(self):
        market,curves=self.fixture()
        extra=pd.DataFrame({'PRICE':market['price'].SOYBEAN,'price':market['adjusted'].SOYBEAN})
        with patch('melhorar_acuracia.daily_rows',return_value=extra):
            first,_=features(market,curves)
            for value in market.values():value.iloc[500:]*=10
            curves['SOYBEAN'].iloc[500:,curves['SOYBEAN'].columns.get_loc('CARRY')]*=10
            second,_=features(market,curves)
        pd.testing.assert_frame_equal(first.iloc[:500],second.iloc[:500])

    def test_threshold_reduces_coverage_without_relabelling_the_target(self):
        p=pd.DataFrame({'down':[.2,.7,.4],'flat':[.1,.1,.2],'up':[.7,.2,.4]})
        np.testing.assert_array_equal(signal(p,.6),[1,-1,0])
        np.testing.assert_array_equal(signal(p,.75),[0,0,0])

    def test_unchanged_price_is_a_miss_for_both_sides(self):
        market,_=self.fixture(8)
        moves=pd.Series(0.,index=market['price'].index)
        for direction in [-1,1]:
            stats,_=score(market,moves,pd.Series(direction,index=moves.index),('2020-01-01','2020-12-31'))
            self.assertEqual(stats['n'],6)
            self.assertEqual(stats['wins'],0)
            self.assertEqual(stats['flat_price_misses'],6)

    def test_final_performance_and_tiny_perfect_samples_cannot_select_the_model(self):
        row=lambda model,n,w,period:dict(model=model,n=n,wins=w,accuracy=w/n,
            coverage=.5,wilson95=wilson(w,n),period=period)
        rows=[row('eligible',200,116,'validation'),row('tiny',20,20,'validation'),
              row('peek_at_final',1000,990,'final')]
        self.assertEqual(select_validation(rows)['model'],'eligible')

    def test_q_action_values_are_scores_not_probabilities(self):
        class Approximation:
            def predict(self,x):return np.array([[-3.,0.,5.]])
        q=ContextualQBandit();q.model=Approximation()
        np.testing.assert_array_equal(q.raw_score(np.zeros((1,2))),[[-3.,5.]])

    def test_probability_class_mapping_handles_absent_flat_training_class(self):
        class Model:
            classes_=np.array([0,2])
            def predict_proba(self,x):return np.array([[.25,.75]])
        np.testing.assert_array_equal(class_probabilities(Model(),np.zeros((1,2))),[[.25,0.,.75]])

    def test_block_bootstrap_has_defined_zero_coverage_behavior(self):
        correct=np.ones(100,dtype=bool)
        self.assertEqual(block_accuracy(correct,np.zeros(100,dtype=bool),reps=100),[None,None])
        self.assertEqual(block_accuracy(correct,np.ones(100,dtype=bool),reps=100),[1.,1.])

    def test_paired_accuracy_compares_only_common_active_decisions(self):
        index=pd.bdate_range('2020-01-01',periods=100)
        moves=pd.Series(np.tile([-1.,1.],50),index=index)
        first=pd.Series(1.,index=index)
        second=first.copy();second.iloc[:50]=0
        result=paired_accuracy(moves,first,second,pd.Series(True,index=index),reps=100)
        self.assertEqual(result['n'],50)
        self.assertEqual(result['difference'],0)
        self.assertEqual(result['difference_ci95'],[0.,0.])

    def test_low_coverage_perfect_result_is_not_an_eligible_upgrade(self):
        row=dict(model='rare',n=100,wins=100,accuracy=1.,coverage=.01,
                 wilson95=wilson(100,100),period='validation')
        self.assertIsNone(select_validation([row]))


if __name__=='__main__':unittest.main()
