from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing

from midas_core.jimmy_daily_report import build,deliver
from midas_core.prospective_outcome_ledger import ProspectiveLedger
from midas_core.paper_recovery import migrate

T=datetime(2026,12,22,1,15,tzinfo=timezone.utc) # Dec 21 20:15 Eastern
DAY=datetime(2026,12,21).date()
CLOSE=T-timedelta(minutes=15)


class JimmyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_three_sections_without_sources_does_not_invent_activity(self):
        r=build(DAY,now=T,expected_close=CLOSE)
        for name in ('Cronkite —','Ben —','Barry —'):
            self.assertEqual(r['report'].count(name),1)
        self.assertIn('Actual order/fill evidence unavailable',r['report'])
        self.assertIn('no supported lesson',r['report'])
        self.assertEqual(r['status'],'ready')
        self.assertEqual(set(r['sources'].values()),{'unavailable'})
        self.assertFalse(r['order_authorized'])

    def test_real_source_shape_and_correction_not_duplicate(self):
        path=self.root/'news.db'
        with closing(sqlite3.connect(path)) as db,db:
            db.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY,story TEXT,source TEXT,identity TEXT,fingerprint TEXT,observed_at TEXT,payload TEXT)')
            for minutes,title,status,source in ((20,'Example claim','reported','a'),(19,'Example claim','reported','b'),
                    (18,'Example claim denied','debunked','a')):
                item=dict(title=title,status=status,source_name='Example source',relevance_status='candidate')
                db.execute('INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)',
                           ('story',source,'https://example.invalid','hash',(T-timedelta(minutes=minutes)).isoformat(),json.dumps(item)))
        ledger=self.root/'learning.db'
        with ProspectiveLedger(ledger,provenance='synthetic',clock=lambda:T):
            pass
        r=build(DAY,now=T,expected_close=CLOSE,cronkite_journal=path,
                learning_ledger=ledger,provenance='synthetic')
        self.assertIn('Example claim denied',r['report'])
        self.assertNotIn('— Example claim (',r['report'])
        self.assertIn('debunked',r['report'])
        self.assertIn('TEST ONLY',r['report'])
        self.assertIn('No prospective forecasts recorded',r['report'])
        with self.assertRaises(ValueError):
            build(DAY,now=T,learning_ledger=ledger)

    def test_barry_uses_verified_journal_only_not_zero_profit(self):
        path=self.root/'orders.db'
        migrate(path)
        with closing(sqlite3.connect(path)) as db,db:
            db.execute("INSERT INTO webull_paper_submissions VALUES ('account','a','finger','c')")
            db.execute("INSERT INTO paper_order_terms VALUES ('account','a','SPYTEST','buy_to_open',3)")
            d=dict(client_order_id='c',filled_quantity='2',filled_price='1.25',
                   filled_time=(T-timedelta(hours=5)).isoformat())
            db.execute("INSERT INTO paper_terminal_evidence VALUES ('account','a',?,'time')",(json.dumps(d),))
        r=build(DAY,now=T,barry_journal=path,account_key='account')
        self.assertIn('Bought SPYTEST',r['report'])
        self.assertIn('cumulative recorded fill 2',r['report'])
        self.assertNotIn('profit',r['report'].split('Barry —')[1])
        self.assertNotIn("'account'",r['report'])
        r=build(DAY,now=T,barry_journal=path,account_key='wrong')
        self.assertIn('complete account activity unverified',r['report'])

    def test_sends_only_ready_actual_report_through_existing_interface(self):
        calls=[]
        def existing(db,now,kind,text,sender):
            calls.append((kind,text,sender))
            return 'sent'
        preview=build(DAY,now=T)
        with self.assertRaises(ValueError):
            deliver(preview,None,T,object(),existing)
        early=build(DAY,now=T-timedelta(hours=1),expected_close=CLOSE)
        self.assertEqual(early['status'],'preview')
        synthetic=build(DAY,now=T,expected_close=CLOSE,provenance='synthetic')
        with self.assertRaises(ValueError):
            deliver(synthetic,None,T,object(),existing)
        actual=build(DAY,now=T,expected_close=CLOSE)
        sender=object()
        self.assertEqual(deliver(actual,None,T,sender,existing),'sent')
        self.assertEqual(calls,[('jimmy-daily',actual['report'],sender)])

    def test_missing_sources_not_created(self):
        p=self.root/'not-present.db'
        r=build(DAY,now=T,learning_ledger=p,cronkite_journal=p,barry_journal=p,account_key='test')
        self.assertFalse(p.exists())
        self.assertEqual(set(r['sources'].values()),{'unavailable'})


if __name__=='__main__':
    unittest.main()
