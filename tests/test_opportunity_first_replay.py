from datetime import date, datetime, timedelta, time
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from midas_core.trade_opportunity import CostEstimate
from midas_core.session_calendar import ET
from midas_core.collector_service import Store
from midas_core.webull_evidence import stamp
from research.opportunity_first_replay import (
    Point, NANO, rule_key, features, opportunity_windows, simulated, new_rule,
    learn_day, run_days, normalized_loader, points,
)
from research.opportunity_first_sources import stock_loader, option_loader, archive_day

COST=CostEstimate("synthetic",1,"0.01","0","0")
DAYS=("2026-12-21","2026-12-22","2026-12-23","2026-12-24")


def path(day,symbol="ABC",values=None):
    values=values or [2,1.9,1.8,1.9,2,2.2,2.3,2.4,2,1.8,1.9,2.2,2.3,2.1,2]
    begin=int(datetime.combine(date.fromisoformat(day),time(3),ET).timestamp())
    return dict(instrument=symbol,basis="stock_close_proxy",rows=[
        dict(at=begin+i*60,close=str(v),volume="10") for i,v in enumerate(values)])


class OpportunityTests(unittest.TestCase):
    def test_day_one_discovers_but_cannot_predict(self):
        a=learn_day(DAYS[0],[path(DAYS[0]),path(DAYS[0],"XYZ")],{},COST,{"fixture":True})
        self.assertGreater(a["discovery_window_count"],0)
        self.assertFalse(a["predictions"]);self.assertFalse(a["shadow_outcomes"])
        self.assertTrue(a["new_rules"]);self.assertFalse(a["actual_fills"])
        self.assertFalse(a["order_authorized"])
        for r in a["learned_state"].values():
            self.assertEqual(r["evaluated"],0)
        b=learn_day(DAYS[1],[path(DAYS[1]),path(DAYS[1],"XYZ")],a["learned_state"],COST,{})
        self.assertTrue(b["recognized_rules"])
        self.assertTrue(b["shadow_outcomes"])
        self.assertFalse(b["predictions"]) # same-day discoveries can't promote
        c=learn_day(DAYS[2],[path(DAYS[2]),path(DAYS[2],"XYZ")],b["learned_state"],COST,{})
        self.assertTrue(c["predictions"])
        self.assertTrue(c["knowledge_changes"])
        self.assertTrue(any(x["before"] is not None and x["before"]!=x["after"] for x in c["knowledge_changes"]))
        self.assertTrue(c["owner_summary"])
        for p in c["predictions"]:
            self.assertLess(p["predicted_at"],p["entry_expected_at"])
            self.assertIsNotNone(p["prior_profit_confidence"])
            self.assertGreaterEqual(p["prior_repeat_days"],2)

    def test_future_changes_do_not_change_earlier_predictions(self):
        a=learn_day(DAYS[0],[path(DAYS[0]),path(DAYS[0],"XYZ")],{},COST,{})
        b=learn_day(DAYS[1],[path(DAYS[1]),path(DAYS[1],"XYZ")],a["learned_state"],COST,{})
        p=path(DAYS[2]);q=path(DAYS[2])
        for row in q["rows"][10:]: row["close"]="0.7"
        a=learn_day(DAYS[2],[p],b["learned_state"],COST,{})
        c=learn_day(DAYS[2],[q],b["learned_state"],COST,{})
        fields=("rule","predicted_at","entry_expected_at","confirmation_at","prior_profit_confidence")
        self.assertTrue(a["predictions"]);self.assertTrue(c["predictions"])
        self.assertEqual([a["predictions"][0][f] for f in fields],
                         [c["predictions"][0][f] for f in fields])

    def test_delayed_confirmation_and_modeled_fill(self):
        day=DAYS[2];p=path(day,values=[1,1.1,1.2,1.3,1.4,1.3,1.3,1.5,1.7,1.7,1.7])
        rr=points(p["rows"],p["basis"]);f=features(rr)
        key=rule_key(p["basis"],"stock",5,"1:U","1:D","1:U")
        r=new_rule();r.update(discovered=2,discovery_days=list(DAYS[:2]),symbols=["ABC","XYZ"],
            hold_hist={"3":2},evaluated=2,wins=2,net_nano=2*NANO)
        idx={"1:U":(key,r,5,"1:D","1:U",3)}
        result=simulated(rr,f,idx,p["basis"],"ABC",rr[0].at,rr[-1].at,1,10_000_000)
        self.assertEqual(result[0]["status"],"closed")
        self.assertLess(result[0]["predicted_at"],result[0]["confirmation_seen_at"])
        self.assertLess(result[0]["confirmation_seen_at"],result[0]["entry_at"])
        self.assertEqual(result[0]["net_nano"],390_000_000)
        p["rows"][5]["close"]="1.5"
        rr=points(p["rows"],p["basis"])
        result=simulated(rr,features(rr),idx,p["basis"],"ABC",rr[0].at,rr[-1].at,1,10_000_000)
        self.assertEqual(result[0]["status"],"confirmation_absent")
        self.assertNotIn("entry_at",result[0])

    def test_loss_and_unresolved_retained(self):
        p=path(DAYS[2],values=[1,1.1,1.2,0.9,0.8,0.7,0.6])
        rr=points(p["rows"],p["basis"]);key=rule_key(p["basis"],"stock",1,"1:U","1:U","1:D")
        r=new_rule();r.update(discovery_days=list(DAYS[:2]),symbols=["ABC","XYZ"],hold_hist={"2":1},
                              evaluated=1,wins=1,net_nano=NANO)
        idx={"1:U":(key,r,1,"1:U","1:D",2)}
        got=simulated(rr,features(rr),idx,p["basis"],"ABC",rr[0].at,rr[-1].at,1,0)
        self.assertEqual(got[0]["status"],"closed")
        self.assertLess(got[0]["net_nano"],0)
        rr=rr[:3]+rr[4:]
        got=simulated(rr,features(rr),idx,p["basis"],"ABC",rr[0].at,rr[-1].at,1,0)
        self.assertEqual(got[0]["status"],"unresolved_while_open")

    def test_gap_and_no_trade_break_features(self):
        p=path(DAYS[0]);p["rows"][4]["volume"]="0";rr=points(p["rows"],p["basis"])
        self.assertEqual(features(rr)[4:6],[(),()])
        self.assertTrue(all(not a<=4<=b for a,b in opportunity_windows(rr,rr[0].at)))

    def test_options_exact_contract_and_separate_price_basis(self):
        basis="option_interval_quote";d=date.fromisoformat(DAYS[0])
        at=int(datetime.combine(d,time(9,30),ET).timestamp())
        rr=[Point(at+i*60, int(v*NANO),int(v*NANO)+10_000_000) for i,v in enumerate([.4,.3,.2,.4,.6,.5])]
        p=dict(instrument="SPY   261221C00700000",right="C",basis=basis,points=rr)
        a=learn_day(DAYS[0],[p],{},COST,{})
        self.assertTrue(a["discovery_windows"])
        self.assertTrue(all(json.loads(k)[0]==basis for k in a["learned_state"]))
        with self.assertRaises(ValueError):learn_day(DAYS[1],[p],{},COST,{})

    def test_checkpoint_saves_each_day_and_resumes_without_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);seen=[]
            def load(day):
                seen.append(day)
                return [path(day),path(day,"XYZ")],{"fixture":day}
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run_days(DAYS[:2],load,root,COST,config={"kind":"stock"}),DAYS[1])
                self.assertEqual(run_days(DAYS[:3],load,root,COST,config={"kind":"stock"}),DAYS[2])
            self.assertEqual(seen,list(DAYS[:3]))
            self.assertTrue((root/(DAYS[0]+".json")).exists())
            with self.assertRaises(ValueError):
                run_days(DAYS,load,root,COST,config={"kind":"option"})

    def test_option_adapter_reuses_existing_decoder(self):
        from types import ModuleType,SimpleNamespace
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/"day";d.mkdir()
            (d/"metadata.json").write_text(json.dumps({"query":{"dataset":"OPRA.PILLAR",
                    "schema":"cbbo-1m","start":"2026-12-21T00:00:00Z"}}))
            module=ModuleType("research.learn_option_quotes")
            at=int(datetime.combine(date.fromisoformat(DAYS[0]),time(9,31),ET).timestamp())
            module.read_day=lambda path:(date.fromisoformat(DAYS[0]),
                {"SPY   261221C00700000":[SimpleNamespace(at=at*NANO,bid=100_000_000,ask=110_000_000)]},
                {},"sha256:fixture")
            with patch.dict(sys.modules,{"research.learn_option_quotes":module}):
                dates,load=option_loader(root)
                paths,source=load(dates[0])
            self.assertEqual(paths[0]["right"],"C")
            self.assertEqual(paths[0]["points"][0].bid,100_000_000)
            self.assertEqual(source["source_sha256"],"sha256:fixture")

    def test_integer_archive_metadata_and_iso_dates(self):
        from datetime import timezone
        instant=datetime(2026,12,21,13,30,tzinfo=timezone.utc)
        ns=int(instant.timestamp())*NANO+123
        self.assertEqual(archive_day(ns),DAYS[0])
        self.assertEqual(archive_day(instant.isoformat()),DAYS[0])
        self.assertEqual(archive_day(DAYS[0]),DAYS[0])
        for bad in (True,int(instant.timestamp()),int(instant.timestamp())*1000,"2026-12-21T13:30:00",None):
            with self.assertRaises(ValueError):archive_day(bad)
        from types import ModuleType,SimpleNamespace
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"day";folder.mkdir()
            (folder/"metadata.json").write_text(json.dumps({"query":{"dataset":"OPRA.PILLAR","schema":"cbbo-1m","start":ns}}))
            module=ModuleType("research.learn_option_quotes")
            at=int(datetime.combine(date.fromisoformat(DAYS[0]),time(9,31),ET).timestamp())
            module.read_day=lambda p:(date.fromisoformat(DAYS[0]),{"SPY   261221C00700000":[SimpleNamespace(at=at*NANO,bid=100_000_000,ask=110_000_000)]},{},"sha256:fixture")
            with patch.dict(sys.modules,{"research.learn_option_quotes":module}):
                dates,load=option_loader(root)
                self.assertEqual(dates,[DAYS[0]])
                paths,source=load(dates[0])
                self.assertEqual(paths[0]["points"][0].bid,100_000_000)
                module.read_day=lambda p:(date.fromisoformat(DAYS[0]),{},{}, "sha256:empty")
                _,empty=option_loader(root)
                with self.assertRaises(ValueError):empty(DAYS[0])

    def test_gross_only_learning_and_checkpoint_are_separate(self):
        state={}
        for day in DAYS[:3]:
            result=learn_day(day,[path(day),path(day,"XYZ")],state,None,{"fixture":True})
            state=result["learned_state"]
            self.assertEqual(result["status"],"gross_only_replayed")
            self.assertIsNone(result["modeled_prediction_net_nano"])
            self.assertIsNone(result["owner_summary"]["modeled_profit_or_loss_usd"])
            self.assertIsNone(result["prediction_wins"])
            self.assertFalse(result["order_authorized"])
            self.assertTrue(all(r["net_nano"] is None and r["wins"] is None for r in state.values()))
            self.assertTrue(all(w["net_nano"] is None for w in result["discovery_windows"]))
        self.assertTrue(result["predictions"])
        self.assertTrue(result["next_watch"])
        for p in result["predictions"]:
            self.assertEqual(p["kind"],"gross_prediction")
            self.assertIsNone(p["prior_profit_confidence"])
            self.assertIsNone(p["prior_expected_net_nano"])
            self.assertIsNotNone(p["prior_gross_positive_frequency"])
            if p["status"]=="closed":self.assertIsNone(p["net_nano"])
        with self.assertRaises(ValueError):learn_day(DAYS[3],[path(DAYS[3])],state,COST,{})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);seen=[]
            def load(day):
                seen.append(day)
                return [path(day),path(day,"XYZ")],{"fixture":True}
            with contextlib.redirect_stdout(io.StringIO()):
                run_days(DAYS[:2],load,root,None,config={"kind":"stock"})
                run_days(DAYS[:3],load,root,None,config={"kind":"stock"})
            self.assertEqual(seen,list(DAYS[:3]))
            saved=json.loads((root/(DAYS[2]+".json")).read_text())
            self.assertIsNone(saved["costs"])
            with self.assertRaises(ValueError):run_days(DAYS,load,root,COST,config={"kind":"stock"})

    def test_stock_adapter_uses_existing_db_and_dated_float(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dbpath=root/"collector.sqlite3";s=Store(dbpath)
            self.addCleanup(s.close)
            d=date.fromisoformat(DAYS[1]);at=datetime.combine(d,time(3),ET)
            event=at-timedelta(minutes=1)
            payload=dict(time=stamp(event),open="3",high="3",low="3",close="3",volume="20",trading_sessions="OVN")
            s.history("US_STOCK",dict(symbol="ABC",delay_minutes=0,result=[payload]),at+timedelta(minutes=1))
            candidate=dict(symbol="ABC",price="3",previous_close="2",public_float="500000",
                       previous_close_date=DAYS[0],price_at=stamp(at),public_float_asof=stamp(at))
            for key in ("price","previous_close","public_float"):
                candidate[key+"_source"]="synthetic";candidate[key+"_available_at"]=stamp(at)
            manifest=root/"cohort.json"
            manifest.write_text(json.dumps({"source":"fixture","by_date":{DAYS[1]:[candidate]}}))
            dates,load=stock_loader(dbpath,manifest);paths,source=load(dates[0])
            self.assertEqual(source["qualified_symbols"],1)
            self.assertEqual(paths[0]["rows"][0]["at"],at.astimezone(ET).astimezone(__import__('datetime').timezone.utc).isoformat())
            self.assertEqual(paths[0]["rows"][0]["close"],"3")

if __name__=="__main__":unittest.main()
