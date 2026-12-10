import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import unittest
import tempfile
import sqlite3
from datetime import datetime, timezone

class Calendar:
    def is_session(self, session):
        return session in {"2026-12-10", "2026-12-11", "2026-12-14"}
    def session_close(self, session):
        return datetime.fromisoformat(session+"T21:00:00+00:00")

def store(path):
    return PolicyStore(path, calendar=Calendar(), clock=lambda: datetime(2026,12,11,22,tzinfo=timezone.utc))

from daily_policy_store import PolicyStore

class StoreTests(unittest.TestCase):
    def test_restart_and_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"state.db"
            s = store(p)
            s.apply("a", "anomaly", pattern_identified=False, session='2026-12-10')
            s = store(p)
            self.assertEqual(s.apply("a", "anomaly", pattern_identified=False, session='2026-12-10').anomalies, 1)
            with self.assertRaises(ValueError):
                s.apply("a", "anomaly", pattern_identified=True, session='2026-12-10')
            s.apply("b", "session", session="2026-12-11", verified_full_session=True)
            self.assertEqual(store(p).read().remaining_sessions, 0)

    def test_duplicate_session_and_manual_hold(self):
        with tempfile.TemporaryDirectory() as d:
            s = store(Path(d)/"state.db")
            for i in range(4):
                s.apply(str(i), "anomaly", pattern_identified=False, session='2026-12-10')
            self.assertTrue(s.read().manual_hold)
            s.apply("day1", "session", session="2026-12-11", verified_full_session=True)
            with self.assertRaises(sqlite3.IntegrityError):
                s.apply("day2", "session", session="2026-12-11", verified_full_session=True)
            self.assertEqual(s.read().remaining_sessions, 3)
            with self.assertRaises(ValueError):
                s.apply("release", "authorize", authorized=True)
            self.assertTrue(s.read().manual_hold)

    def test_calendar_rejects_invalid_incomplete_and_same_day(self):
        with tempfile.TemporaryDirectory() as d:
            s = store(Path(d)/"state.db")
            s.apply("a", "anomaly", pattern_identified=False, session="2026-12-10")
            for day in ("2026-12-10", "2026-12-12", "2026-12-14"):
                with self.assertRaises(ValueError):
                    s.apply(day, "session", session=day, verified_full_session=True)
            self.assertEqual(s.read().remaining_sessions, 1)
