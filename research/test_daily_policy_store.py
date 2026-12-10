import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import unittest
import tempfile
import sqlite3
from daily_policy_store import PolicyStore

class StoreTests(unittest.TestCase):
    def test_restart_and_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"state.db"
            s = PolicyStore(p)
            s.apply("a", "anomaly", pattern_identified=False)
            s = PolicyStore(p)
            self.assertEqual(s.apply("a", "anomaly", pattern_identified=False).anomalies, 1)
            with self.assertRaises(ValueError):
                s.apply("a", "anomaly", pattern_identified=True)
            s.apply("b", "session", session="2026-12-11", verified_full_session=True)
            self.assertEqual(PolicyStore(p).read().remaining_sessions, 0)

    def test_duplicate_session_and_manual_hold(self):
        with tempfile.TemporaryDirectory() as d:
            s = PolicyStore(Path(d)/"state.db")
            for i in range(4):
                s.apply(str(i), "anomaly", pattern_identified=False)
            self.assertTrue(s.read().manual_hold)
            s.apply("day1", "session", session="2026-12-11", verified_full_session=True)
            with self.assertRaises(sqlite3.IntegrityError):
                s.apply("day2", "session", session="2026-12-11", verified_full_session=True)
            self.assertEqual(s.read().remaining_sessions, 3)
            with self.assertRaises(ValueError):
                s.apply("release", "authorize", authorized=True)
            self.assertTrue(s.read().manual_hold)
