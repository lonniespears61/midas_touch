from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from midas_core.jimmy_daily_report import build,deliver,pattern_lesson,ben_owner_section,cronkite_section,news_impact_section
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

    def test_executive_report_without_sources_does_not_invent_activity(self):
        r=build(DAY,now=T,expected_close=CLOSE)
        for name in ('Cronkite —','Ben —','Barry —'):
            self.assertNotIn(name,r['report'])
        self.assertIn('Actual order/fill evidence unavailable',r['report'])
        self.assertIn('Daily net profit: Unverified',r['report'])
        self.assertIn('Closing bank: Unverified',r['report'])
        self.assertIn('Open positions: Unverified',r['report'])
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
        technical='\n'.join(cronkite_section(path,DAY,T)[0])
        self.assertIn('Example claim denied',technical)
        self.assertNotIn('— Example claim (',technical)
        self.assertIn('debunked',technical)
        self.assertNotIn('Example claim denied',r['report'])
        self.assertIn('TEST ONLY',r['report'])
        self.assertIn('Daily net profit: Unverified',r['report'])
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
        self.assertNotIn('Bought SPYTEST',r['report'])
        self.assertNotIn('cumulative recorded fill 2',r['report'])
        self.assertIn('Partial fill records exist',r['report'])
        self.assertIn('Daily net profit: Unverified',r['report'])
        self.assertNotIn("'account'",r['report'])
        r=build(DAY,now=T,barry_journal=path,account_key='wrong')
        self.assertIn('Actual order/fill evidence unavailable',r['report'])

    def test_owner_review_communicates_conclusion_not_statistics(self):
        data=dict(provenance='forward_observation',status='end_of_recorded_sessions',
                  coverage=dict(issued=348,scored=348,awaiting_data=0,awaiting_target=0),
                  comparisons=[dict(matched=174,instrument='SPY',session_kind='regular',
                                    horizon_minutes=1,candidate='lookback=1',candidate_brier=.4971,baseline_brier=.4972)],
                  news_research=dict(completed=2,prior_completed=2),
                  report='348 forecasts scored; Brier 0.497 vs pooled 0.497')
        ledger=self.root/'learning.db'
        with ProspectiveLedger(ledger,provenance='forward_observation',clock=lambda:T):
            pass
        with patch('midas_core.jimmy_daily_report.ben_review',return_value=data):
            r=build(DAY,now=T,expected_close=CLOSE,learning_ledger=ledger)
        technical='\n'.join(ben_owner_section(data,'Entry/exit profit learning not evidenced'))
        for phrase in ('no measurable difference','no strategy change justified',
                       'Entry/exit profit learning not evidenced','No independently demonstrated news advantage'):
            self.assertIn(phrase,technical)
            self.assertNotIn(phrase,r['report'])
        for phrase in ('348 forecasts','174 matched','Brier','0.497'):
            self.assertNotIn(phrase,r['report'])
        self.assertIn('Daily net profit: Unverified',r['report'])

    def test_executive_reconciled_financial_view_and_position_exception(self):
        review=dict(account_key='account',session=DAY.isoformat(),mode='paper',currency='USD',
                    provenance='synthetic',coverage_verified=True,costs_verified=True,as_of=T.isoformat(),
                    opening_bank='500',closing_bank='511.50',daily_true_net='11.50',
                    trades=[dict(symbol='SPY261221C00730000',instrument_type='option',
                                 bought_quantity=1,sold_quantity=1,bought_usd='100',sold_usd='110',
                                 realized_net='9',realized_cost_basis='101'),
                            dict(symbol='ABC',instrument_type='stock',bought_quantity=100,sold_quantity=100,
                                 bought_usd='200',sold_usd='203',realized_net='2.50',realized_cost_basis='200')],
                    positions=[])
        def report():
            return build(DAY,now=T,expected_close=CLOSE,account_key='account',
                         account_review=review,provenance='synthetic')['report']
        text=report()
        for phrase in ('SPY261221C00730000','ABC','8.91%','1.25%','Daily net profit: $11.50 (+2.30%',
                       'Closing bank: $511.50','Open positions: None'):
            self.assertIn(phrase,text)
        review['positions']=[dict(symbol='SPY261221C00730000',instrument_type='option',
                                  quantity=1,overnight_authorized=True,authorization_reason='fixture',
                                  unrealized_net='0')]
        self.assertIn('RED — Closing position exception',report())
        self.assertIn('Review unauthorized closing positions immediately',report())
        review['positions']=[dict(symbol='ABC',instrument_type='stock',quantity=100,
                                  overnight_authorized=True,authorization_reason='fixture approval',
                                  unrealized_net='-1')]
        self.assertIn('fixture approval; unrealized -$1.00',report())
        self.assertNotIn('Closing position exception',report())
        review['coverage_verified']=False
        self.assertIn('Closing bank: Unverified',report())
        self.assertNotIn('$511.50',report())
        review['coverage_verified']=True
        self.assertIn('Closing bank: Unverified',
                      build(DAY,now=T,expected_close=CLOSE,account_key='account',
                            account_review=review)['report'])

    def test_pattern_lesson_distinguishes_modeled_net_and_incomplete(self):
        from midas_core.market_learning_bridge import current_session
        from midas_core.pattern_profit_learning import PatternProfitLearning
        from midas_core.prospective_outcome_ledger import _iso
        ledger=self.root/'patterns.db'
        with ProspectiveLedger(ledger,provenance='synthetic',clock=lambda:T) as l:
            PatternProfitLearning(l)
            for ident,terminal in (
                    ('positive',dict(status='resolved',net='2',evaluated_at=_iso(T))),
                    ('negative',dict(status='resolved',net='-1',evaluated_at=_iso(T))),
                    ('future',dict(status='resolved',net='0',evaluated_at=_iso(T+timedelta(minutes=1))))):
                ep=dict(recorded_at=_iso(T-timedelta(minutes=10)),terminal=terminal)
                with l.db:
                    l.db.execute('INSERT INTO pattern_episodes VALUES(?,?,?,?,?,?,?)',
                                 (ident,'fixture','U/D',current_session(T),ep['recorded_at'],'resolved',json.dumps(ep)))
        result=pattern_lesson(ledger,DAY,T,'synthetic')
        self.assertIn('losing, profitable modeled outcomes',result)
        self.assertIn('Some episodes remain unresolved',result)
        self.assertIn('actual fills not established',result)
        self.assertNotIn('break-even',result)
        with self.assertRaises(ValueError):
            pattern_lesson(ledger,DAY,T,'forward_observation')

    def test_cronkite_reports_scope_without_inventing_impact(self):
        path=self.root/'news.db'
        with closing(sqlite3.connect(path)) as db,db:
            db.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY,story TEXT,source TEXT,identity TEXT,fingerprint TEXT,observed_at TEXT,payload TEXT)')
            for story,title,status,symbols in [('a','Candidate market release','reported',['SPY']),
                                                ('b','Unverified general claim','unverified',[])]:
                item=dict(title=title,status=status,source_name='Fixture',relevance_status='candidate',affected_symbols=symbols)
                db.execute('INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)',
                           (story,'fixture','https://example.invalid','hash',T.isoformat(),json.dumps(item)))
        r=build(DAY,now=T,expected_close=CLOSE,cronkite_journal=path)
        technical='\n'.join(cronkite_section(path,DAY,T)[0])
        self.assertIn('candidate for SPY',technical)
        self.assertIn('affected market not established',technical)
        self.assertIn('Market impact not established',technical)
        self.assertNotIn('Candidate market release',r['report'])
        self.assertNotIn('Unverified general claim',r['report'])

    def test_news_impact_uses_matched_price_window_not_headline_or_causation(self):
        ledger=self.root/'news-impact.db'
        with ProspectiveLedger(ledger,provenance='forward_observation',clock=lambda:T) as l:
            l.db.executescript("""CREATE TABLE news_observations(id INTEGER PRIMARY KEY,story TEXT,seen_at TEXT,ingested_at TEXT,payload TEXT);
                CREATE TABLE news_probes(id TEXT PRIMARY KEY,news_id INTEGER,market TEXT,kind TEXT,scheduled_at TEXT,
                reference_at TEXT,target_at TEXT,evaluated_at TEXT,result TEXT,reference TEXT,target TEXT);""")
            from midas_core.prospective_outcome_ledger import _iso
            seen=T-timedelta(hours=4)
            ref=seen+timedelta(minutes=1);target=ref+timedelta(minutes=15)
            news=dict(title='Example CPI release',source='official-feed',source_name='BLS',
                status='official',clock_consistent=True,relevance_status='candidate',freshness='fresh',
                affected_symbols=['SPY'],scope=[])
            market=['SPY','fixture-feed','close']
            from midas_core.prospective_outcome_ledger import Observation
            def endpoint(at,price):
                return json.dumps(Observation(*market,'regular',1,at,at,price,'fixture-'+_iso(at)).record())
            l.db.execute('INSERT INTO news_observations VALUES(?,?,?,?,?)',
                (1,'story',_iso(seen),_iso(seen),json.dumps(news)))
            l.db.execute('INSERT INTO news_observations VALUES(?,?,?,?,?)',
                (2,'unmeasured',_iso(seen),_iso(seen),json.dumps(dict(news,title='Unmeasured headline'))))
            l.db.execute('INSERT INTO news_probes VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                ('one',1,json.dumps(market),'regular',_iso(seen),_iso(ref),_iso(target),_iso(target),
                 json.dumps(dict(status='descriptive_only',direction='up',observed_return_bp='50')),
                 endpoint(ref,'100'),endpoint(target,'100.5')))
            l.db.commit()
        text='\n'.join(news_impact_section(ledger,DAY,T,'forward_observation'))
        self.assertIn('Example CPI release (BLS; official)',text)
        self.assertIn('SPY +0.50% over 15 min',text)
        self.assertIn('not proven causes',text)
        self.assertNotIn('Unmeasured headline',text)
        self.assertIn('No verified price reaction recorded',
            '\n'.join(news_impact_section(ledger,DAY,target-timedelta(seconds=1),'forward_observation')))
        with self.assertRaises(ValueError):
            news_impact_section(ledger,DAY,T,'synthetic')
        with closing(sqlite3.connect(ledger)) as db,db:
            db.execute("UPDATE news_probes SET result=?",(json.dumps(dict(status='descriptive_only',direction='down',observed_return_bp='-50')),))
        with self.assertRaises(ValueError):
            news_impact_section(ledger,DAY,T,'forward_observation')

    def test_superseded_report_is_not_deliverable(self):
        actual=build(DAY,now=T,expected_close=CLOSE)
        calls=[]
        old=dict(actual,report=actual['report'].splitlines()[0]+'\n\nCronkite — What did we find?')
        with self.assertRaises(ValueError):
            deliver(old,None,T,object(),lambda *args:calls.append(args))
        self.assertFalse(calls)
        self.assertIn('Executive report v2',actual['report'])
        self.assertIn('Next action: Barry:',actual['report'])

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
