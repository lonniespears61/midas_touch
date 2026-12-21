from datetime import datetime, timezone
import json
import unittest
from midas_core.webull_evidence import Journal, collect, observations, sample_options, targets_from_positions

NOW=datetime(2026,12,21,15,tzinfo=timezone.utc)

class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.j=Journal(':memory:')
        self.addCleanup(self.j.close)
    def test_capture_and_missing(self):
        calls=[]
        def snapshot(category,symbols):
            calls.append((category,symbols))
            if category=='US_STOCK': return []
            return [dict(symbol=s,price='600',delay_minutes=0,bid_size='300',ask_size='100',secret='never stored') for s in symbols.split(',')]
        result=collect(self.j,{('US_STOCK','ABC')},snapshot,lambda *a:[{'symbol':'SPY','result':[{'time':1,'close':2}]}],lambda:True,lambda:NOW,NOW.date())
        self.assertEqual(result['snapshots_received'],3)
        self.assertEqual(result['snapshots_missing'],1)
        self.assertFalse(result['order_authorized'])
        self.assertEqual(calls[-1][0],'US_OPTION')
        data=list(self.j.db.execute('SELECT status,payload FROM captures'))
        self.assertEqual(len(data),5)
        self.assertTrue(all('never stored' not in p for _,p in data))
        self.assertIn(('missing_symbol','{}'),data)
    def test_budget_and_failure(self):
        def forbidden(*a): raise AssertionError('must not be called')
        result=collect(self.j,set(),forbidden,forbidden,lambda:False,lambda:NOW)
        self.assertEqual(result['snapshots_missing'],1)
        self.assertEqual([r[0] for r in self.j.db.execute('SELECT status FROM captures')],['budget_exhausted','budget_exhausted'])
    def test_sdk_batch_history_envelope(self):
        bar={'time':1797869640000,'open':'731','high':'732','low':'730','close':'731.49','volume':'1200','private':'excluded'}
        raw={'result':[{'symbol':'SPY','delay_minutes':15,'result':[bar]}]}
        collect(self.j,set(),lambda *a:[],lambda *a:raw,lambda:True,lambda:NOW)
        status,payload=self.j.db.execute("SELECT status,payload FROM captures WHERE kind='history'").fetchone()
        self.assertEqual(status,'received_unverified')
        saved=json.loads(payload)
        self.assertEqual(saved['delay_minutes'],15)
        self.assertEqual(saved['bars'][0]['close'],'731.49')
        self.assertNotIn('private',saved['bars'][0])
    def test_batch_history_rejects_wrong_identity(self):
        collect(self.j,set(),lambda *a:[],lambda *a:{'result':[{'symbol':'OTHER','result':[]}]},lambda:True,lambda:NOW)
        self.assertEqual(self.j.db.execute("SELECT status FROM captures WHERE kind='history'").fetchone()[0],'history_failed')
    def test_mismatch_and_delay(self):
        with self.assertRaises(ValueError): observations([{'symbol':'OTHER'}],['SPY'])
        self.assertEqual(sample_options({'price':'600','delay_minutes':15},NOW.date()),())
        self.assertEqual(sample_options({'price':'600','delay_minutes':None},NOW.date()),())
    def test_holdings_and_retention(self):
        targets,unknown=targets_from_positions([{'instrument_type':'EQUITY','symbol':'ABC'},{'instrument_type':'OPTION','symbol':'SPY'},{'instrument_type':'UNKNOWN','symbol':'XXX'}],lambda row:None)
        self.assertEqual(targets,{('US_STOCK','ABC')});self.assertEqual(unknown,2)
        self.j.record(NOW,'US_ETF','SPY','snapshot','received_unverified',{})
        self.j.prune(NOW.replace(day=22))
        self.assertEqual(self.j.db.execute('SELECT count(*) FROM captures').fetchone()[0],0)

if __name__=='__main__': unittest.main()

