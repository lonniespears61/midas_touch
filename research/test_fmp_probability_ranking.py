import unittest
from research.fmp_historical import choose

def state(n, wins, mean, events=1):
    return dict(n=n, wins=wins, sum=n*mean, events=events,
                days=["a","b"], identities=["x","y"])

class ProbabilityRankingTests(unittest.TestCase):
    def test_frequency_over_count(self):
        model={"entry:a":state(1000,510,.01),"entry:b":state(100,90,.02)}
        self.assertEqual(choose(model,["a","b"],"entry")[2],"entry:b")

    def test_negative_expectation_excluded(self):
        model={"entry:a":state(100,99,-.01),"entry:b":state(100,70,.01)}
        self.assertEqual(choose(model,["a","b"],"entry")[2],"entry:b")

    def test_no_positive_expectation(self):
        self.assertIsNone(choose({"hold:a":state(100,90,0)},["a"],"hold"))

    def test_sparse_or_no_event_excluded(self):
        model={"entry:a":state(100,100,.01,0),"entry:b":state(100,80,.01)}
        model["entry:b"]["days"]=["a"]
        self.assertIsNone(choose(model,["a","b"],"entry"))
