import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch

from midas_core.collector_service import Store, Budget, eligible, session, alert, collect_once, FEED, BASIS
from midas_core.recovery_lock import exclusive_operation
from midas_core.market_learning_bridge import MarketLearningBridge
from midas_core.prospective_outcome_ledger import ProspectiveLedger
from midas_core.collector_inventory import publish,active_markets,final_close,read

NOW=datetime(2026,12,21,15,0,5,tzinfo=timezone.utc)


class CollectorServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'market.sqlite3'
        self.store=Store(self.path);self.addCleanup(self.store.close)

    def test_durable_cycle_claim_and_lock(self):
        self.assertIsNotNone(self.store.begin(NOW))
        self.assertIsNone(self.store.begin(NOW+timedelta(seconds=20)))
        with exclusive_operation(self.path):
            with self.assertRaises(RuntimeError):
                with exclusive_operation(self.path):pass
        with exclusive_operation(self.path):pass

    def test_budget_survives_restart(self):
        b=Budget(self.store)
        self.assertTrue(all(b.acquire() for _ in range(25)))
        self.assertFalse(Budget(self.store).acquire())

    def test_regular_premarket_early_close_and_holiday(self):
        self.assertEqual(session(NOW),'regular')
        self.assertEqual(session(NOW.replace(hour=11)),'premarket')
        self.assertEqual(session(datetime(2026,12,25,15,tzinfo=timezone.utc)),'closed')
        self.assertEqual(session(datetime(2026,11,27,18,5,tzinfo=timezone.utc)),'finalizing')
        self.assertEqual(session(datetime(2026,11,27,18,21,tzinfo=timezone.utc)),'closed')

    def test_no_broker_calls_outside_session(self):
        with patch('midas_core.collector_service.utcnow',return_value=NOW.replace(hour=23)):
            report=collect_once(self.store,Path(self.tmp.name)/'private.sqlite3',provider_factory=lambda b:self.fail('network'))
        self.assertEqual(report['status'],'outside_collection_session')

    def candidate(self):
        now=NOW.replace(hour=12)
        row=dict(symbol='ABC',price='3',previous_close='2.5',public_float='1000000',
                 previous_close_date='2026-12-18',price_at=now.isoformat(),public_float_asof=now.isoformat())
        for field in ('price','previous_close','public_float'):
            row[field+'_source']='verified fixture'
            row[field+'_available_at']=now.isoformat()
        return row,now

    def test_strict_eligibility_and_missing_float(self):
        row,now=self.candidate()
        self.assertTrue(eligible(row,now))
        for key,value in [('price','4'),('public_float','1000001'),('previous_close_date','2026-12-17'),
                          ('price_at',(now-timedelta(minutes=3)).isoformat()),('public_float_asof',(now-timedelta(days=2)).isoformat())]:
            self.assertFalse(eligible(dict(row,**{key:value}),now))
        del row['public_float']
        row['shares_outstanding']='1000'
        self.assertFalse(eligible(row,now))

    def group(self):
        return dict(symbol='SPY',delay_minutes=0,result=[dict(time='2026-12-21T14:59:00+00:00',
                    open='600',high='602',low='599',close='601',volume='100')])

    def test_bar_dedup_corrections_and_completed_only(self):
        group=self.group()
        self.store.history('US_ETF',group,NOW)
        self.store.history('US_ETF',group,NOW+timedelta(seconds=1))
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM market_bars').fetchone()[0],1)
        group['result'][0]['close']='602'
        self.store.history('US_ETF',group,NOW+timedelta(seconds=2))
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM bar_corrections').fetchone()[0],1)
        original=json.loads(self.store.db.execute('SELECT payload FROM market_bars').fetchone()[0])
        self.assertEqual(original['close'],'601')
        group['result'][0]['time']='2026-12-21T15:00:00+00:00'
        self.assertEqual(self.store.history('US_ETF',group,NOW+timedelta(seconds=3)),0)

    def test_six_calendar_month_retention(self):
        self.store.history('US_ETF',self.group(),NOW)
        self.store.begin(NOW)
        self.store.prune_all(datetime(2027,6,22,tzinfo=timezone.utc))
        for table in ('captures','market_bars','collector_cycles'):
            self.assertEqual(self.store.db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)

    def test_alert_retry_and_dedup(self):
        calls=[]
        self.assertFalse(alert(self.store,'test',lambda text:False))
        self.assertTrue(alert(self.store,'test',lambda text:calls.append(text) or True))
        self.assertTrue(alert(self.store,'test',lambda text:self.fail('duplicate')))
        self.assertEqual(len(calls),1)

    def test_existing_bridge_reads_source_without_writing_it(self):
        self.store.history('US_ETF',self.group(),NOW)
        with ProspectiveLedger(Path(self.tmp.name)/'learn.sqlite3',provenance='synthetic',clock=lambda:NOW) as ledger:
            with MarketLearningBridge(self.path,ledger,verified_feed=FEED,price_basis=BASIS,bar_time='start') as bridge:
                report=bridge.tick()
                self.assertEqual(report['captures'],1)
                with self.assertRaises(sqlite3.OperationalError):bridge.source.execute('DELETE FROM captures')
                self.assertEqual(bridge.tick()['captures'],0)

    def test_inventory_retains_candidate_and_independent_sessions(self):
        path=Path(self.tmp.name)/'inventory.json'
        spy=dict(category='US_ETF',instrument='SPY',session_policy={'premarket_open':'04:00','premarket_codes':[None,'PRE'],
                 'afterhours_close':'20:00','afterhours_codes':[None,'ATH']})
        candidate=dict(category='US_STOCK',instrument='ABC',session_policy=None)
        publish(path,[spy,candidate],NOW)
        publish(path,[spy],NOW+timedelta(days=1))
        data=read(path)
        self.assertEqual(len(data['markets']),2)
        self.assertEqual([m['instrument'] for m in active_markets(data,NOW.replace(hour=11))],['SPY'])
        self.assertEqual(final_close(data,NOW.date()).hour,1)
        early=datetime(2026,11,27,19,tzinfo=timezone.utc)
        self.assertEqual(active_markets(data,early),[])

    def test_interruption_gap_tracking(self):
        self.store.begin(NOW)
        self.store.begin(NOW+timedelta(minutes=3))
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM collection_gaps').fetchone()[0],2)
        self.assertEqual(self.store.db.execute('SELECT status FROM collector_cycles ORDER BY minute LIMIT 1').fetchone()[0],'interrupted')

    def test_afterhours_uses_latest_completed_regular_close(self):
        row,now=self.candidate();now=now.replace(hour=22)
        for k in ('price_at','public_float_asof','price_available_at','previous_close_available_at','public_float_available_at'):row[k]=now.isoformat()
        self.assertFalse(eligible(row,now))
        row['previous_close_date']='2026-12-21'
        self.assertTrue(eligible(row,now))


if __name__=='__main__':unittest.main()
