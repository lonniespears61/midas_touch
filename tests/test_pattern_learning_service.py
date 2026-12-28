from contextlib import closing,redirect_stdout
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
import io
import json
import sqlite3
import tempfile
import unittest

from midas_core.pattern_learning_service import PatternLearningService,load_plans,VERSION
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso
from midas_core.trade_opportunity_bridge import FEED
from midas_core import market_learning_bridge

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.source=root/"market.sqlite3"
        self.dest=root/"learning.sqlite3"
        self.manifest=root/"patterns.json"
        self.now=T
        with closing(sqlite3.connect(self.source)) as db,db:
            db.execute("CREATE TABLE captures(received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))")
            db.execute("CREATE INDEX captures_market_cursor ON captures(category,symbol,kind,received)")
        self.plan=dict(instrument=dict(category="US_ETF",symbol="SPY",security_id="fixture"),
                       provider_instrument_id="1001",valid_from=_iso(T),verified_at=_iso(T),
                       verification_id="fixture-proof",size_unit="shares",session_kind="regular",
                       start=_iso(T),exit_cutoff=_iso(T+3600*S),patterns=[dict(entry="DU",exit="D")],
                       costs=dict(version="fixture",quantity=100,fees="1",slippage=".5",allocated_operating=".5"),
                       max_gap_seconds=300,window_sessions=5,min_support=1)
        self.write()
        self.ledger=ProspectiveLedger(self.dest,provenance="synthetic",clock=lambda:self.now)
        self.addCleanup(self.ledger.db.close)

    def write(self,plans=None,**changes):
        data=dict(version=VERSION,mode="observation_only",plans=[self.plan] if plans is None else plans)
        data.update(changes)
        self.manifest.write_text(json.dumps(data),encoding="utf-8")

    def capture(self,seconds,bid,ask):
        event=T+seconds*S
        receipt=_iso(event+S)
        payload=dict(symbol="SPY",provider=FEED,received_at=receipt,session="regular",
                     instrument_id=1001,quote_time=int(event.timestamp()*1000),delay_minutes=0,
                     bid=bid,ask=ask,bid_size=500,ask_size=500,currency="USD")
        with closing(sqlite3.connect(self.source)) as db,db:
            db.execute("INSERT INTO captures VALUES(?,?,?,?,?,?)",
                       (receipt,"US_ETF","SPY","snapshot","received_unverified",json.dumps(payload)))

    def test_existing_loop_checks_opt_in_news_between_broad_passes(self):
        from unittest.mock import Mock
        service=Mock()
        service.ledger=self.ledger
        service.tick.side_effect=[dict(streams=[dict(processed=0)]),
                                  dict(streams=[dict(reevaluations=[{"fixture":True}])]),
                                  dict(streams=[dict(processed=0)]),
                                  dict(streams=[dict(processed=1)])]
        news=Mock()
        context=Mock()
        pause=Mock()
        emit=Mock()
        market_learning_bridge._observation_pause(service,news,context,pause=pause,emit=emit)
        self.assertEqual([call.args for call in pause.call_args_list],[(1,)]*5)
        self.assertEqual(news.ingest.call_count,4)
        self.assertEqual(service.tick.call_count,4)
        self.assertEqual(emit.call_count,2)
        pause.reset_mock()
        market_learning_bridge._observation_pause(service,news,None,pause=pause)
        pause.assert_called_once_with(5)
        self.assertEqual(news.ingest.call_count,4)

    def test_service_reads_new_observations_and_grades_in_existing_ledger(self):
        service=PatternLearningService(self.ledger,self.source,self.manifest)
        for sec,b,a in [(0,"2.20","2.21"),(61,"2.10","2.11"),(120,"2.20","2.21")]:
            self.capture(sec,b,a)
        self.now=T+122*S
        before=self.source.read_bytes()
        result=service.tick()
        self.assertEqual(result["news_coverage"],"unknown")
        self.assertEqual(result["streams"][0]["forecast_statuses"]["issued"],1)
        self.assertEqual(self.source.read_bytes(),before)
        self.capture(181,"2.40","2.41")
        self.now=T+183*S
        service=PatternLearningService(self.ledger,self.source,self.manifest)
        self.assertEqual(service.tick()["streams"][0]["forecast_statuses"]["hold_comparison"],1)
        self.capture(242,"2.35","2.36")
        self.now=T+244*S
        result=service.tick()
        self.assertEqual(self.ledger.db.execute("SELECT status FROM pattern_episodes").fetchone()[0],"resolved")
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_grades").fetchone()[0],2)
        feedback=result["ben_feedback"]
        self.assertEqual(len(feedback["rows"]),2)
        entry=next(r for r in feedback["rows"] if r["forecast"]["profile"]["stage"]=="entry")
        self.assertEqual(entry["opportunity"],"unlinked_prediction")
        self.assertEqual(entry["grade"]["net"],"12.00")
        self.assertFalse(entry["actual_fills"])
        self.now=T+245*S
        self.assertEqual(service.tick()["ben_feedback"]["rows"],[])
        self.assertFalse(result["order_authorized"])

    def test_contextual_exit_manifest_for_price_or_context_entry(self):
        from midas_core.pattern_profit_learning import ContextExit,ContextExitPattern,ContextTrigger
        terminal=dict(feature_version="fixture-context.v1",labels={"rumor":"negative"},
                      lookback_seconds=120)
        entry=dict(feature_version="fixture-context.v1",labels={"news":"positive"},
                   lookback_seconds=120,exit=terminal)
        self.write(plans=[dict(self.plan,patterns=[dict(entry="DU",exit=terminal),entry])])
        _,kwargs,_=next(iter(load_plans(self.manifest).values()))
        exit_rule=ContextExit("fixture-context.v1",(("rumor","negative"),),120)
        self.assertEqual(kwargs["patterns"],(ContextExitPattern("DU",exit_rule),
                         ContextTrigger("fixture-context.v1",(("news","positive"),),120,exit_rule)))
        self.write(plans=[dict(self.plan,patterns=[dict(entry="DU",exit=dict(terminal,labels={"rumor":"unknown"}))])])
        with self.assertRaises(ValueError):
            load_plans(self.manifest)

    def test_explicit_context_only_manifest_candidate(self):
        from midas_core.pattern_profit_learning import ContextTrigger
        candidate=dict(feature_version="fixture-context.v1",labels={"rumor":"positive"},
                       lookback_seconds=120,exit="D")
        self.write(plans=[dict(self.plan,patterns=[candidate])])
        _,kwargs,_=next(iter(load_plans(self.manifest).values()))
        self.assertEqual(kwargs["patterns"],(ContextTrigger("fixture-context.v1",
                                  (("rumor","positive"),),120,"D"),))
        self.write(plans=[dict(self.plan,patterns=[dict(candidate,labels={"rumor":"unknown"})])])
        with self.assertRaises(ValueError):
            load_plans(self.manifest)

    def test_manifest_requires_explicit_research_only_verified_policy(self):
        for changes in (dict(mode="live"),dict(version="unknown"),dict(plans=[])):
            self.write(**changes)
            with self.assertRaises(ValueError):
                load_plans(self.manifest)
        self.write(plans=[self.plan,self.plan])
        with self.assertRaises(ValueError):
            load_plans(self.manifest)
        missing=dict(self.plan);missing.pop("costs")
        self.write(plans=[missing])
        with self.assertRaises(ValueError):
            load_plans(self.manifest)
        self.write(plans=[dict(self.plan,size_unit="contracts")])
        with self.assertRaises(ValueError):
            load_plans(self.manifest)

    def test_future_plan_waits_without_issuing(self):
        self.write(plans=[dict(self.plan,start=_iso(T+600*S))])
        service=PatternLearningService(self.ledger,self.source,self.manifest)
        result=service.tick()
        self.assertEqual(result["status"],"no_active_verified_session")
        self.assertEqual(result["streams"],[])
        self.assertFalse(self.ledger.db.execute("SELECT 1 FROM sqlite_master WHERE name='pattern_episodes'").fetchone())

    def test_unfinished_scope_cannot_disappear_at_restart(self):
        service=PatternLearningService(self.ledger,self.source,self.manifest)
        service.tick()
        other=dict(self.plan,instrument=dict(category="US_ETF",symbol="QQQ",security_id="other"))
        self.write(plans=[other])
        with self.assertRaisesRegex(ValueError,"Unfinished pattern stream"):
            PatternLearningService(self.ledger,self.source,self.manifest)

    def test_existing_cli_uses_opt_in_only(self):
        args=["market_learning_bridge","--collector",str(self.source),"--ledger",str(self.dest),
              "--verified-feed",FEED,"--price-basis","unadjusted_trade_price","--bar-time","start"]
        # Test actual entry point using the same synthetic ledger.
        # Its context-manager closes the connection on completion.
        for sec,b,a in [(0,"2.20","2.21"),(61,"2.10","2.11"),(120,"2.20","2.21")]:
            self.capture(sec,b,a)
        self.now=T+122*S
        now=self.now
        class FixtureLedger(ProspectiveLedger):
            def __init__(self,path,**kwargs):
                super().__init__(path,provenance="synthetic",clock=lambda:now)
        with patch.object(market_learning_bridge,"ProspectiveLedger",FixtureLedger):
            for extra,expected in (([],False),(["--pattern-config",str(self.manifest)],True)):
                out=io.StringIO()
                with patch("sys.argv",args+extra),redirect_stdout(out):
                    market_learning_bridge.main()
                rows=[json.loads(l) for l in out.getvalue().splitlines()]
                self.assertEqual(any(r.get("component")=="pattern_learning" for r in rows),expected)
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_episodes").fetchone()[0],1)


if __name__=="__main__":
    unittest.main()
