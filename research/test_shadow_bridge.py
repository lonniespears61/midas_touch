import sys
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
sys.path.insert(0, str(Path(__file__).resolve().parent))
from shadow_bridge import capture, summarize, ShadowRecorder

class ShadowBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"shadow.db"
        self.rec = ShadowRecorder(self.path)
        self.pred = dict(decision="prediction", direction="up", symbols=["ABC"],
                         prediction_id="p1", story_id="s1",
                         input_observed_at="2026-12-10T14:00:00+00:00",
                         predicted_at="2026-12-10T14:00:01+00:00")
        self.quote = dict(symbol="ABC", asset_type="stock", observation_id="q1",
                          timestamp="2026-12-10T14:00:01.500+00:00",
                          ask="2.00", ask_size=100, bid="1.99", bid_size=100,
                          delayed=False, received_at="2026-12-10T14:00:01.600+00:00")

    def test_capture_close_report_restart(self):
        ident = capture(self.rec,self.pred,"ABC",self.quote,10,"0.50")
        self.assertEqual(ident,"p1:ABC")
        self.assertEqual(self.rec.exit(ident,"2026-12-10T14:01:00+00:00","2.30",100,"0.50"),Decimal("2.00"))
        report = summarize(ShadowRecorder(self.path))
        self.assertEqual(report["mode"],"shadow")
        self.assertEqual(report["broker_orders"],0)
        self.assertEqual(report["closed"],1)
        self.assertEqual(Decimal(report["net_after_trade_costs"]),Decimal("2"))
        self.assertEqual(report["mean_decision_latency_ms"],1000)

    def test_reject_wrong_symbol_direction_and_asset(self):
        for pred, quote in [
            (self.pred,{**self.quote,"symbol":"XYZ"}),
            ({**self.pred,"direction":"down"},self.quote),
            (self.pred,{**self.quote,"asset_type":"option"}),
            (self.pred,{**self.quote,"observation_id":""}),
            (self.pred,{**self.quote,"ask_size":1}),
            (self.pred,{**self.quote,"delayed":True}),
            (self.pred,{**self.quote,"bid":"2.01"}),
            (self.pred,{**self.quote,"received_at":"2026-12-10T14:00:04+00:00"}),
            (self.pred,{**self.quote,"timestamp":"2026-12-10T14:00:03+00:00"})]:
            with self.assertRaises(ValueError):
                capture(self.rec,pred,"ABC",quote,10,"0.50")
        self.assertEqual(summarize(self.rec)["closed"],0)
        self.assertEqual(summarize(self.rec)["open"],0)

if __name__ == "__main__":
    unittest.main()
