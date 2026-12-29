from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso,_json
from midas_core.trade_opportunity import VerifiedQuote,EquityInstrument,OptionContract,CostEstimate
from midas_core.trade_pattern_research import Pattern
from midas_core.pattern_profit_learning import PatternProfitLearning,Conditions

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)
E=EquityInstrument("ABCD","US_STOCK","fixture-listing")
O=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)
P=Pattern("DU","D")
COST=CostEstimate("fixture",100,"1",".5",".5")


class PatternProfitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"learning.sqlite3"
        self.now=T
        self.open()

    def open(self):
        self.ledger=ProspectiveLedger(self.path,provenance="synthetic",clock=lambda:self.now)
        self.book=PatternProfitLearning(self.ledger)
        self.addCleanup(self.ledger.db.close)

    def q(self,sec,bid,**changes):
        event=T+sec*S
        values=dict(contract=E,feed="fixture",evidence_id=f"q{sec}",event_at=event,
                    available_at=event+S,bid=str(bid),ask=str(Decimal(str(bid))+Decimal(".01")),
                    bid_size=500,ask_size=500,delay_minutes=0,provenance="synthetic")
        values.update(changes)
        return VerifiedQuote(**values)

    def at(self,q):
        self.now=q.available_at+S

    def history(self,start=0,**changes):
        return [self.q(start+sec,b,**changes) for sec,b in [(0,"2.20"),(61,"2.10"),(120,"2.20")]]

    def issue(self,history=None,**changes):
        history=history or self.history()
        self.at(history[-1])
        params=dict(costs=COST,max_gap=timedelta(minutes=5),exit_cutoff=T+3600*S,
                    window_sessions=5,min_support=1)
        params.update(changes)
        return self.book.issue(history,P,**params)

    def advance(self,q):
        self.at(q)
        return self.book.observe(q)

    def run_episode(self,start,exit_bid,**changes):
        issue=self.issue(self.history(start),**changes)
        ident=issue["episode_id"]
        continued=self.q(start+181,"2.40")
        self.advance(continued)
        hold=self.book.hold(ident,continued)
        self.advance(self.q(start+242,exit_bid))
        return issue,hold,self.book.report(ident)

    def test_frozen_profit_feedback_and_hold_delta_are_distinct(self):
        a,h,r=self.run_episode(0,"2.35")
        self.assertEqual(a["forecasts"][0]["estimate"]["status"],"insufficient_evidence")
        self.assertEqual(h["forecasts"][0]["exit_now_net"],"17.00")
        grades={f["forecast"]["profile"]["stage"]:f["grade"] for f in r["forecasts"]}
        self.assertEqual(Decimal(grades["entry"]["net"]),12)
        self.assertEqual(Decimal(grades["hold"]["incremental_net"]),-5)
        self.assertIsNone(grades["entry"]["brier"])
        b,h2,r2=self.run_episode(300,"2.15")
        self.assertEqual(Decimal(b["forecasts"][0]["estimate"]["probabilities"]["profit"]),1)
        self.assertEqual(Decimal(h2["forecasts"][0]["estimate"]["hold_comparison"]["probability_improves"]),0)
        self.assertEqual(Decimal(h2["forecasts"][0]["estimate"]["hold_comparison"]["expected_incremental_net"]),-5)
        grades2={f["forecast"]["profile"]["stage"]:f["grade"] for f in r2["forecasts"]}
        self.assertEqual(Decimal(grades2["entry"]["net"]),-8)
        self.assertEqual(Decimal(grades2["entry"]["brier"]),2)
        third=self.issue(self.history(600))
        e=third["forecasts"][0]["estimate"]
        self.assertEqual(e["resolved"],2)
        self.assertEqual(Decimal(e["probabilities"]["profit"]),Decimal(".5"))
        self.assertEqual(Decimal(e["expected_net"]),2)
        self.assertEqual(Decimal(e["expected_holding_seconds"]),122)
        self.assertFalse(third["order_authorized"])
        self.assertFalse(r2["actual_fills"])
        self.assertEqual(self.book.report(a["episode_id"]),r)

    def test_restart_dedup_and_no_overlapping_entry(self):
        issued=self.issue()
        ident=issued["episode_id"]
        self.ledger.db.close()
        self.open()
        self.assertEqual(self.issue()["status"],"already_recorded")
        continued=self.q(181,"2.40")
        self.advance(continued)
        a=self.book.hold(ident,continued)
        self.assertEqual(a,self.book.hold(ident,continued))
        self.assertEqual(self.book.observe(continued),[])
        # Attempt a new matching entry while prior path is open.
        self.assertEqual(self.issue(self.history(300))["status"],"prior_episode_open_or_unresolved")
        self.advance(self.q(550,"2.35"))
        self.assertEqual(self.book.report(ident)["status"],"unresolved")
        self.assertEqual(len(self.book.report(ident)["forecasts"]),2)

    def test_unresolved_exit_not_a_win_loss_or_silent_drop(self):
        issue=self.issue()
        self.advance(self.q(181,"2.40"))
        self.advance(self.q(242,"2.35",bid_size=1))
        r=self.book.report(issue["episode_id"])
        self.assertEqual(r["status"],"unresolved")
        self.assertIsNone(r["forecasts"][0]["grade"]["net"])
        self.assertEqual(r["forecasts"][0]["grade"]["reason"],"insufficient_exit_size")
        self.assertEqual(self.issue(self.history(300))["status"],"prior_episode_open_or_unresolved")

    def test_missing_exit_expiry_requires_verified_coverage(self):
        issue=self.issue()
        self.now=T+3601*S
        with self.assertRaises(ValueError):
            self.book.expire(issue["episode_id"],coverage_id="audit",through=T+3500*S)
        self.assertEqual(self.book.expire(issue["episode_id"],coverage_id="audit",through=T+3600*S),"unresolved")
        r=self.book.report(issue["episode_id"])
        self.assertEqual(r["episode"]["terminal"]["reason"],"no_observed_exit_before_cutoff")
        self.assertIsNone(r["forecasts"][0]["grade"]["net"])

    def test_market_condition_isolation_and_future_rejection(self):
        h=self.history()
        cond=Conditions("feature.v1",(("volume","high"),),("bar1",),h[-1].evidence_id,h[-1].available_at)
        self.run_episode(0,"2.35",conditions=cond)
        h2=self.history(300)
        other=Conditions("feature.v1",(("volume","low"),),("bar2",),h2[-1].evidence_id,h2[-1].available_at)
        bad=replace(other,available_at=h2[-1].available_at+10*S)
        with self.assertRaises(ValueError):
            self.issue(h2,conditions=bad)
        e=self.issue(h2,conditions=other)["forecasts"][0]["estimate"]
        self.assertEqual(e["resolved"],0)
        self.assertIsNone(e["probabilities"])

    def test_news_uses_existing_ingested_versions_and_matched_baseline(self):
        self.ledger.db.executescript("""CREATE TABLE news_observations(
            id INTEGER PRIMARY KEY,story TEXT,version TEXT,seen_at TEXT,ingested_at TEXT,payload TEXT);""")
        h=self.history()
        payload=_json(dict(source="feed",clock_consistent=True,relevance_status="candidate",
                           freshness="fresh",affected_symbols=["ABCD"],scope=[]))
        with self.ledger.db:
            for ident in (1,2):
                self.ledger.db.execute("INSERT INTO news_observations VALUES(?,?,?,?,?,?)",
                    (ident,"story","same_version",_iso(T+50*S),_iso(T+51*S),payload))
        ctx=dict(scope="verified-news-scope",coverage_id="scope-proof",start=T,through=h[-1].event_at,
                 available_at=h[-1].available_at,event_ids=[])
        with self.assertRaises(ValueError):
            self.issue(h,news=ctx)
        ctx["event_ids"]=[1]
        a=self.issue(h,news=ctx)
        self.assertEqual(len(a["forecasts"]),3)
        profiles={f["profile"]["comparison"]:f for f in a["forecasts"]}
        self.assertEqual(profiles["market_plus_news"]["profile"]["news_state"],"event")
        self.assertEqual(profiles["matched_market"]["recorded_at"],profiles["market_plus_news"]["recorded_at"])
        self.advance(self.q(181,"2.40"))
        self.advance(self.q(242,"2.35"))
        h2=self.history(300)
        # Unknown coverage still learns from the market, never invents no-event.
        b=self.issue(h2)
        self.assertEqual(len(b["forecasts"]),1)
        self.assertEqual(b["forecasts"][0]["estimate"]["resolved"],1)

    def test_ben_matched_news_feedback_uses_same_checkpoint_and_outcome(self):
        from midas_core.ben_learning import matched_news_feedback
        self.ledger.db.executescript("""CREATE TABLE news_observations(
            id INTEGER PRIMARY KEY,story TEXT,version TEXT,seen_at TEXT,ingested_at TEXT,payload TEXT);""")
        for start in (0,300):
            h=self.history(start)
            ctx=dict(scope="verified-scope",coverage_id="proof"+str(start),
                     start=h[0].event_at,through=h[-1].event_at,
                     available_at=h[-1].available_at,event_ids=[])
            self.issue(h,news=ctx)
            self.advance(self.q(start+181,"2.40"))
            self.advance(self.q(start+242,"2.35"))
        result=matched_news_feedback(self.ledger,since=T,through=self.now,limit=1)
        self.assertTrue(result["more"])
        self.assertEqual(result["rows"][0]["status"],"unscored")
        result=matched_news_feedback(self.ledger,since=T,through=self.now,
                                     after=result["next_after"],limit=1)
        self.assertFalse(result["more"])
        row=result["rows"][0]
        self.assertEqual(row["news_state"],"covered_no_event")
        self.assertEqual(row["status"],"paired_scored")
        self.assertEqual(Decimal(row["brier_improvement"]),0)
        self.assertFalse(result["method_selected"])
        # Mismatched outcome must never become evidence of improvement.
        with self.ledger.db:
            self.ledger.db.execute("UPDATE pattern_grades SET payload=json_set(payload,'$.net','999') WHERE forecast_id=?",
                                   (row["conditioned_id"],))
        again=matched_news_feedback(self.ledger,since=T,through=self.now)
        self.assertEqual(again["rows"][-1]["status"],"outcome_mismatch")

    def test_no_backfill_and_quote_provenance_guard(self):
        h=self.history()
        self.now=h[-1].available_at+20*S
        with self.assertRaises(ValueError):
            self.book.issue(h,P,costs=COST,max_gap=timedelta(minutes=5),
                            exit_cutoff=T+3600*S,window_sessions=5,min_support=1)
        with self.assertRaises(ValueError):
            self.issue([replace(q,provenance="forward_observation") for q in h])

    def test_option_multiplier_and_retention(self):
        history=self.history(contract=O)
        issue=self.issue(history,costs=CostEstimate("fixture",1,"1",".5",".5"))
        self.advance(self.q(181,"2.40",contract=O))
        self.advance(self.q(242,"2.35",contract=O))
        r=self.book.report(issue["episode_id"])
        self.assertEqual(Decimal(r["forecasts"][0]["grade"]["net"]),12)
        self.now=T+timedelta(days=190)
        self.assertEqual(self.book.prune(),1)
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_forecasts").fetchone()[0],0)
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_grades").fetchone()[0],0)


if __name__=="__main__":
    unittest.main()
