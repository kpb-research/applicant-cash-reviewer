import unittest
from copy import deepcopy
from examples.reviewer import initial, review, correct_fee, pair
from p2slice.loan_math import _loan_math
from p2slice.current_scope import contradictions
from p2slice.wire import digest,decode,Invalid

class Review(unittest.TestCase):
    def test_fee_only(self):
        p=pair(); b,a=p['before'],p['after']; self.assertEqual(b['status'],'STATED_COSTS_FIT');self.assertEqual(a['status'],'FUNDING_SHORTFALL');self.assertEqual(b['arithmetic']['cash_gap_after_upfront_fees_idr'],-70000);self.assertEqual(a['arithmetic']['cash_gap_after_upfront_fees_idr'],100000);self.assertEqual(b['arithmetic']['monthly_cash_after_stated_costs_idr'],450000);self.assertEqual(a['arithmetic']['monthly_cash_after_stated_costs_idr'],450000);self.assertEqual(a['arithmetic']['quoted_monthly_payment_idr'],1000000);self.assertEqual(a['credit_approval'],'NOT_EVALUATED')
    def test_new_input_exact_boundary(self):self.assertEqual(pair(250000)['after']['arithmetic']['cash_gap_after_upfront_fees_idr'],0)
    def test_previous_revision_unchanged(self):
        r=initial(); original=deepcopy(r); h=digest(r); out=correct_fee(r,350000,h);self.assertEqual(r,original);self.assertEqual(out['prior_digest'],h);self.assertNotEqual(digest(out),h);self.assertEqual(out['revision'],2)
    def test_stale(self):
        r=initial();out=correct_fee(r,200000,digest(r));self.assertRaises(ValueError,correct_fee,out,300000,digest(r))
    def test_invalid_fee(self):
        for v in (True,1.5,-1,6000001,'350000'):
            with self.subTest(v=v):self.assertRaises(ValueError,correct_fee,initial(),v,digest(initial()))
    def test_unknown_fee_not_zero(self):
        r=initial();r['evidence']['loan_terms']['value']['fees']=None;self.assertEqual(review(r)['status'],'REVIEW_REQUIRED');self.assertNotIn('net_cash_after_upfront_fees_idr',review(r)['arithmetic'])
    def test_unknown_reserve_not_zero(self):
        r=initial();r['evidence']['irregular_monthly_reserve']['status']='UNKNOWN';r['evidence']['irregular_monthly_reserve']['value']=None;self.assertNotIn('monthly_cash_after_stated_costs_idr',review(r)['arithmetic']);self.assertEqual(review(r)['status'],'REVIEW_REQUIRED')
    def test_expired_future_wrong_scope(self):
        for key,value,reason in [('effective_to','2026-10-31','EXPIRED'),('effective_from','2026-11-02','NOT_YET_EFFECTIVE'),('as_of','2026-11-02','FUTURE_AS_OF'),('issuer','SYNTHETIC_B','ISSUER_SCOPE_MISMATCH'),('product','UNRELATED','PRODUCT_SCOPE_MISMATCH')]:
            r=initial();r['assertion']['scope'][key]=value;self.assertIn(reason,contradictions(r,r['assertion']));self.assertEqual(review(r)['arithmetic'],{});self.assertEqual(review(r)['status'],'REVIEW_REQUIRED')
    def test_proposed_evidence_not_known(self):
        r=initial();r['evidence']['loan_terms']['source']='MODEL_PROPOSED';self.assertEqual(_loan_math(r['evidence'],True),{})
    def test_separate_fee_funding(self):
        r=initial();r['evidence']['loan_terms']['value']['fee_treatment']='PAID_SEPARATELY';v=review(r)['arithmetic'];self.assertEqual(v['funding_received_idr'],6000000);self.assertEqual(v['fees_due_separately_idr'],180000);self.assertEqual(v['net_cash_after_upfront_fees_idr'],5820000)
    def test_duplicate_and_nonfinite_json(self):
        for text in ('{"fee":1,"fee":2}','{"fee":NaN}'):
            with self.assertRaises(Invalid):decode(text,binary64=False)
    def test_stable_digest(self):self.assertEqual(digest({'b':2,'a':1}),digest({'a':1,'b':2}))

if __name__=='__main__':unittest.main()
