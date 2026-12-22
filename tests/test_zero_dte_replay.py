import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from midas_core.zero_dte_replay import Contract, Quote, Leg, QuoteBook, cashflow, replay_trade, chronological_split, maximum_expiration_loss

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,1,5,15,tzinfo=timezone.utc)
        self.a=Contract(self.t.date(),500,"P")
        self.b=Contract(self.t.date(),499,"P")
        self.legs=(Leg(self.a,-1),Leg(self.b,1))
        self.age=timedelta(seconds=5)
        self.exit=self.t+timedelta(minutes=10)
        self.book=QuoteBook([Quote(self.a,self.t,.5,.6,10,10),Quote(self.b,self.t,.1,.2,10,10),Quote(self.a,self.exit,.1,.2,10,10),Quote(self.b,self.exit,.05,.1,10,10)])
    def test_bid_ask_and_risk(self):
        opening=cashflow(self.book,self.legs,self.t,self.age)
        self.assertEqual(opening,30)
        self.assertEqual(maximum_expiration_loss(self.legs,opening),70)
        r=replay_trade(self.book,self.legs,self.t,self.exit,session_open=self.t-timedelta(minutes=1),session_close=self.exit+timedelta(minutes=1),max_age=self.age,committed=100,fees=2,infrastructure=1)
        self.assertEqual(r.net,12)
    def test_no_future_quote(self):
        with self.assertRaises(ValueError): self.book.snapshot(self.a,self.t-timedelta(seconds=1),self.age)
    def test_stale(self):
        with self.assertRaises(ValueError): self.book.snapshot(self.a,self.t+timedelta(seconds=6),self.age)
    def test_size(self):
        with self.assertRaises(ValueError): cashflow(self.book,[Leg(self.a,-11)],self.t,self.age)
    def test_unbounded(self):
        with self.assertRaises(ValueError): maximum_expiration_loss([Leg(Contract(self.t.date(),500,"C"),-1)],20)
    def test_split(self):
        days=[date(2026,1,i) for i in (5,6,7)]
        self.assertEqual(chronological_split(days,2),(tuple(days[:2]),tuple(days[2:])))
        with self.assertRaises(ValueError): chronological_split(days[::-1],2)
    def test_no_expiration_exit(self):
        with self.assertRaises(ValueError): replay_trade(self.book,self.legs,self.t,self.exit,session_open=self.t,session_close=self.exit,max_age=self.age,committed=100,fees=2)
    def test_capital(self):
        with self.assertRaises(ValueError): replay_trade(self.book,self.legs,self.t,self.exit,session_open=self.t,session_close=self.exit+timedelta(minutes=1),max_age=self.age,committed=70,fees=2)
