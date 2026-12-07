import unittest
from midas_core.webull_bulk_quotes import read_bulk_quotes

class TestBulkQuotes(unittest.TestCase):
    def setUp(self):
        self.symbols = [f"SPY261207C{i:08d}" for i in range(600000,600045)]
        self.calls = []
    def fetch(self, csv):
        self.calls.append(csv)
        return [dict(symbol=s,bid="1",ask="1.1",quote_time=1796657400000,
                     delay_minutes=0,price="1.05",volume=10) for s in csv.split(",")]
    def test_batches(self):
        result=read_bulk_quotes(self.fetch,self.symbols,acquire=lambda:True)
        self.assertEqual([len(c.split(",")) for c in self.calls],[20,20,5])
        self.assertEqual(len(result["quotes"]),45)
        self.assertEqual(result["missing"],[])
    def test_budget(self):
        result=read_bulk_quotes(self.fetch,self.symbols,acquire=lambda:True,max_requests=1)
        self.assertEqual(len(result["missing"]),25)
        self.assertEqual(result["requests"],1)
    def test_denied(self):
        result=read_bulk_quotes(self.fetch,self.symbols,acquire=lambda:False)
        self.assertEqual(result["requests"],0)
        self.assertEqual(len(result["missing"]),45)
    def test_invalid_response(self):
        result=read_bulk_quotes(lambda _: [{"symbol":"OTHER"}],self.symbols,acquire=lambda:True)
        self.assertEqual(len(result["missing"]),45)
        self.assertEqual(result["failures"],["ValueError"])
