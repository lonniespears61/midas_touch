from contextlib import closing
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest

from midas_core.trade_opportunity import EquityInstrument,OptionContract,VerifiedQuote,CostEstimate
from midas_core.trade_opportunity_bridge import SnapshotScope,FEED
from midas_core.trade_pattern_research import Pattern,directional_grid,research,research_captured
from midas_core.prospective_outcome_ledger import _iso

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)
E=EquityInstrument("ABCD","US_STOCK","listing-1")
C=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)
P=Pattern("DU","D")


def quote(seconds,bid,ask=None,*,instrument=E,bid_size=500,ask_size=500):
    t=T+seconds*S
    return VerifiedQuote(instrument,FEED,f"q{seconds}",t,t+S,str(bid),
                         str(Decimal(str(bid))+Decimal(".01")) if ask is None else str(ask),
                         bid_size,ask_size,0,"synthetic")


def sample(instrument=E):
    return [quote(s,b,instrument=instrument) for s,b in
            [(0,"2.20"),(61,"2.10"),(180,"2.20"),(241,"2.40"),
             (500,"2.35"),(560,"2.60"),(601,"2.55")]]


class PatternResearchTests(unittest.TestCase):
    def run_research(self,rows,**changes):
        args=dict(patterns=[P],costs=CostEstimate("test",100,"1",".5",".5"),
                  max_gap=timedelta(minutes=5),start=T,end=T+700*S,exit_cutoff=T+900*S)
        args.update(changes)
        return research(rows,**args)

    def test_first_causal_exit_not_future_best_price(self):
        result=self.run_research(sample())
        row=result["results"][0]
        self.assertEqual(row["completed"],1)
        self.assertIsNone(row["unresolved"])
        episode=row["episodes"][0]
        self.assertEqual(episode["entry"]["evidence_id"],"q180")
        self.assertEqual(episode["exit"]["evidence_id"],"q500")
        self.assertEqual(episode["receipt_holding_seconds"],320)
        self.assertEqual(Decimal(episode["estimated_net"]),12)
        self.assertEqual(Decimal(row["complete_sample_average_net"]),12)
        self.assertEqual(row["holding_seconds"]["median"],320)
        self.assertFalse(result["actual_fills"])
        self.assertFalse(result["order_authorized"])
        self.assertFalse(result["method_selected"])
        self.assertFalse(result["retrospective_forecasts"])
        self.assertEqual(result["provenance"],"historical_quote_research")

    def test_same_pattern_option_contract_multiplier(self):
        result=self.run_research(sample(C),costs=CostEstimate("test",1,"1",".5",".5"))
        self.assertEqual(result["instrument_type"],"option")
        self.assertEqual(Decimal(result["results"][0]["observed_closed_net"]),12)

    def test_gap_while_open_leaves_unknown_not_fabricated_close(self):
        result=self.run_research(sample(),max_gap=timedelta(minutes=2))
        row=result["results"][0]
        self.assertEqual(row["completed"],0)
        self.assertEqual(row["unresolved"]["reason"],"gap_while_open")
        self.assertIsNone(row["complete_sample_average_net"])

    def test_first_illiquid_exit_does_not_choose_later_exit(self):
        rows=sample()
        rows[4]=quote(500,"2.35",bid_size=1)
        row=self.run_research(rows)["results"][0]
        self.assertEqual(row["unresolved"]["reason"],"insufficient_exit_size")
        self.assertEqual(row["completed"],0)

    def test_observation_end_is_not_an_assumed_exit(self):
        row=self.run_research(sample()[:4],end=T+300*S)["results"][0]
        self.assertEqual(row["unresolved"]["reason"],"no_observed_exit_before_window_end")
        self.assertIsNone(row["closed_only_average_net"])

    def test_unresolved_after_closed_episode_suppresses_full_expectancy(self):
        rows=sample()[:5]+[quote(550,"2.20"),quote(600,"2.25")]
        row=self.run_research(rows)["results"][0]
        self.assertEqual(row["completed"],1)
        self.assertEqual(row["modeled_entries"],2)
        self.assertIsNotNone(row["closed_only_average_net"])
        self.assertIsNone(row["complete_sample_average_net"])

    def test_different_patterns_different_holding_times_no_forced_duration(self):
        rows=sample()[:5]+[quote(560,"2.30"),quote(601,"2.55")]
        result=self.run_research(rows,patterns=[P,Pattern("DU","DD")])
        a,b=result["results"]
        self.assertEqual(a["episodes"][0]["exit"]["evidence_id"],"q500")
        self.assertEqual(b["episodes"][0]["exit"]["evidence_id"],"q560")
        self.assertNotEqual(a["holding_seconds"],b["holding_seconds"])
        grid=directional_grid()
        self.assertEqual(len(grid),36)
        self.assertEqual(len(set(grid)),36)
        self.assertIn(P,grid)

    def test_reject_cross_asset_duplicate_future_or_invalid_boundaries(self):
        rows=sample()
        for bad in (rows+[quote(610,"2.55",instrument=C)],
                    rows+[rows[-1]],rows+[quote(701,"2.55")]):
            with self.assertRaises(ValueError):
                self.run_research(bad)
        with self.assertRaises(ValueError):
            self.run_research(rows,exit_cutoff=T+500*S)
        with self.assertRaises(ValueError):
            self.run_research(rows,patterns=[P,P])
        with self.assertRaises(ValueError):
            Pattern("D?","U")

    def test_captured_reader_excludes_later_receipts_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"capture.sqlite3"
            with closing(sqlite3.connect(path)) as db,db:
                db.execute("CREATE TABLE captures(received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT)")
                db.execute("CREATE INDEX captures_market_cursor ON captures(category,symbol,kind,received)")
                for q in sample()+[quote(800,"9.99")]:
                    receipt=_iso(q.available_at)
                    data=dict(symbol=E.symbol,provider=FEED,received_at=receipt,
                              session="regular",instrument_id=1001,quote_time=int(q.event_at.timestamp()*1000),
                              delay_minutes=0,bid=str(q.bid),ask=str(q.ask),
                              bid_size=q.bid_size,ask_size=q.ask_size,currency="USD")
                    db.execute("INSERT INTO captures VALUES (?,?,?,?,?,?)",
                               (receipt,E.category,E.symbol,"snapshot","received_unverified",json.dumps(data)))
            scope=SnapshotScope(E,"1001",T,T,"fixture","shares")
            before=path.read_bytes()
            result=research_captured(path,scope,patterns=[P],
                        costs=CostEstimate("test",100,"1",".5",".5"),
                        max_gap=timedelta(minutes=5),start=T,end=T+700*S,
                        exit_cutoff=T+900*S,clock=lambda:T+1000*S)
            self.assertEqual(result["coverage"]["rows"],7)
            self.assertEqual(result["research"]["quotes"],7)
            self.assertEqual(result["research"]["input_provenance"],"synthetic")
            self.assertEqual(Decimal(result["research"]["results"][0]["observed_closed_net"]),12)
            self.assertEqual(path.read_bytes(),before)


if __name__=="__main__":
    unittest.main()
