"""Exercise actual Cronkite journal ingestion through the existing learner."""
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import unittest

from midas_core.ben_news_learning import NewsEvidence
from midas_core.cronkite_trigger_context import CronkiteTriggerContext,VERSION
from midas_core.pattern_profit_learning import ContextTrigger,ContextExit
from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import VerifiedQuote
import test_pattern_learning_cycle as fixtures
from test_pattern_learning_cycle import T,S,E,FEED


class CronkiteContextTests(unittest.TestCase):
    def setUp(self):
        # Reuse existing collector, scope and clock fixture without
        # inheriting/rerunning its unrelated tests.
        self.fixture=fixtures.CycleTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f=self.fixture
        self.news_path=Path(self.f.temp.name)/"cronkite.sqlite"
        with closing(sqlite3.connect(self.news_path)) as db,db:
            db.executescript("""CREATE TABLE observations(id INTEGER PRIMARY KEY,story TEXT,
                source TEXT,identity TEXT,fingerprint TEXT,observed_at TEXT,payload TEXT);
                CREATE TABLE poll_history(source TEXT,attempted REAL,finished REAL,state TEXT,
                    result TEXT,PRIMARY KEY(source,attempted));""")
        self.config=dict(sources=[dict(id="wire",interval_seconds=180),
                                  dict(id="social",interval_seconds=180)])
        self.news=NewsEvidence(self.news_path,self.f.ledger)
        self.addCleanup(self.news.__exit__,None,None,None)
        self.adapter=CronkiteTriggerContext(self.news,self.config)

    def story(self,sec,status,*,source="wire",story="one",title="A claim",symbols=None):
        seen=T+sec*S
        row=dict(title=title,excerpt="claim",status=status,relevance_status="candidate",
                 freshness_status="fresh",affected_symbols=symbols or ["ABCD"],scope=[],
                 published_at=_iso(seen-S))
        with closing(sqlite3.connect(self.news_path)) as db,db:
            db.execute("INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)",
                 (story,source,"https://example.invalid/"+story,"hash",_iso(seen),json.dumps(row)))

    def poll(self,sec,*,source="wire",state="ok",finished=None):
        with closing(sqlite3.connect(self.news_path)) as db,db:
            db.execute("INSERT INTO poll_history VALUES(?,?,?,?,?)",
                       (source,(T+sec*S).timestamp(),
                        (T+(sec+1 if finished is None else finished)*S).timestamp(),state,"{}"))

    def at(self,sec):
        self.f.now=T+sec*S
        self.news.ingest(self.f.now)

    def q(self,sec):
        return VerifiedQuote(E,FEED,"q"+str(sec),T+sec*S,T+(sec+1)*S,
                             "2.20","2.21",500,500,0,"synthetic")

    def read(self,sec):
        q=self.q(sec)
        now=self.f.now
        start=q.event_at-120*S
        return self.adapter.coverage(q,start,now),self.adapter.conditions(q,start,now)

    def test_scoped_no_recorded_event_requires_recent_success(self):
        self.poll(-125)
        self.at(2)
        self.assertEqual(self.read(0),(None,None))
        self.poll(-125,source="social")
        self.at(3)
        coverage,features=self.read(0)
        self.assertEqual(coverage["event_ids"],[])
        self.assertEqual(dict(features.labels)["news"],"none")
        self.assertEqual(dict(features.labels)["rumor"],"none")
        self.assertEqual(dict(features.labels)["source_health"],"recent_success")
        self.assertEqual(dict(features.labels)["recorded_scope"],coverage["scope"])
        self.poll(4,source="social",state="error")
        self.at(7)
        self.assertEqual(self.read(5),(None,None))

    def test_recent_recovery_does_not_certify_earlier_outage(self):
        self.poll(-125)
        self.poll(-125,source="social")
        self.poll(-60,source="social",state="error")
        self.poll(-20,source="social")
        self.at(2)
        self.assertEqual(self.read(0),(None,None))

    def test_latest_success_without_window_anchor_is_unknown(self):
        self.poll(-20)
        self.poll(-20,source="social")
        self.at(2)
        self.assertEqual(self.read(0),(None,None))

    def test_real_attributed_claim_no_invented_polarity_and_dedup(self):
        self.poll(-20)
        self.story(-10,"unverified",source="social")
        self.story(-9,"unverified",source="wire")
        self.story(-8,"official",story="other",title="Other release",symbols=["XYZ"])
        self.at(2)
        coverage,features=self.read(0)
        self.assertEqual(coverage["event_ids"],[1])
        self.assertEqual(dict(features.labels)["rumor"],"unverified")
        self.assertEqual(dict(features.labels)["news"],"none")
        self.assertEqual(dict(features.labels)["source_health"],"degraded")
        self.assertNotIn("positive",dict(features.labels).values())
        # A correction is a new version, not a silent overwrite of the claim.
        self.story(10,"debunked",title="A claim denied")
        self.at(22)
        coverage,features=self.read(20)
        self.assertEqual(coverage["event_ids"],[1,4])
        self.assertEqual(dict(features.labels)["rumor"],"debunked")

    def test_uningested_and_late_records_do_not_become_no_event(self):
        self.poll(-20)
        self.poll(-20,source="social")
        self.story(-10,"official")
        self.f.now=T+2*S
        self.assertEqual(self.read(0),(None,None))
        self.at(4)
        q=self.q(0)
        self.assertIsNone(self.adapter.coverage(q,T-120*S,T+2*S))
        self.assertEqual(self.read(0)[0]["event_ids"],[1])

    def test_real_journal_to_contextual_entry_exit_and_net_learning(self):
        # Explicit candidate is illustrative only; source statuses are
        # hypotheses, never inferred market impact or automatic authority.
        candidate=ContextTrigger(VERSION,(("rumor","unverified"),),30,
                                  ContextExit(VERSION,(("news","official"),),30))
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.f.cycle=self.f.make_cycle(patterns=[candidate])
        self.poll(-20)
        self.poll(-20,source="social")
        self.story(-10,"unverified",source="social")
        self.f.capture(0,"2.20")
        self.at(2)
        callbacks=dict(news_coverage=self.adapter.coverage,conditions=self.adapter.conditions)
        first=self.f.tick(2,**callbacks)
        self.assertEqual(first["forecast_statuses"]["issued"],1)
        ident=self.f.episodes()[0]
        self.f.capture(20,"2.30")
        self.at(22)
        self.f.tick(22,**callbacks)
        self.story(40,"official",story="release",title="New official release")
        self.f.capture(50,"2.40")
        self.at(52)
        self.f.tick(52,**callbacks)
        report=self.f.cycle.book.report(ident)
        self.assertEqual(report["status"],"resolved")
        self.assertEqual(report["episode"]["terminal"]["reason"],"first_contextual_exit")
        self.assertEqual(Decimal(report["episode"]["terminal"]["net"]),17)
        self.assertEqual(report["episode"]["last_exit_assessment"]["context"]["news"]["event_ids"],[2])
        self.assertFalse(report["actual_fills"])
        self.assertFalse(report["order_authorized"])

    def test_news_after_quote_reevaluates_without_new_price_and_survives_restart(self):
        candidate=ContextTrigger(VERSION,(("rumor","unverified"),),30,"D")
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.f.cycle=self.f.make_cycle(patterns=[candidate])
        self.poll(-20)
        self.poll(-20,source="social")
        self.f.capture(0,"2.20")
        self.at(2)
        cb=dict(news_coverage=self.adapter.coverage,conditions=self.adapter.conditions)
        self.f.tick(2,**cb)
        self.assertEqual(self.f.episodes(),[])
        self.story(3,"unverified",source="social")
        self.at(4)
        r=self.f.tick(4,**cb)
        self.assertEqual(r["processed"],0)
        self.assertEqual(len(r["reevaluations"]),1)
        self.assertEqual(r["forecast_statuses"]["issued"],1)
        episode=self.f.cycle.book.report(self.f.episodes()[0])
        self.assertEqual(episode["episode"]["observations"],0)
        self.assertEqual(episode["episode"]["entry"]["event_at"],_iso(T))
        self.assertEqual(episode["forecasts"][0]["forecast"]["recorded_at"],_iso(T+4*S))
        self.assertEqual(episode["episode"]["trigger_news_ids"],[1])
        self.f.cycle=self.f.make_cycle(patterns=[candidate])
        self.assertEqual(self.f.tick(5,**cb).get("reevaluations",[]),[])
        self.story(6,"debunked",source="social",title="Claim denied")
        self.at(7)
        self.assertEqual(self.f.tick(7,**cb).get("reevaluations",[]),[])
        self.assertEqual(self.f.ledger.db.execute("SELECT count(*) FROM pattern_cycle_reevaluations").fetchone()[0],1)
        self.assertEqual(self.f.ledger.db.execute("SELECT count(*) FROM pattern_cycle_dispositions").fetchone()[0],1)

    def test_news_after_quote_can_exit_verified_holding_without_price_reversal(self):
        from midas_core.pattern_profit_learning import ContextExitPattern
        candidate=ContextExitPattern("DU",ContextExit(VERSION,(("news","official"),),30))
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.f.cycle=self.f.make_cycle(patterns=[candidate])
        self.poll(-20)
        self.poll(-20,source="social")
        self.f.capture(0,"2.20")
        def context(q,now):
            profile=dict(instrument=E.instrument,feed=q.feed,session_kind=q.session_kind,
                         stage="hold",pattern=candidate.name,exit_trigger=candidate.exit.record(),
                         costs=self.f.cycle.costs.record(),
                         cutoff_offset_seconds=(q.session_end-self.f.cycle.exit_cutoff).total_seconds(),
                         gap_seconds=self.f.cycle.max_gap.total_seconds())
            rule=dict(rule_id="fixture-selected",evidence_id="fixture-history",
                      trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                      frozen_at=_iso(T-S),profile=profile)
            return dict(trade_type="buy_hold",rule=rule,
                        position=dict(paper_only=True,provenance="synthetic",
                        instrument=E.instrument,review_id="fixture-held",coverage_verified=True,
                        observed_at=_iso(now),quantity=100,available_quantity=100,
                        hold_profile=profile,hold_profile_evidence_id="fixture-matched"))
        cb=dict(news_coverage=self.adapter.coverage,conditions=self.adapter.conditions,
                decision_context=context)
        self.at(2)
        self.assertEqual(self.f.tick(2,**cb)["decisions"][0]["decision"]["action"],"NO TRADE")
        self.story(3,"official")
        self.at(4)
        r=self.f.tick(4,**cb)
        self.assertEqual(r["processed"],0)
        d=r["decisions"][0]["decision"]
        self.assertEqual(d["action"],"SELL")
        self.assertEqual(d["reason"],"selected_contextual_exit_matched")
        self.assertFalse(d["order_authorized"])
        self.assertEqual(d["contextual_exit"]["context"]["news"]["event_ids"],[1])
        self.assertEqual(self.f.tick(5,**cb)["decisions"],[])
