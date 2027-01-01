import unittest
from research.fmp_historical import observations, clues, choose, add, MINUTE, sessions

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

if __name__=="__main__":unittest.main()
