import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from midas_core import paper_monitor


class PaperMonitorTests(unittest.TestCase):
    def test_quote_failure_preserves_account_observation_without_sdk_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "checks.sqlite3"
            with (patch.object(paper_monitor, "create_trade_client"),
                  patch.object(paper_monitor, "run_connection_check",
                               return_value={"position_count": 1, "open_order_count": 2}),
                  patch.object(paper_monitor, "market_snapshot", side_effect=RuntimeError("private"))):
                result = paper_monitor.poll(db)
            with closing(sqlite3.connect(db)) as conn:
                stored, = conn.execute("SELECT report FROM paper_checks").fetchone()
        self.assertEqual(json.loads(stored), result)
        self.assertNotIn("private", stored)
        self.assertEqual((result["position_count"], result["open_order_count"]), (1, 2))
        self.assertEqual(result["failed_read"], "market data")
