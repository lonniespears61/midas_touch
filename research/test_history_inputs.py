import csv
import hashlib
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from research.history_inputs import Identity, mapped_sessions, candidate_status, FIELDS
from research.shared_probability import ProbabilityEngine, Session, Close, MINUTE

T=datetime(2026,1,5,9,tzinfo=timezone.utc)
D=T.date()

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'mapped.csv'
        self.identity=Identity('X','7',D,D,'test','test:7')
        self.windows={(D,'premarket'):(T,T+30*MINUTE)}
        self.rows=[]
        for i in range(20):
            start=T+i*MINUTE
            self.rows.append(dict(bar_start_utc=start.isoformat(),bar_end_utc=(start+MINUTE).isoformat(),bar_start_et=start.isoformat(),symbol='X',instrument_id='7',session='premarket',open=2,high=2,low=2,close=2,volume=10))
    def write(self):
        with self.path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=sorted(FIELDS));w.writeheader();w.writerows(self.rows)
        return hashlib.sha256(self.path.read_bytes()).hexdigest()
    def load(self):
        return mapped_sessions(self.path,self.write(),[self.identity],self.windows,T+30*MINUTE)
    def test_connection(self):
        s=self.load()[0]
        self.assertEqual(len(s.closes),20)
        self.assertEqual(s.market.instrument_id,'test:7')
        model=ProbabilityEngine([s],s.end)
        start=T+timedelta(days=1)
        now=start+9*MINUTE
        prefix=Session(s.market,start,start+30*MINUTE,tuple(Close(start+i*MINUTE,start+i*MINUTE,2) for i in range(1,10)))
        self.assertEqual(model.predict(prefix,now)[0]['outcomes']['unchanged']['probability'],1)
    def test_gap_and_duplicates(self):
        self.rows.pop(4)
        s=self.load()[0]
        self.assertEqual([len(seg) for seg in s.segments(s.end)],[4,15])
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError): self.load()
    def test_identity_cutoff_digest(self):
        digest=self.write()
        with self.assertRaises(ValueError): mapped_sessions(self.path,'0'*64,[self.identity],self.windows,T+30*MINUTE)
        with self.assertRaises(ValueError): mapped_sessions(self.path,digest,[self.identity],self.windows,T+15*MINUTE)
        self.rows[0]['instrument_id']='8'
        with self.assertRaises(ValueError): self.load()
    def test_bad_interval(self):
        self.rows[0]['bar_end_utc']=T.isoformat()
        with self.assertRaises(ValueError): self.load()
    def test_premarket_boundaries(self):
        kw=dict(as_of=T,price_available=T,close_available=T-MINUTE,float_available=T,previous_session_verified=True,public_float_verified=True)
        self.assertEqual(candidate_status('3.60','3',1000000,**kw),'eligible_for_research')
        for p,f in [('4',1000000),('3.59',1000000),('3.60',1000001)]:
            self.assertEqual(candidate_status(p,'3',f,**kw),'outside_criteria')
        self.assertEqual(candidate_status('3.60','3',None,**kw),'insufficient_evidence')
        kw['float_available']=T+MINUTE
        self.assertEqual(candidate_status('3.60','3',1000000,**kw),'insufficient_evidence')

if __name__=='__main__': unittest.main()
