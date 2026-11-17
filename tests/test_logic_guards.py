import importlib.util
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module
jones=load("jones_guard",Path("agents/02-mr-jones/jones.py")); carnac=load("carnac_guard",Path("agents/04-carnac/carnac.py"))

class LogicGuardTests(unittest.TestCase):
    def candles(self,count=6):
        start=datetime(2026,11,17,14,30,tzinfo=timezone.utc)
        return [{"timestamp":(start+timedelta(minutes=i)).isoformat(),"open":100,"high":101,
                 "low":99,"close":100+i/10,"volume":1000} for i in range(count)]
    def test_jones_vwap_resets_to_latest_day(self):
        prior=[{**x,"timestamp":x["timestamp"].replace("2026-11-17","2026-11-16"),"close":1000,"high":1001,"low":999,"open":1000} for x in self.candles()]
        view=jones.analyze_timeframe(prior+self.candles(),1)
        self.assertLess(view["vwap"],200)
        self.assertEqual(view["vwap_scope"],"latest trading session only")
    def test_incomplete_larger_bar_is_reported_not_crashed(self):
        report=jones.analyze({"symbol":"SPY","candles":self.candles(2)})
        self.assertEqual(report["timeframes"][2]["status"],"insufficient_complete_bars")
    def test_carnac_does_not_fire_negated_claim(self):
        rules={"version":"x","review_confidence_cap":80,"systemic_terms":[],"high_impact_terms":[],
               "direction_rules":[{"id":"war","direction":"down","terms":["war"],"reason":"war"}]}
        out=carnac.predict({"title":"President denies war plans","excerpt":"","affected_symbols":["SPY"],"observed_at":"x"},rules)
        self.assertEqual(out["decision"],"no-clear-prediction")
        self.assertIn("not_probability",out["confidence_kind"])

if __name__=="__main__":unittest.main()
