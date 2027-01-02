import unittest
import sqlite3
from datetime import date, datetime
from research.fmp_historical import (observations, clues, choose, add, MINUTE,
    sessions, intraday_window, bounds, signals, replay, discover, context_keys, turning_points, open_db, load_records, coverage_report, reject_reason)
from midas_core.session_calendar import ET

class FMPHistoricalTest(unittest.TestCase):
    def test_calendar(self):
        self.assertEqual(len(sessions()),157)

    def test_peak_not_open(self):
        pc=MINUTE*10;co=MINUTE*20
        rows=[(pc-MINUTE,100,100,100,100,10),
              (pc,100,125,100,110,20),(co-MINUTE,110,110,105,105,10),
              (co,105,110,105,110,20)]
        prior,ext,crossing,peak=observations(rows,pc,co)
        self.assertEqual((prior,crossing,peak),(100,pc,125))

    def test_cross_symbol_and_day(self):
        state={}
        add(state,"hold:key",.1,True,"day1","A")
        add(state,"hold:key",.1,True,"day2","A")
        self.assertIsNone(choose(state,["key"],"hold"))
        add(state,"hold:key",.1,False,"day2","B")
        self.assertIsNotNone(choose(state,["key"],"hold"))

    def test_prefix_and_gaps(self):
        seq=[(i*MINUTE,100+i,100+i,100+i,100+i,10+i) for i in range(6)]
        self.assertEqual(clues(seq,4,100),clues(seq[:5],4,100))
        self.assertEqual(clues([seq[0],seq[2],seq[4]],2,100),[])

    def fixture(self):
        co,cc=bounds(date(2026,4,7))
        _,pc=bounds(date(2026,4,6))
        start=co-60*MINUTE
        seq=[(start+i*MINUTE,100+i,100+i,100+i,100+i,10) for i in range(50)]
        return seq,pc,co,cc

    def model(self,seq,positive_until):
        state={}
        def teach(key,value):
            for day,ident in (("day1","A"),("day2","B")):add(state,key,value,True,day,ident)
        for k in clues(seq,2,100):teach("entry:"+k,.01)
        # Specific position context determines whether to continue, not time.
        for i in range(3,len(seq)):
            for k in context_keys(seq,i,100,seq[3][1],seq[i][4]):
                if "position:" in k:teach("hold:"+k,.01 if i<positive_until else -.01)
        return state

    def test_no_overnight_or_after_close(self):
        co,cc=bounds(date(2026,4,7))
        def ns(day,h,m):
            return int(datetime(2026,4,day,h,m,tzinfo=ET).timestamp())*10**9
        self.assertFalse(intraday_window(ns(6,23,59),ns(7,0,5),co,cc))
        self.assertFalse(intraday_window(ns(7,15,59),ns(7,16,1),co,cc))
        self.assertTrue(intraday_window(ns(7,15,55),cc,co,cc))
        self.assertTrue(intraday_window(ns(7,4,0),ns(7,4,5),co,cc))

    def test_future_gap_does_not_remove_entry(self):
        seq,pc,co,cc=self.fixture()
        state=self.model(seq,20)
        short=replay(seq[:3],pc,co,cc,100,state,"new")
        full=replay(seq,pc,co,cc,100,state,"new")
        self.assertTrue(short and full)
        self.assertEqual(short[0]["signal_at_ns"],full[0]["signal_at_ns"])
        self.assertEqual(short[0]["status"],"unresolved_entry")
        self.assertEqual(replay(seq[:4],pc,co,cc,100,state,"new")[0]["status"],
                         "unresolved_exit")

    def test_conditional_exit_and_cutoff(self):
        seq,pc,co,cc=self.fixture()
        early=replay(seq,pc,co,cc,100,self.model(seq,3),"new")[0]
        late=replay(seq,pc,co,cc,100,self.model(seq,40),"new")[0]
        self.assertEqual(early["status"],"closed")
        self.assertEqual(late["status"],"closed")
        self.assertLess(early["exit_at_ns"],late["exit_at_ns"])
        self.assertTrue(intraday_window(late["entry_at_ns"],late["exit_at_ns"],co,cc))
        shift=cc-(seq[-1][0]+MINUTE)
        shifted=[(r[0]+shift,*r[1:]) for r in seq]
        close=replay(shifted,pc,co,cc,100,self.model(shifted,100),"new")[0]
        self.assertEqual(close["exit_at_ns"],cc)
        self.assertEqual(close["exit_reason"],"mandatory_regular_close")

    def test_discovery_records_variable_oracle_and_signed_controls(self):
        seq,pc,co,cc=self.fixture()
        delta={}
        windows=discover(seq,pc,co,cc,100,delta,True,"d","A")
        self.assertTrue(windows)
        self.assertTrue(all(intraday_window(w["entry_at_ns"],w["exit_at_ns"],co,cc)
                            for w in windows))
        self.assertTrue(any(k.startswith("hold:") for k in delta))

    def test_variable_turns_and_negative_controls(self):
        self.assertEqual(turning_points([1,2,3,2,1,2,2,3]),[2,2,4,4,7,7,7,7])
        seq,pc,co,cc=self.fixture()
        falling=[(r[0],200-i,200-i,200-i,200-i,r[5]) for i,r in enumerate(seq)]
        delta={}
        self.assertEqual(discover(falling,pc,co,cc,200,delta,False,"d","B"),[])
        self.assertTrue(any(k.startswith("entry:") and v["sum"]<0
                            for k,v in delta.items()))
        self.assertTrue(any(k.startswith("hold:") and v["sum"]<0
                            for k,v in delta.items()))

    def test_loader_quarantine_conflict_and_resume(self):
        db=open_db(":memory:")
        self.addCleanup(db.close)
        co,cc=bounds(date(2026,4,7))
        row=(1,1,co,100,110,90,105,10)
        bad=(1,2,co,100,110,90,105,0)
        valid=(1,3,co,100,110,90,105,10)
        conflict=(1,1,co,100,120,90,105,10)
        def broken():
            yield row
            yield bad
            raise RuntimeError("decoder interruption")
        with self.assertRaises(RuntimeError):
            load_records(db,"source","identity",broken(),batch_size=2)
        self.assertEqual(db.execute("SELECT ordinal,complete FROM load_cursor").fetchone(),(2,0))
        rows=[row,bad,valid,row,conflict,row]
        counts=load_records(db,"source","identity",rows,batch_size=2)
        self.assertEqual(counts["scanned"],6)
        self.assertEqual(counts["rejected"],1)
        self.assertEqual(counts["identical_duplicates"],1)
        self.assertEqual(counts["removed_prior"],1)
        self.assertEqual(counts["conflict_records"],2)
        self.assertEqual(db.execute("SELECT * FROM bars").fetchall(),[valid])
        report=coverage_report(db,[date(2026,4,7)])
        self.assertEqual(report["usable_rows"],1)
        self.assertEqual(report["quarantined_rows"],4)
        self.assertTrue(report["all_sources_processed"])
        self.assertFalse(report["coverage_verified"])
        self.assertEqual(report["sessions"][0]["core_rows"],1)
        self.assertEqual(load_records(db,"source","identity",[],2),counts)
        with self.assertRaises(ValueError):
            load_records(db,"source","changed",rows,2)

    def test_reject_storage_overflow_and_bad_range(self):
        row=(1,1,MINUTE,100,90,80,105,10)
        self.assertEqual(reject_reason(row),"high_below_open_or_close")
        self.assertEqual(reject_reason((*row[:7],2**64-1)),"integer_out_of_storage_range")

if __name__=="__main__":unittest.main()
