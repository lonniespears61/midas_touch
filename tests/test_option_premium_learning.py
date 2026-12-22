from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from midas_core.option_premium_learning import OptionContract, OptionPremiumLearning
from midas_core.prospective_outcome_ledger import ProspectiveLedger

T = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)
M = timedelta(minutes=1)


class OptionPremiumTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'learning.sqlite3'
        self.now = T
        self.contract = OptionContract('SPY261221C00705000', 'SPY', date(2026,12,21),
                                       '705', 'call', 100)

    def ledger(self):
        return ProspectiveLedger(self.path, provenance='synthetic', clock=lambda: self.now)

    def adapter(self, ledger, **kw):
        return OptionPremiumLearning(ledger, kw.pop('contract', self.contract),
                                     **(dict(feed='fixture',start=T-30*M,end=T+360*M)|kw))

    def point(self, adapter, minute, price, basis='option_trade', receipt=None):
        return adapter.observation(basis=basis,event_at=T+minute*M,
                                   available_at=self.now if receipt is None else receipt,
                                   price=price)

    def test_exact_basis_and_contract_learning_survives_restart(self):
        with self.ledger() as l:
            a = self.adapter(l)
            prices = a.quote(event_at=T, available_at=T, bid='1', ask='1.2')
            ids = {basis:a.issue(p,horizon=1)['forecast_id'] for basis,p in prices.items()}
            trade = a.issue(self.point(a,0,'1.1'),horizon=1)
            self.assertIsNone(trade['forecast'].probabilities)
        self.now = T+3*M
        with self.ledger() as l:
            a = self.adapter(l)
            points = a.quote(event_at=T+M,available_at=self.now,bid='0.9',ask='1.5')
            other = self.adapter(l,contract=OptionContract('SPY261221P00705000','SPY',
                                date(2026,12,21),'705','put',100))
            self.assertEqual(other.accept(self.point(other,1,'2')), [])
            for p in points.values():
                self.assertEqual(len(a.accept(p)),1)
                self.assertEqual(a.accept(p),[])
            self.assertEqual(len(a.accept(self.point(a,1,'1.1'))),1)
            self.assertEqual(a.learn()['learned'],4)
            self.assertEqual(a.learn()['learned'],0)
            self.assertEqual(a.learning.estimate(a.key('option_bid',1,5))['probabilities']['down'],1)
            self.assertEqual(a.learning.estimate(a.key('option_ask',1,5))['probabilities']['up'],1)
            self.assertEqual(a.learning.estimate(a.key('option_midpoint',1,5))['probabilities']['up'],1)
            self.assertEqual(a.learning.estimate(a.key('option_trade',1,5))['probabilities']['unchanged'],1)
            self.assertEqual(other.learning.estimate(other.key('option_bid',1,5))['n'],0)
            r = a.issue(self.point(a,3,'1.2'),horizon=1)
            self.assertEqual(r['forecast'].probabilities,(0,0,1))
            self.assertEqual(l.coverage(a.session,as_of=self.now)['delayed'],4)
            self.assertEqual(len(ids),3)

    def test_quote_semantics_and_no_invented_minute(self):
        with self.ledger() as l:
            a = self.adapter(l)
            self.assertEqual(a.quote(event_at=T,available_at=T,bid=0,ask=None),{})
            p = a.quote(event_at=T,available_at=T,bid=None,ask='1.2')
            self.assertEqual(set(p),{'option_ask'})
            with self.assertRaises(ValueError):
                a.quote(event_at=T,available_at=T,bid='2',ask='1')
            with self.assertRaises(ValueError):
                a.observation(basis='option_trade',event_at=T+timedelta(seconds=1),
                              available_at=T+M,price=1)
            with self.assertRaises(ValueError):
                self.point(a,0,0)
            with self.assertRaises(ValueError):
                self.point(a,0,1,'underlying_close')

    def test_no_stale_or_cross_close_forecasts_but_late_grade_allowed(self):
        with self.ledger() as l:
            a = self.adapter(l,end=T+5*M)
            a.issue(self.point(a,0,'1'),horizon=5)
            self.now = T+4*M
            with self.assertRaises(ValueError):
                a.issue(self.point(a,4,'1.1'),horizon=5)
            with self.assertRaises(ValueError):
                a.issue(self.point(a,0,'1'),horizon=1)
            self.now = T+6*M
            self.assertEqual(len(a.accept(self.point(a,5,'1.5'))),1)
            with self.assertRaises(ValueError):
                self.point(a,6,'2')

    def test_path_extrema_reversal_gaps_and_availability(self):
        with self.ledger() as l:
            a = self.adapter(l)
            ident = a.issue(self.point(a,0,'1'),horizon=5)['forecast_id']
            self.now = T+6*M
            points = [self.point(a,i,p) for i,p in [(1,'1.2'),(2,'0.8'),(3,'0.8'),(4,'1.3'),(5,'1.1')]]
            self.assertEqual(len(a.accept(points[-1])),1)
            p = a.path(ident,points,as_of=self.now)
            self.assertTrue(p['complete'])
            self.assertEqual((p['low'],p['low_minute'],p['high'],p['high_minute']),('0.8',2,'1.3',4))
            self.assertEqual(p['reversal_minutes'],[2,4,5])
            self.assertEqual(p['endpoint_change'],'0.1')
            gap = a.path(ident,[points[0],points[2],points[3]],as_of=self.now)
            self.assertFalse(gap['complete'])
            self.assertEqual(gap['missing_minutes'],[2])
            self.assertEqual(gap['endpoint_change'],'0.1')
            self.assertEqual(gap['reversal_minutes'],[5])
            with self.assertRaises(ValueError):
                a.path(ident,points,as_of=T+5*M)
            with self.assertRaises(ValueError):
                a.path(ident,[points[0],self.point(a,1,'1.4')],as_of=self.now)
            with self.assertRaises(ValueError):
                a.path(ident,[self.point(a,1,'1.2','option_bid')],as_of=self.now)
            with self.assertRaises(ValueError):
                a.path(ident,[self.point(a,5,'9')],as_of=self.now)

    def test_held_contract_admission_and_expiry(self):
        held = OptionContract('ABC261231P00010000','ABC',date(2026,12,31),'10','put')
        with self.ledger() as l:
            with self.assertRaises(ValueError):
                self.adapter(l,contract=held)
            self.adapter(l,contract=held,held=True)
            with self.assertRaises(ValueError):
                self.adapter(l,contract=OptionContract('expired','SPY',date(2026,12,18),'705','call'),held=True)
            with self.assertRaises(ValueError):
                self.adapter(l,end=T+361*M)
            self.assertNotEqual(held.instrument,self.contract.instrument)


if __name__ == '__main__':
    unittest.main()
