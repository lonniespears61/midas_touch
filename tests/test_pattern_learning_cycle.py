from contextlib import closing
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest

from midas_core.pattern_learning_cycle import PatternLearningCycle
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso,_json
from midas_core.trade_opportunity import EquityInstrument,CostEstimate
from midas_core.trade_opportunity_bridge import SnapshotScope,FEED
from midas_core.trade_pattern_research import Pattern

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)
E=EquityInstrument("ABCD","US_STOCK","listing-fixture")
P=Pattern("DU","D")


class CycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source=Path(self.temp.name)/"collector.sqlite3"
        self.path=Path(self.temp.name)/"learning.sqlite3"
        with closing(sqlite3.connect(self.source)) as db,db:
            db.execute("CREATE TABLE captures(received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))")
            db.execute("CREATE INDEX captures_market_cursor ON captures(category,symbol,kind,received)")
        self.now=T
        self.open()

    def open(self):
        self.ledger=ProspectiveLedger(self.path,provenance="synthetic",clock=lambda:self.now)
        self.addCleanup(self.ledger.db.close)
        self.scope=SnapshotScope(E,"1001",T,T,"fixture-proof","shares")
        self.cycle=self.make_cycle()

    def make_cycle(self,**changes):
        args=dict(session_kind="regular",start=T,exit_cutoff=T+3600*S,
                  patterns=[P],costs=CostEstimate("fixture",100,"1",".5",".5"),
                  max_gap=timedelta(minutes=5),window_sessions=5,min_support=1)
        args.update(changes)
        return PatternLearningCycle(self.ledger,self.source,self.scope,**args)

    def capture(self,sec,bid,receipt_seconds=1,**changes):
        t=T+sec*S
        receipt=_iso(t+receipt_seconds*S)
        data=dict(symbol=E.symbol,provider=FEED,received_at=receipt,session="regular",
                  instrument_id=1001,quote_time=int(t.timestamp()*1000),delay_minutes=0,
                  bid=str(bid),ask=str(Decimal(str(bid))+Decimal(".01")),
                  bid_size=500,ask_size=500,currency="USD")
        data.update(changes)
        with closing(sqlite3.connect(self.source)) as db,db:
            db.execute("INSERT INTO captures VALUES (?,?,?,?,?,?)",
                       (receipt,E.category,E.symbol,"snapshot","received_unverified",json.dumps(data)))

    def tick(self,sec,**kwargs):
        self.now=T+sec*S
        return self.cycle.tick(**kwargs)

    def entry(self,start=0):
        for sec,bid in [(0,"2.20"),(61,"2.10"),(120,"2.20")]:
            self.capture(start+sec,bid)

    def episodes(self):
        return [r[0] for r in self.ledger.db.execute(
            "SELECT id FROM pattern_episodes ORDER BY recorded_at")]

    def test_end_to_end_capture_entry_hold_exit_feedback_and_restart(self):
        self.entry()
        before=self.source.read_bytes()
        a=self.tick(122)
        self.assertEqual(a["forecast_statuses"]["issued"],1)
        self.assertEqual(a["processed"],3)
        self.assertEqual(self.source.read_bytes(),before)
        ident=self.episodes()[0]
        self.assertEqual(self.cycle.book.report(ident)["forecasts"][0]["forecast"]["estimate"]["status"],
                         "insufficient_evidence")
        self.ledger.db.close()
        self.open()
        self.assertEqual(self.tick(123)["processed"],0)
        self.capture(181,"2.40")
        h=self.tick(183)
        self.assertEqual(h["forecast_statuses"]["hold_comparison"],1)
        self.capture(242,"2.35")
        self.tick(244)
        r=self.cycle.book.report(ident)
        self.assertEqual(r["status"],"resolved")
        grades={f["forecast"]["profile"]["stage"]:f["grade"] for f in r["forecasts"]}
        self.assertEqual(Decimal(grades["entry"]["net"]),12)
        self.assertEqual(Decimal(grades["hold"]["incremental_net"]),-5)
        self.entry(300)
        self.tick(422)
        new=self.cycle.book.report(self.episodes()[-1])
        e=new["forecasts"][0]["forecast"]["estimate"]
        self.assertEqual(e["resolved"],1)
        self.assertEqual(Decimal(e["probabilities"]["profit"]),1)
        self.assertFalse(new["order_authorized"])
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_cycle_dispositions").fetchone()[0],8)

    def test_existing_learner_drives_and_records_joe_decision(self):
        self.entry()
        self.tick(122)
        self.capture(181,"2.40")
        self.tick(183)
        self.capture(242,"2.35")
        self.tick(244)
        # Freeze the same research profile before the next observation.
        profile=self.cycle.book.report(self.episodes()[0])["forecasts"][0]["forecast"]["profile"]
        rule=dict(rule_id="fixture-selected",evidence_id="fixture-development",
                  trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                  frozen_at=_iso(self.now),profile=profile)
        def context(q,now):
            return dict(trade_type="buy_hold",rule=rule,entry_budget="300",
                        position=dict(paper_only=True,provenance="synthetic",
                            instrument=E.instrument,review_id="fixture-reconciled-flat",
                            coverage_verified=True,observed_at=_iso(now),
                            quantity=0,available_quantity=0))
        self.entry(300)
        r=self.tick(422,decision_context=context)
        d=r["decisions"][0]["decision"]
        self.assertEqual(d["action"],"BUY")
        self.assertEqual(Decimal(d["expected_net"]),12)
        self.assertEqual(d["quantity"],100)
        self.assertFalse(d["order_authorized"])
        self.assertFalse(d["actual_fills"])
        saved=json.loads(self.ledger.db.execute(
            "SELECT payload FROM pattern_cycle_dispositions ORDER BY received DESC LIMIT 1"
        ).fetchone()[0])
        self.assertEqual(saved["decision"],r["decisions"][0])
        self.assertEqual(self.tick(423,decision_context=context)["decisions"],[])
        self.capture(481,"2.40")
        no_match=self.tick(483,decision_context=context)["decisions"][0]
        self.assertEqual(no_match["status"],"no_matching_forecast")
        self.assertEqual(no_match["decision"]["action"],"NO TRADE")

    def test_ben_links_abstention_to_matured_observed_outcome(self):
        from midas_core.ben_learning import pattern_feedback
        self.entry()
        self.tick(122)
        self.capture(181,"2.40")
        self.tick(183)
        self.capture(242,"2.35")
        self.tick(244)
        profile=self.cycle.book.report(self.episodes()[0])["forecasts"][0]["forecast"]["profile"]
        rule=dict(rule_id="fixture-selected",evidence_id="fixture-development",
                  trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                  frozen_at=_iso(self.now),profile=profile)
        def context(q,now):
            return dict(trade_type="buy_hold",rule=rule,entry_budget="1",
                        position=dict(paper_only=True,provenance="synthetic",
                            instrument=E.instrument,review_id="fixture-reconciled-flat",
                            coverage_verified=True,observed_at=_iso(now),
                            quantity=0,available_quantity=0))
        self.entry(300)
        route=self.tick(422,decision_context=context)["decisions"][0]
        self.assertEqual(route["decision"]["action"],"NO TRADE")
        fid=route["matched_forecast_id"]
        self.assertIsNotNone(fid)
        pending=pattern_feedback(self.ledger,since=T+420*S,through=self.now)
        self.assertEqual(pending["rows"][0]["outcome_status"],"pending")
        self.assertEqual(pending["rows"][0]["decisions"][0]["disposition"],"no_trade")
        self.ledger.db.close()
        self.open()
        self.capture(481,"2.40")
        self.tick(483,decision_context=context)
        self.capture(542,"2.35")
        self.tick(544,decision_context=context)
        feedback=pattern_feedback(self.ledger,since=T+420*S,through=self.now)
        entry=next(r for r in feedback["rows"] if r["forecast_id"]==fid)
        self.assertEqual(entry["opportunity"],"positive_unselected_model")
        self.assertEqual(Decimal(entry["grade"]["net"]),12)
        self.assertFalse(entry["actual_fills"])
        self.assertEqual(len(entry["decisions"]),1)
        first=pattern_feedback(self.ledger,since=T,through=self.now,limit=1)
        self.assertTrue(first["more"])
        second=pattern_feedback(self.ledger,since=T,through=self.now,limit=1,after=first["next_after"])
        self.assertNotEqual(first["rows"][0]["forecast_id"],second["rows"][0]["forecast_id"])

    def test_decision_context_missing_or_catchup_never_invents_order(self):
        self.entry()
        calls=[]
        def context(q,now):
            calls.append(q.evidence_id)
            return None
        self.assertEqual(self.tick(122,limit=2,decision_context=context)["decisions"],[])
        self.assertEqual(calls,[])
        r=self.tick(123,decision_context=context)
        self.assertEqual(len(calls),1)
        self.assertEqual(r["decisions"][0]["status"],"decision_context_missing")
        self.assertIsNone(r["decisions"][0]["decision"])
        self.assertFalse(r["decisions"][0]["order_authorized"])

    def test_fresh_cutoff_can_request_required_exit_without_forecast(self):
        self.capture(3600,"2.20")
        def context(q,now):
            return dict(trade_type="buy_hold",rule=None,
                        position=dict(paper_only=True,provenance="synthetic",
                            instrument=E.instrument,review_id="fixture-reconciled-held",
                            coverage_verified=True,observed_at=_iso(now),
                            quantity=5,available_quantity=5))
        r=self.tick(3602,decision_context=context)
        d=r["decisions"][0]["decision"]
        self.assertEqual(d["action"],"SELL")
        self.assertEqual(d["reason"],"mandatory_exit_cutoff")
        self.assertFalse(d["order_authorized"])

    def test_independent_rumor_trigger_without_price_movement_and_shared_decision(self):
        from midas_core.pattern_profit_learning import Conditions,ContextTrigger
        trigger=ContextTrigger("fixture-context.v1",(("rumor","positive"),),120,"D")
        # Separate database and scope for the explicit contextual plan.
        self.ledger.db.close()
        self.path=Path(self.temp.name)/"context-learning.sqlite3"
        self.open()
        # Replace the unused initial stream before processing any captures.
        self.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.ledger.db.commit()
        self.cycle=self.make_cycle(patterns=[trigger])
        self.ledger.db.executescript("""CREATE TABLE news_observations(
            id INTEGER PRIMARY KEY,story TEXT,version TEXT,seen_at TEXT,ingested_at TEXT,payload TEXT)""")
        payload=_json(dict(source="feed",clock_consistent=True,relevance_status="candidate",
                           freshness="fresh",affected_symbols=["ABCD"],scope=[]))
        def event(ident,sec):
            with self.ledger.db:
                self.ledger.db.execute("INSERT INTO news_observations VALUES(?,?,?,?,?,?)",
                    (ident,f"story-{ident}",f"version-{ident}",_iso(T+sec*S),_iso(T+(sec+1)*S),payload))
        def coverage(q,start,now):
            return dict(scope="verified-news-scope",coverage_id="fixture-proof",
                        start=start,through=q.event_at,available_at=q.available_at)
        def features(q,start,now):
            return Conditions("fixture-context.v1",(("rumor","positive"),),
                              ("fixture-feature",),q.evidence_id,q.available_at)
        # No entry price sequence at all: the first fresh quote suffices.
        event(1,-10)
        self.capture(0,"2.20")
        first=self.tick(2,news_coverage=coverage,conditions=features)
        self.assertEqual(first["forecast_statuses"]["issued"],1)
        ident=self.episodes()[0]
        saved=self.cycle.book.report(ident)
        forecast=next(x["forecast"] for x in saved["forecasts"]
                      if x["forecast"]["profile"]["comparison"]=="market_plus_news")
        self.assertEqual(forecast["profile"]["entry_trigger"],trigger.record())
        self.assertEqual(len(saved["episode"]["entry_history"]),1)
        self.capture(60,"2.40")
        self.tick(62,news_coverage=coverage,conditions=features)
        self.capture(100,"2.35")
        self.tick(102,news_coverage=coverage,conditions=features)
        self.assertEqual(self.cycle.book.report(ident)["status"],"resolved")
        # The same rumor must not inflate empirical support.
        self.capture(105,"2.35")
        repeat=self.tick(107,news_coverage=coverage,conditions=features)
        self.assertEqual(repeat["forecast_statuses"]["context_trigger_already_sampled"],1)
        event(2,290)
        self.capture(300,"2.35")
        rule=dict(rule_id="fixture-rule",evidence_id="fixture-development",trade_type="buy_hold",
                  instrument=E.instrument,provenance="synthetic",frozen_at=_iso(T+105*S),
                  profile=forecast["profile"])
        def context(q,now):
            return dict(trade_type="buy_hold",rule=rule,entry_budget="300",
                        position=dict(paper_only=True,provenance="synthetic",instrument=E.instrument,
                        review_id="fixture-flat",coverage_verified=True,observed_at=_iso(now),
                        quantity=0,available_quantity=0))
        second=self.tick(302,news_coverage=coverage,conditions=features,decision_context=context)
        self.assertEqual(second["forecast_statuses"]["issued"],1)
        d=second["decisions"][0]["decision"]
        self.assertEqual(d["action"],"BUY")
        self.assertEqual(Decimal(d["expected_net"]),12)
        self.assertFalse(d["order_authorized"])

    def test_context_trigger_missing_coverage_never_issues(self):
        from midas_core.pattern_profit_learning import Conditions,ContextTrigger
        trigger=ContextTrigger("fixture-context.v1",(("news","positive"),),120,"D")
        self.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.ledger.db.commit()
        self.cycle=self.make_cycle(patterns=[trigger])
        def features(q,start,now):
            return Conditions("fixture-context.v1",(("news","positive"),),
                              ("fixture-feature",),q.evidence_id,q.available_at)
        self.capture(0,"2.20")
        r=self.tick(2,conditions=features)
        self.assertEqual(r["forecast_statuses"]["context_trigger_unknown"],1)
        self.assertEqual(self.episodes(),[])

    def setup_context_exit(self,*,entry="DU"):
        from midas_core.pattern_profit_learning import ContextExit,ContextExitPattern
        trigger=ContextExit("fixture-context.v1",(("rumor","negative"),),120)
        candidate=ContextExitPattern(entry,trigger)
        self.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.ledger.db.commit()
        self.cycle=self.make_cycle(patterns=[candidate])
        self.ledger.db.executescript("""CREATE TABLE news_observations(
            id INTEGER PRIMARY KEY,story TEXT,version TEXT,seen_at TEXT,ingested_at TEXT,payload TEXT)""")
        return candidate

    def exit_event(self,sec):
        payload=_json(dict(source="feed",clock_consistent=True,relevance_status="candidate",
                           freshness="fresh",affected_symbols=["ABCD"],scope=[]))
        with self.ledger.db:
            self.ledger.db.execute("INSERT INTO news_observations VALUES(?,?,?,?,?,?)",
                (1,"rumor-story","rumor-version",_iso(T+sec*S),_iso(T+(sec+1)*S),payload))

    def exit_coverage(self,q,start,now):
        return dict(scope="verified-news-scope",coverage_id="fixture-proof",
                    start=start,through=q.event_at,available_at=q.available_at)

    def exit_features(self,q,start,now):
        from midas_core.pattern_profit_learning import Conditions
        label="negative" if q.event_at>=T+180*S else "none"
        return Conditions("fixture-context.v1",(("rumor",label),),
                          ("fixture-classification",),q.evidence_id,q.available_at)

    def test_contextual_exit_learns_first_matching_event_without_price_reversal(self):
        candidate=self.setup_context_exit()
        self.entry()
        self.tick(122,news_coverage=self.exit_coverage,conditions=self.exit_features)
        ident=self.episodes()[0]
        r=self.cycle.book.report(ident)
        self.assertEqual(r["episode"]["exit_trigger"],candidate.exit.record())
        self.assertEqual(r["forecasts"][0]["forecast"]["profile"]["exit_trigger"],candidate.exit.record())
        self.capture(150,"2.30")
        self.tick(152,news_coverage=self.exit_coverage,conditions=self.exit_features)
        self.exit_event(170)
        # Rising rather than falling price; the rumor is the exit.
        self.capture(180,"2.40")
        self.tick(182,news_coverage=self.exit_coverage,conditions=self.exit_features)
        report=self.cycle.book.report(ident)
        self.assertEqual(report["status"],"resolved")
        self.assertEqual(report["episode"]["terminal"]["reason"],"first_contextual_exit")
        self.assertEqual(Decimal(report["episode"]["terminal"]["net"]),17)
        self.assertEqual(report["episode"]["last_exit_assessment"]["context"]["news"]["event_ids"],[1])
        holds=[x["grade"] for x in report["forecasts"] if x["forecast"]["profile"]["stage"]=="hold"]
        self.assertTrue(holds)
        self.assertTrue(all(Decimal(x["incremental_net"])==10 for x in holds))
        self.assertFalse(report["actual_fills"])

    def test_contextual_exit_unknown_or_late_is_not_a_resolved_profit(self):
        self.setup_context_exit()
        self.entry()
        self.tick(122)
        ident=self.episodes()[0]
        self.capture(150,"2.30")
        self.capture(180,"2.40")
        self.exit_event(170)
        def late(q,start,now):
            return dict(scope="verified-news-scope",coverage_id="late-proof",start=start,
                        through=q.event_at,available_at=T+182*S)
        self.tick(182,news_coverage=late,conditions=self.exit_features)
        r=self.cycle.book.report(ident)
        self.assertEqual(r["status"],"unresolved")
        self.assertEqual(r["episode"]["terminal"]["reason"],"context_exit_unknown")
        self.assertTrue(all(x["grade"]["net"] is None for x in r["forecasts"]))

    def test_contextual_exit_reviews_verified_holding_without_modeled_episode(self):
        candidate=self.setup_context_exit()
        self.exit_event(170)
        self.capture(180,"2.40")
        def context(q,now):
            profile=dict(instrument=E.instrument,feed=q.feed,session_kind=q.session_kind,
                         stage="hold",pattern=candidate.name,exit_trigger=candidate.exit.record(),
                         costs=self.cycle.costs.record(),
                         cutoff_offset_seconds=(q.session_end-self.cycle.exit_cutoff).total_seconds(),
                         gap_seconds=self.cycle.max_gap.total_seconds())
            rule=dict(rule_id="fixture-selected",evidence_id="fixture-historical",
                      trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                      frozen_at=_iso(T),profile=profile)
            return dict(trade_type="buy_hold",rule=rule,
                        position=dict(paper_only=True,provenance="synthetic",
                        instrument=E.instrument,review_id="fixture-held",coverage_verified=True,
                        observed_at=_iso(now),quantity=100,available_quantity=100,
                        hold_profile=profile,hold_profile_evidence_id="fixture-matched-holding"))
        r=self.tick(182,news_coverage=self.exit_coverage,conditions=self.exit_features,
                    decision_context=context)
        self.assertEqual(self.episodes(),[])
        d=r["decisions"][0]["decision"]
        self.assertEqual(d["action"],"SELL")
        self.assertEqual(d["reason"],"selected_contextual_exit_matched")
        self.assertEqual(d["quantity"],100)
        self.assertIsNone(d["expected_incremental_net"])
        self.assertFalse(d["order_authorized"])
        self.assertEqual(d["contextual_exit"]["context"]["news"]["event_ids"],[1])
        self.capture(190,"2.41")
        d=self.tick(192,conditions=self.exit_features,decision_context=context)["decisions"][0]["decision"]
        self.assertEqual(d["action"],"NO TRADE")
        self.assertTrue(d["review_required"])
        self.capture(200,"2.42")
        def unverified(q,now):
            ctx=context(q,now)
            del ctx["position"]["hold_profile_evidence_id"]
            return ctx
        d=self.tick(202,news_coverage=self.exit_coverage,conditions=self.exit_features,
                    decision_context=unverified)["decisions"][0]["decision"]
        self.assertEqual(d["action"],"NO TRADE")
        self.assertTrue(d["review_required"])

    def test_catch_up_only_grades_no_retroactive_entry(self):
        self.entry()
        self.capture(181,"2.40")
        a=self.tick(183,limit=2)
        self.assertEqual(a["status"],"catching_up")
        self.assertEqual(self.episodes(),[])
        b=self.tick(200,limit=2)
        self.assertEqual(b["status"],"observing")
        self.assertEqual(self.episodes(),[])
        self.assertEqual(b["forecast_statuses"]["grading_only_no_retroactive_forecast"],2)

    def test_invalid_row_breaks_open_episode_and_later_learning_continues(self):
        self.entry()
        self.tick(122)
        ident=self.episodes()[0]
        self.capture(181,"2.40",delay_minutes=None)
        self.capture(242,"2.35")
        r=self.tick(244)
        self.assertEqual(r["dispositions"]["unknown_or_nonzero_delay"],1)
        self.assertEqual(self.cycle.book.report(ident)["status"],"unresolved")
        grade=self.cycle.book.report(ident)["forecasts"][0]["grade"]
        self.assertIsNone(grade["net"])
        self.assertEqual(grade["reason"],"ineligible_capture")
        self.assertEqual(self.tick(245)["processed"],0)

    def test_verified_news_coverage_derives_existing_canonical_version_ids(self):
        self.ledger.db.executescript("""CREATE TABLE news_observations(
            id INTEGER PRIMARY KEY,story TEXT,version TEXT,seen_at TEXT,ingested_at TEXT,payload TEXT)""")
        payload=_json(dict(source="feed",clock_consistent=True,relevance_status="candidate",
                           freshness="fresh",affected_symbols=["ABCD"],scope=[]))
        with self.ledger.db:
            for ident in (1,2):
                self.ledger.db.execute("INSERT INTO news_observations VALUES(?,?,?,?,?,?)",
                    (ident,"story","same_version",_iso(T+50*S),_iso(T+51*S),payload))
        def coverage(q,start,now):
            return dict(scope="verified-news-scope",coverage_id="fixture-proof",
                        start=start,through=q.event_at,available_at=q.available_at)
        self.entry()
        r=self.tick(122,news_coverage=coverage)
        self.assertEqual(r["forecast_statuses"]["issued"],1)
        forecasts=self.cycle.book.report(self.episodes()[0])["forecasts"]
        self.assertEqual(len(forecasts),3)
        for x in forecasts:
            self.assertEqual(x["forecast"]["context"]["news"]["event_ids"],[1])
        self.assertEqual({x["forecast"]["profile"]["comparison"] for x in forecasts},
                         {"market_all","matched_market","market_plus_news"})

    def test_atomic_failure_rolls_back_cursor_and_prior_grades(self):
        self.entry()
        self.tick(122)
        ident=self.episodes()[0]
        self.capture(181,"2.40")
        self.capture(242,"2.35")
        self.entry(300)
        def fail(*args):
            raise RuntimeError("context adapter failed")
        with self.assertRaisesRegex(RuntimeError,"context adapter failed"):
            self.tick(422,news_coverage=fail)
        self.assertEqual(self.cycle.book.report(ident)["status"],"open")
        self.assertEqual(len(self.episodes()),1)
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_cycle_dispositions").fetchone()[0],3)
        self.tick(422)
        self.assertEqual(self.cycle.book.report(ident)["status"],"resolved")
        self.assertEqual(len(self.episodes()),2)

    def test_duplicate_and_conflicting_events_never_add_a_sample(self):
        self.entry()
        self.tick(122)
        ident=self.episodes()[0]
        self.capture(120,"2.20",receipt_seconds=3)
        r=self.tick(124)
        self.assertEqual(r["dispositions"],{"repeated_quote_event":1})
        self.capture(120,"2.21",receipt_seconds=4)
        r=self.tick(125)
        self.assertEqual(r["dispositions"],{"conflicting_capture":1})
        self.assertEqual(self.cycle.book.report(ident)["status"],"unresolved")

    def test_session_end_unresolved_does_not_invent_coverage(self):
        self.entry()
        self.tick(122)
        ident=self.episodes()[0]
        self.now=self.cycle.end+S
        r=self.cycle.tick()
        self.assertEqual(r["status"],"session_ended")
        self.assertEqual(r["unresolved_at_end"],1)
        self.assertEqual(self.cycle.book.report(ident)["episode"]["terminal"]["reason"],
                         "session_ended_without_verified_exit")
        self.assertEqual(self.cycle.tick()["processed"],0)

    def test_same_session_configuration_cannot_be_silently_changed(self):
        with self.assertRaisesRegex(ValueError,"policy changed"):
            self.make_cycle(min_support=2)

    def test_retention_prunes_own_rows_not_source(self):
        self.entry()
        self.tick(122)
        before=self.source.read_bytes()
        self.now=T+timedelta(days=190)
        r=self.cycle.prune()
        self.assertEqual(r,dict(dispositions=3,reevaluations=0,streams=1,episodes=1))
        self.assertEqual(self.source.read_bytes(),before)


if __name__=="__main__":
    unittest.main()
