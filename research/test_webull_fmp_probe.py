import unittest
from types import SimpleNamespace
from webull_fmp_probe import probe


def rank(s, p='3', prior='2.5', **extra):
    return dict(symbol=s, price=p, pre_close=prior, instrument_id=s, currency_code='USD', **extra)


def snap(s, floating='1000000', total='2000000'):
    return dict(symbol=s, instrument_id=s, out_standing_shares=floating, total_shares=total)


class Fake:
    def __init__(self, ranks, snapshots):
        self.screener = SimpleNamespace(list_gainers_losers=lambda *a, **k: ranks)
        self.market = SimpleNamespace(get_snapshot=lambda *a, **k: snapshots)
        self.calls = []

    def call(self, label, fn, *a, **k):
        self.calls.append((label, a, k))
        return fn(*a, **k)


class TestProbe(unittest.TestCase):
    def test_boundaries_and_pre_market(self):
        p = Fake([rank('A'), rank('B','4','3'), rank('C','2.99'), rank('D','NaN')], [snap('A')])
        r = probe(p,'premarket')
        self.assertEqual(p.calls[1][1], ('A','US_STOCK'))
        self.assertTrue(p.calls[1][2]['extend_hour_required'])
        self.assertEqual(r['candidate_float_counts'], {'within_ceiling_unverified':1})
        self.assertEqual(r['admitted'],0)
        self.assertFalse(r['float_asof_verified'])

    def test_empty(self):
        p = Fake([rank('A','4','3')],[])
        self.assertEqual(probe(p,'regular')['requested'],0)
        self.assertEqual(len(p.calls),1)

    def test_inconsistent_float(self):
        r = probe(Fake([rank('A'),rank('B'),rank('C')],[snap('A','3000000'),snap('B',None),snap('C','1000001')]),'regular')
        self.assertEqual(r['candidate_float_counts'], {'unverified_total_or_inconsistent':1,'missing_or_invalid_float':1,'above_ceiling_unverified':1})
        self.assertFalse(r['order_authorized'])

    def test_wrong_identity(self):
        s = snap('A'); s['instrument_id']='B'
        self.assertEqual(probe(Fake([rank('A')],[s]),'regular')['candidate_float_counts'],{'identity_unverified':1})
        with self.assertRaises(ValueError):
            probe(Fake([rank('A')],[snap('B')]),'regular')

    def test_limit(self):
        syms=['A'+str(i) for i in range(200)]
        r = probe(Fake([rank(s) for s in syms],[snap(s) for s in syms[:20]]),'regular')
        self.assertEqual(r['requested'],20)
        self.assertEqual(r['not_requested'],180)
        self.assertTrue(r['ranking_limit_reached'])

    def test_duplicate_and_closed(self):
        with self.assertRaises(ValueError): probe(Fake([rank('A'),rank('A')],[]),'regular')
        with self.assertRaises(ValueError): probe(Fake([],[]),'closed')


if __name__ == '__main__':
    unittest.main()
