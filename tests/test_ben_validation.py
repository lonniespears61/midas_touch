import unittest
from datetime import date, datetime, timedelta, timezone
from dataclasses import replace
from midas_core.ben_validation import ValidationPlan, DailyEvidence, evaluate, evaluate_evidence

class BenValidationTests(unittest.TestCase):
    def plan(self,n):
        return ValidationPlan(tuple(date(2026,1,1)+timedelta(days=i) for i in range(n)),25,10)
    def evidence(self, source='paper', **overrides):
        p=self.plan(100)
        rows=[DailyEvidence(d,35,1,1,1,source,'receipt') for d in p.sessions]
        args=dict(frozen_digest=p.digest,frozen_at=datetime(2025,12,1,tzinfo=timezone.utc),first_outcome_access_at=datetime(2026,1,1,tzinfo=timezone.utc),freeze_ref='record',verify_freeze=lambda *a: True,verify_reconciliation=lambda r: True)
        args.update(overrides)
        return evaluate_evidence(p,rows,**args)
    def test_small_sample(self):
        p=self.plan(2); self.assertFalse(evaluate(p,[(d,100) for d in p.sessions])['sample_sufficient'])
    def test_dates(self):
        p=self.plan(3); a,b,c=p.sessions
        for rows in [[(a,1),(c,1)],[(a,1),(a,1),(c,1)],[(b,1),(a,1),(c,1)]]:
            with self.assertRaises(ValueError): evaluate(p,rows)
    def test_idle(self):
        p=self.plan(3); self.assertEqual(evaluate(p,list(zip(p.sessions,[12,-2,-1])))['mean_daily_net'],3)
    def test_legacy(self):
        p=self.plan(100); self.assertFalse(evaluate(p,[(d,30) for d in p.sessions])['target_supported_under_iid_assumptions'])
    def test_invalid_numbers(self):
        p=self.plan(1)
        for v in [float('nan'),float('inf'),True,'10']:
            with self.assertRaises(ValueError): evaluate(p,[(p.sessions[0],v)])
            with self.assertRaises(ValueError): replace(p,target=v)
    def test_synthetic_and_replay(self):
        for source in ('synthetic','replay'):
            self.assertFalse(self.evidence(source)['target_supported_under_iid_assumptions'])
    def test_verified_paper(self):
        r=self.evidence(); self.assertEqual(r['mean_daily_net'],32); self.assertTrue(r['target_supported_under_iid_assumptions']); self.assertFalse(r['activation_authorized'])
    def test_missing_cost_evidence(self):
        self.assertFalse(self.evidence(verify_reconciliation=lambda r: False)['target_supported_under_iid_assumptions'])
    def test_freeze(self):
        for kwargs in [dict(frozen_digest='wrong'),dict(verify_freeze=lambda *a:False),dict(frozen_at=datetime(2026,2,1,tzinfo=timezone.utc))]:
            with self.assertRaises(ValueError): self.evidence(**kwargs)
    def test_invalid_cost(self):
        with self.assertRaises(ValueError): DailyEvidence(date.today(),10,-1,0,0,'paper','r').net
    def test_target_not_mean_alone(self):
        self.assertFalse(self.evidence()['activation_authorized'])
