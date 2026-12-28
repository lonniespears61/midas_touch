"""One existing holding experiment across adjacent verified stock sessions."""
from datetime import date,timedelta
from decimal import Decimal
import json
from pathlib import Path
import unittest

from midas_core.initial_decisions import decide_from_forecasts
from midas_core.pattern_learning_service import PatternLearningService,load_plans,VERSION
from midas_core.prospective_outcome_ledger import _iso
from midas_core.session_calendar import session_hours
from midas_core.pythagoras import utc
import test_pattern_learning_cycle as fixtures

T,S,E=fixtures.T,fixtures.S,fixtures.E
THU=tuple(map(utc,session_hours(date(2026,12,24))))
MON=tuple(map(utc,session_hours(date(2026,12,28))))
TUE=tuple(map(utc,session_hours(date(2026,12,29))))
POLICY=dict(scope="fixture-verified-regular-hold",carry_per_session="1.25",max_sessions=3)


class CrossSessionHoldingTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.CycleTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.path=Path(self.f.temp.name)/"multiday.json"
        self.plans=[self.plan(THU[1]-180*S,THU[1]),self.plan(*MON),self.plan(*TUE)]
        self.write()
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.path)

    def plan(self,start,end):
        return dict(instrument=dict(category=E.category,symbol=E.symbol,security_id=E.security_id),
                    provider_instrument_id="1001",valid_from=_iso(T),verified_at=_iso(T),
                    verification_id="fixture-proof",size_unit="shares",session_kind="regular",
                    start=_iso(start),exit_cutoff=_iso(end),
                    patterns=[dict(hold_condition="U",exit="D",incremental_cost=".50")],
                    costs=dict(version="fixture",quantity=100,fees="1",slippage=".5",allocated_operating=".5"),
                    max_gap_seconds=300,window_sessions=5,min_support=1,continuation=dict(POLICY))

    def write(self,plans=None):
        self.path.write_text(json.dumps(dict(version=VERSION,mode="observation_only",
                             plans=self.plans if plans is None else plans)),encoding="utf-8")

    def tick(self,at,**kw):
        self.f.now=at
        return self.service.tick(**kw)

    def quote(self,at,bid,**kw):
        self.f.capture(int((at-T).total_seconds()),bid,**kw)

    def report(self):
        from midas_core.pattern_profit_learning import PatternProfitLearning
        return PatternProfitLearning(self.f.ledger).report(self.ident)

    def start_and_close(self):
        end=THU[1]
        self.quote(end-180*S,"2.10")
        self.quote(end-120*S,"2.20")
        r=self.tick(end-118*S)
        self.assertEqual(r["streams"][0]["forecast_statuses"]["holding_issued"],1)
        self.ident=self.f.episodes()[0]
        self.quote(end-60*S,"2.30")
        self.tick(end-58*S)
        return self.tick(end)

    def train(self):
        r=self.start_and_close()
        self.assertEqual(r["streams"][0]["carried_at_end"],1)
        self.assertEqual(self.report()["status"],"open")
        self.assertEqual(self.report()["episode"]["sessions_elapsed"],0)
        # A restart preserves the same forecast and episode.
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.path)
        opening=MON[0]
        self.quote(opening,"2.10")  # gap down is NOT an intraday D
        self.tick(opening+2*S)
        after=self.report()
        self.assertEqual(after["status"],"open")
        self.assertEqual(after["episode"]["sessions_elapsed"],1)
        self.assertEqual(after["episode"]["progress"],"")
        self.assertEqual(after["episode"]["session_transitions"][0]["opening"]["event_at"],_iso(opening))
        self.quote(opening+60*S,"2.60")
        self.tick(opening+62*S)
        self.quote(opening+120*S,"2.50")
        self.tick(opening+122*S)
        r=self.report()
        self.assertEqual(r["status"],"resolved")
        self.assertEqual(len(self.f.episodes()),1)
        first=next(x for x in r["forecasts"] if x["forecast"]["profile"]["sessions_elapsed"]==0
                   and x["forecast"]["profile"]["exit_progress"]=="")
        next_open=next(x for x in r["forecasts"] if x["forecast"]["profile"]["sessions_elapsed"]==1
                       and x["forecast"]["profile"]["exit_progress"]=="")
        self.assertEqual(Decimal(first["grade"]["incremental_net"]),Decimal("28.25"))
        self.assertEqual(Decimal(next_open["grade"]["incremental_net"]),Decimal("39.50"))
        self.assertEqual(first["grade"]["holding_sessions"],1)
        self.assertEqual(next_open["grade"]["holding_sessions"],0)
        self.assertEqual(first["grade"]["holding_seconds"],(opening+120*S-(THU[1]-120*S)).total_seconds())
        self.assertFalse(first["grade"]["actual_fills"])
        return first["forecast"]["profile"]

    def test_same_episode_crosses_holiday_and_weekend_and_drives_authorized_hold(self):
        profile=self.train()
        self.assertEqual(profile["holding_scope"],"multi_session")
        opening=TUE[0]
        self.quote(opening,"2.10")
        self.tick(opening+2*S)
        self.quote(opening+60*S,"2.20")
        def context(q,now):
            rule=dict(rule_id="fixture-supported-multiday",evidence_id="fixture-development",
                      trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                      frozen_at=_iso(MON[0]+125*S),profile=profile)
            return dict(trade_type="buy_hold",rule=rule,trade_state=None,
                        overnight_authorization_id="fixture-existing-permission",
                        position=dict(paper_only=True,provenance="synthetic",instrument=E.instrument,
                         review_id="fixture-held",coverage_verified=True,observed_at=_iso(now),
                         quantity=100,available_quantity=100,hold_profile=profile,
                         hold_profile_evidence_id="fixture-matched"))
        result=self.tick(opening+62*S,decision_context=context)
        decision=result["streams"][-1]["decisions"][0]["decision"]
        self.assertEqual(decision["action"],"HOLD",decision)
        self.assertEqual(Decimal(decision["expected_incremental_net"]),Decimal("28.25"))
        self.assertIsNone(decision["expected_net"])
        self.assertIsNone(decision["exit_cutoff"])
        self.assertFalse(decision["order_authorized"])
        cycle=next(c for c in self.service.cycles.values() if c.start==opening)
        report=cycle.book.report(self.f.episodes()[-1])
        forecast=report["forecasts"][0]["forecast"]
        q=cycle._restore(forecast["reference"])
        ctx=context(q,self.f.now)
        del ctx["overnight_authorization_id"]
        denied=decide_from_forecasts(q,[forecast],as_of=self.f.now,provenance="synthetic",
                   scope_id="fixture-proof",costs=cycle.costs,max_gap=cycle.max_gap,
                   exit_cutoff=cycle.exit_cutoff,context=ctx)["decision"]
        self.assertEqual(denied["action"],"NO TRADE")
        self.assertEqual(denied["reason"],"multi_session_authorization_required")

    def test_missing_opening_edge_is_unresolved_not_a_fabricated_exit(self):
        self.start_and_close()
        self.quote(MON[0]+600*S,"2.50")
        self.tick(MON[0]+602*S)
        r=self.report()
        self.assertEqual(r["status"],"unresolved")
        self.assertEqual(r["episode"]["terminal"]["reason"],"unverified_session_continuation")
        self.assertTrue(all(x["grade"]["net"] is None for x in r["forecasts"]))

    def test_missing_next_plan_does_not_bridge_trading_session(self):
        self.write([self.plans[0],self.plans[2]])
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.path)
        r=self.start_and_close()
        self.assertEqual(r["streams"][0]["carried_at_end"],0)
        self.assertEqual(self.report()["status"],"unresolved")

    def test_pending_continuation_requires_next_plan_on_restart(self):
        self.start_and_close()
        self.write([self.plans[2]])
        with self.assertRaisesRegex(ValueError,"Pending stock continuation"):
            PatternLearningService(self.f.ledger,self.f.source,self.path)

    def test_incompatible_carry_model_does_not_link(self):
        self.plans[1]["continuation"]["carry_per_session"]="2"
        self.write()
        first=next(iter(load_plans(self.path).values()))[1]
        self.assertNotIn("next_market",first)

    def test_bounded_horizon_is_not_a_fabricated_sale(self):
        for p in self.plans:
            p["continuation"]["max_sessions"]=2
        self.write()
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.path)
        self.start_and_close()
        self.quote(MON[0],"2.30")
        self.tick(MON[0]+2*S)
        # Missing intervening regular-session evidence is not a valid hold
        # path even if a final edge quote exists.
        self.quote(MON[1]-60*S,"2.40")
        self.tick(MON[1]-58*S)
        self.tick(MON[1])
        self.assertEqual(self.report()["status"],"unresolved")
        self.assertIsNone(self.report()["episode"]["terminal"]["net"])
