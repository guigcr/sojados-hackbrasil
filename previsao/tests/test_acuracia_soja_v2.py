"""Causality and selective-decision checks for the second accuracy round."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acuracia_soja_v2 import (BASE,CONTEXT,REGIME_COLUMNS,RegimeExperts,directions,
    fit_audit,meta_inputs,meta_predictions,recurrent_features,threshold_signal)


class AdvancedAccuracyTests(unittest.TestCase):
    def probability_fixture(self,n=300,start='2015-01-01'):
        index=pd.bdate_range(start,periods=n)
        x=pd.DataFrame({column:np.sin(np.arange(n)/23)+j*.1 for j,column in enumerate(CONTEXT)},index=index)
        up=.5+.08*np.sin(np.arange(n)/11)
        p=pd.DataFrame({'down':.95-up,'flat':.05,'up':up},index=index)
        probabilities={name:p.copy() for name in BASE}
        fitted_at=pd.Series(index,index=index)
        moves=pd.Series(np.where(np.arange(n)%17==0,0,np.where(np.arange(n)%3==0,1,-1)),index=index)
        return x,probabilities,moves,fitted_at

    def test_recurrent_memory_is_prefix_invariant_and_bounded(self):
        rng=np.random.default_rng(8)
        x=pd.DataFrame(rng.normal(size=(700,5)),index=pd.bdate_range('2010-01-01',periods=700))
        first=recurrent_features(x)
        x.iloc[500:]*=1000
        second=recurrent_features(x)
        pd.testing.assert_frame_equal(first.iloc[:500],second.iloc[:500])
        self.assertTrue((first.abs()<=1).all().all())
        self.assertEqual(first.iloc[:63].abs().sum().sum(),0)

    def test_model_class_probabilities_include_no_position_and_unknown_states(self):
        p=pd.DataFrame({'down':[.7,.1,.2,np.nan],'flat':[.1,.1,.6,np.nan],'up':[.2,.8,.2,np.nan]})
        side,confidence=directions(p)
        np.testing.assert_array_equal(side.iloc[:3],[-1,1,0])
        self.assertTrue(np.isnan(side.iloc[-1]))
        self.assertTrue(np.isnan(confidence.iloc[-1]))

    def test_meta_correctness_confidence_does_not_reverse_short_signals(self):
        side=pd.Series([-1.,1.,0.,np.nan])
        confidence=pd.Series([.7,.7,.99,.8])
        result=threshold_signal(side,confidence,.6)
        np.testing.assert_array_equal(result.iloc[:3],[-1,1,0])
        self.assertTrue(np.isnan(result.iloc[-1]))

    def test_meta_inputs_cannot_pick_up_a_target_column(self):
        x,p,_,_=self.probability_fixture()
        x['future_target']=999.
        self.assertNotIn('future_target',meta_inputs(x,p).columns)

    def test_meta_rejects_predictions_fitted_in_the_future(self):
        x,p,moves,fitted=self.probability_fixture()
        fitted.iloc[5]=x.index[20]
        with self.assertRaisesRegex(ValueError,'future-fitted'):
            meta_predictions(x,p,moves,fitted)

    def test_fit_audit_rejects_a_label_crossing_calibration(self):
        index=pd.bdate_range('2010-01-01',periods=100)
        with self.assertRaises(ValueError):fit_audit(index,np.arange(20),np.arange(20,40),42,'test')
        row=fit_audit(index,np.arange(19),np.arange(21,40),42,'test')
        self.assertLessEqual(row['base_last_label'],row['calibration_first_source'])
        self.assertLessEqual(row['calibration_last_label'],row['fit_date'])

    def test_regime_predictions_do_not_refit_on_the_inference_batch(self):
        rng=np.random.default_rng(6)
        x=pd.DataFrame(rng.normal(size=(500,len(REGIME_COLUMNS))),columns=REGIME_COLUMNS)
        y=np.tile([0,1,2,2,0],100)
        model=RegimeExperts().fit(x,y)
        batch=x.iloc[:10].copy()
        first=model.predict_proba(batch)
        extended=pd.concat([batch,batch*1000])
        second=model.predict_proba(extended)[:10]
        np.testing.assert_allclose(first,second,atol=1e-12)
        np.testing.assert_allclose(first.sum(axis=1),1)
        self.assertTrue((first>=0).all())

    def test_future_outcomes_do_not_rewrite_past_meta_predictions(self):
        x,p,moves,fitted=self.probability_fixture(n=1700,start='2010-01-01')
        first,first_conf,_=meta_predictions(x,p,moves,fitted)
        changed=moves.copy();changed.iloc[1650:]*=-1
        second,second_conf,_=meta_predictions(x,p,changed,fitted)
        for name in ['stacking','meta_filter']:
            pd.testing.assert_series_equal(first[name].iloc[:1650],second[name].iloc[:1650])
            pd.testing.assert_series_equal(first_conf[name].iloc[:1650],second_conf[name].iloc[:1650])
            self.assertTrue(first[name].notna().any())


if __name__=='__main__':unittest.main()
