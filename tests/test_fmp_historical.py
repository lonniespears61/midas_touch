import unittest
from datetime import date, datetime
from midas_core.session_calendar import ET
from research.fmp_historical import observations, clues, choose, add, MINUTE, sessions, samples, intraday_window, bounds, signals, outcome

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
        add(state,"5:key",.1,True,"day1","A")
        add(state,"5:key",.1,True,"day2","A")
        self.assertIsNone(choose(state,["key"],5))
        add(state,"5:key",.1,False,"day2","B")
        self.assertIsNotNone(choose(state,["key"],5))

    def test_prefix_and_gaps(self):
        seq=[(i*MINUTE,100+i,100+i,100+i,100+i,10+i) for i in range(6)]
        self.assertEqual(clues(seq,4,100),clues(seq[:5],4,100))
        self.assertEqual(clues([seq[0],seq[2],seq[4]],2,100),[])

    def test_no_overnight_or_after_close(self):
        co,cc=bounds(date(2026,4,7))
        def ns(day,h,m):
            return int(datetime(2026,4,day,h,m,tzinfo=ET).timestamp())*10**9
        self.assertFalse(intraday_window(ns(6,23,59),ns(7,0,5),co,cc))
        self.assertFalse(intraday_window(ns(7,15,59),ns(7,16,1),co,cc))
        self.assertTrue(intraday_window(ns(7,15,55),cc,co,cc))
        self.assertTrue(intraday_window(ns(7,4,0),ns(7,4,5),co,cc))
        _,pc=bounds(date(2026,4,6))
        def bars(start,count):
            return [(start+i*MINUTE,100,100,100,100,10) for i in range(count)]
        prior_evening=bars(ns(6,23,40),20)
        self.assertEqual(list(samples(prior_evening,pc,co,cc,100)),[])
        seq=bars(cc-10*MINUTE,15)
        outcomes=list(samples(seq,pc,co,cc,100))
        self.assertTrue(outcomes)
        for i,j,*_ in outcomes:
            self.assertTrue(intraday_window(seq[i+1][0],seq[j][0]+MINUTE,co,cc))

    def test_future_gap_does_not_remove_signal(self):
        co,cc=bounds(date(2026,4,7))
        _,pc=bounds(date(2026,4,6))
        start=co-60*MINUTE
        seq=[(start+i*MINUTE,100,100,100,100,10) for i in range(40)]
        prefix=seq[:3]
        before=[x for x in signals(prefix,pc,co,cc,100) if x[0]==2]
        after=[x for x in signals(seq,pc,co,cc,100) if x[0]==2]
        self.assertTrue(before)
        self.assertEqual(before,after)
        self.assertEqual(outcome(prefix,2,5)[0],"unresolved_entry")
        self.assertEqual(outcome(seq[:4],2,5)[0],"unresolved_exit")
        self.assertEqual(outcome(seq,2,5)[0],"closed")

if __name__=="__main__":unittest.main()
