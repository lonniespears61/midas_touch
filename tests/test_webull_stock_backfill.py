import contextlib
from datetime import date, datetime, time, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from midas_core.collector_service import Store
from midas_core.session_calendar import ET
from research.webull_stock_backfill import (
    capture_batch, execute, jobs, load_plan, main, ms, report, trading_days, windows,
)

NOW = datetime(2026, 12, 30, 23, tzinfo=timezone.utc)
DAY = date(2026, 12, 28)


def bar(at, **overrides):
    return dict(time=ms(at),open="2",high="2.2",low="1.9",close="2.1",
                volume="50",trading_sessions="OVN",**overrides)


class FakeProvider:
    def __init__(self, response, fail_at=None):
        self.calls=[]
        self.response=response
        self.fail_at=fail_at
        self.market=SimpleNamespace(get_batch_history_bar=self.history)

    def call(self,label,method,*args,**kwargs):
        return method(*args,**kwargs)

    def history(self,symbols,category,timespan,**kwargs):
        self.calls.append((symbols,category,timespan,kwargs))
        if self.fail_at==len(self.calls):
            raise RuntimeError("simulated interruption")
        return self.response(symbols,kwargs)


def good(symbols,kwargs):
    t=datetime.fromtimestamp(kwargs["start_time"]/1000,timezone.utc)
    return {"result":[dict(symbol=s,delay_minutes=0,result=[bar(t)]) for s in symbols]}


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dbpath=Path(self.tmp.name)/"db.sqlite"
        self.store=Store(self.dbpath)
        self.addCleanup(self.store.close)
        self.plan=Path(self.tmp.name)/"universe.json"
        self.plan.write_text(json.dumps({"source":"synthetic fixture","symbols":["ABC","XYZ"]}))
        self.digest,self.universe=load_plan(self.plan,(DAY,))

    def test_monday_holiday_and_early_close(self):
        self.assertEqual(trading_days(DAY,2),(date(2026,12,24),DAY))
        prior,current=windows(DAY)
        self.assertEqual(prior.start,datetime(2026,12,24,12,59,tzinfo=ET))
        self.assertEqual(current.start,datetime(2026,12,27,20,tzinfo=ET))
        self.assertEqual(current.end,datetime(2026,12,28,16,tzinfo=ET))
        self.assertTrue(current.start<datetime(2026,12,28,3,tzinfo=ET)<current.end)
        self.assertEqual(windows(date(2026,12,24))[1].end.hour,13)

    def test_date_window_and_resume_to_existing_store(self):
        p=FakeProvider(good)
        self.assertEqual(execute(self.store,p,self.digest,self.universe,1,clock=lambda:NOW),1)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM market_bars").fetchone()[0],2)
        kwargs=p.calls[0][3]
        self.assertEqual(kwargs["trading_sessions"],["PRE","RTH","ATH","OVN"])
        self.assertEqual(kwargs["start_time"],ms(windows(DAY)[0].start))
        self.assertEqual(kwargs["end_time"],ms(windows(DAY)[0].end)-1)
        self.assertEqual(execute(self.store,p,self.digest,self.universe,1,clock=lambda:NOW),1)
        self.assertEqual(execute(self.store,p,self.digest,self.universe,1,clock=lambda:NOW),0)
        self.assertEqual(len(p.calls),2)
        day=report(self.store,self.digest,self.universe)["days"][DAY.isoformat()]
        self.assertEqual(day["unique_canonical_bars"],4)
        self.assertEqual(day["symbols_with_canonical_bars"],2)
        self.assertEqual(day["pending_batches"],0)
        self.assertFalse(day["coverage_verified"])

    def test_provider_failure_preserves_completed_checkpoint(self):
        p=FakeProvider(good,fail_at=2)
        with self.assertRaises(RuntimeError):
            execute(self.store,p,self.digest,self.universe,2,clock=lambda:NOW)
        self.assertEqual(len(p.calls),2)
        p2=FakeProvider(good)
        self.assertEqual(execute(self.store,p2,self.digest,self.universe,2,clock=lambda:NOW),1)
        self.assertEqual(p2.calls[0][3]["start_time"],ms(windows(DAY)[1].start))

    def test_missing_or_invalid_is_not_zero_or_imputed(self):
        w=windows(DAY)[1]
        p=FakeProvider(lambda s,k:[dict(symbol="ABC",delay_minutes=0,
                                  result=[bar(w.start),bar(w.start)])])
        r=capture_batch(self.store,p,w,["ABC","XYZ"],clock=lambda:NOW)
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["missing_symbols"],1)
        self.assertEqual(r["invalid_symbols"],1)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM market_bars").fetchone()[0],0)

    def test_outside_interval_rejected_without_bar_write(self):
        w=windows(DAY)[1]
        p=FakeProvider(lambda s,k:[dict(symbol="ABC",delay_minutes=0,result=[bar(w.end)])])
        r=capture_batch(self.store,p,w,["ABC"],clock=lambda:NOW)
        self.assertEqual(r["invalid_symbols"],1)
        self.assertEqual(r["bars"],0)

    def test_missing_date_and_duplicate_or_unsafe_symbol_rejected(self):
        for raw in ({"source":"x","by_date":{}},
                    {"source":"x","symbols":["ABC","ABC"]},
                    {"source":"x","symbols":["abc"]}):
            self.plan.write_text(json.dumps(raw))
            with self.assertRaises(ValueError):
                load_plan(self.plan,(DAY,))

    def test_max_batch_and_20_symbol_limit(self):
        self.plan.write_text(json.dumps({"source":"fixture","symbols":["S"+str(i) for i in range(41)]}))
        digest,universe=load_plan(self.plan,(DAY,))
        self.assertEqual([len(b) for _,_,b in jobs(universe)],[20,20,1,20,20,1])
        p=FakeProvider(good)
        with self.assertRaises(ValueError):
            execute(self.store,p,digest,universe,5,clock=lambda:NOW)
        self.assertFalse(p.calls)

    def test_cli_dry_run_no_network_or_mutation(self):
        args=["--database",str(self.dbpath),"--universe",str(self.plan),
              "--end-date",DAY.isoformat(),"--days","1"]
        out=io.StringIO()
        with patch("research.webull_stock_backfill.utcnow",return_value=NOW), \
             patch("research.webull_stock_backfill.Provider",side_effect=AssertionError("network")), \
             patch("research.webull_stock_backfill.Store",side_effect=AssertionError("writer")), \
             contextlib.redirect_stdout(out):
            self.assertEqual(main(args),0)
        self.assertEqual(json.loads(out.getvalue())["status"],"plan_only")

    def test_real_sdk_builds_bounded_overnight_request_offline(self):
        try:
            from webull.data.quotes.market_data import MarketData
        except ImportError:
            self.skipTest("Webull SDK not installed")
        w=windows(DAY)[1]
        observed=[]
        class Transport:
            def get_response(self,request):
                observed.append((request.get_method(),request.get_action_name(),request.get_body_params()))
                return good(["ABC"],request.get_body_params())
        provider=SimpleNamespace(market=MarketData(Transport()),call=lambda label,method,*a,**k:method(*a,**k))
        result=capture_batch(self.store,provider,w,["ABC"],clock=lambda:NOW)
        self.assertEqual(result["bars"],1)
        method,action,body=observed[0]
        self.assertEqual(method.upper(),"POST")
        self.assertIn("stocks/bars/list",action)
        self.assertEqual(body["symbols"],["ABC"])
        self.assertEqual(body["trading_sessions"],"PRE,RTH,ATH,OVN")
        self.assertEqual(body["start_time"],ms(w.start))
        self.assertEqual(body["end_time"],ms(w.end)-1)
        self.assertEqual(body["count"],"1200")

    def test_cli_report_only_never_constructs_writer_or_provider(self):
        execute(self.store,FakeProvider(good),self.digest,self.universe,1,clock=lambda:NOW)
        out=io.StringIO()
        with patch("research.webull_stock_backfill.utcnow",return_value=NOW), \
             patch("research.webull_stock_backfill.Provider",side_effect=AssertionError("network")), \
             patch("research.webull_stock_backfill.Store",side_effect=AssertionError("writer")), \
             contextlib.redirect_stdout(out):
            self.assertEqual(main(["--database",str(self.dbpath),"--universe",str(self.plan),
                                   "--end-date",DAY.isoformat(),"--days","1","--report-only"]),0)
        self.assertEqual(json.loads(out.getvalue())["days"][DAY.isoformat()]["attempted_batches"],1)

    def test_cli_pause_does_not_create_provider(self):
        self.store.put("paused",True)
        out=io.StringIO()
        with patch("research.webull_stock_backfill.utcnow",return_value=NOW), \
             patch("research.webull_stock_backfill.Provider",side_effect=AssertionError("network")), \
             contextlib.redirect_stdout(out):
            self.assertEqual(main(["--database",str(self.dbpath),"--universe",str(self.plan),
                                   "--end-date",DAY.isoformat(),"--days","1","--execute"]),2)
        self.assertEqual(json.loads(out.getvalue())["status"],"backfill_stopped")


if __name__=="__main__":
    unittest.main()
