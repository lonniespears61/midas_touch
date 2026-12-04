import json
import unittest
from pathlib import Path
from midas_core.historical_import import build_packet
from midas_core.historical_comparison import compare

class HistoricalImportTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(Path(__file__).with_name("fixtures").joinpath("paper_sessions.json").read_text())
        self.config = {k: v for k, v in self.fixture.items() if k != "sessions"}
        self.config["comparison_evidence_verified"] = True
        self.rows = self.fixture["sessions"][0]

    def test_import_and_replay(self):
        packet = build_packet(self.config, self.rows["bars"], self.rows["quotes"], self.rows["stories"])
        result = compare(packet)
        self.assertEqual(result["reports"]["combined"]["mean_daily_net"], 5.35)
        self.assertEqual(result["reports"]["jones"]["closed_trades"], 1)
        self.assertEqual(len(packet["sessions"]), 2)

    def test_reject_future_availability_inversion(self):
        self.rows["quotes"][0]["available_at"] = "2026-06-01T09:59:59-04:00"
        with self.assertRaises(ValueError):
            build_packet(self.config, self.rows["bars"], self.rows["quotes"], self.rows["stories"])

    def test_reject_unregistered_date(self):
        self.config["trading_dates"] = ["2026-06-02"]
        with self.assertRaises(ValueError):
            build_packet(self.config, self.rows["bars"], self.rows["quotes"], self.rows["stories"])
