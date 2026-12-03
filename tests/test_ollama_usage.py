import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from midas_core import ollama_usage as usage


class UsageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "usage.sqlite3"
        self.content = {"label": "ok"}
        self.remote = False
        self.timeout = False
        self.names = []

    def api(self, path, payload=None):
        self.names.append(path)
        model = {"name": "local:1", "digest": "abc", "size": 100, "size_vram": 80}
        if path == "tags":
            return {"models": [model]}
        if path == "show":
            return {"capabilities": ["completion"], "remote_host": "example" if self.remote else ""}
        if path == "ps":
            return {"models": [model]}
        if self.timeout:
            raise TimeoutError("secret diagnostic")
        return {"response": json.dumps(self.content), "done": True, "eval_count": 3,
                "prompt_eval_count": 7, "total_duration": 100}

    def run_call(self, expected="ok", watts=40):
        with patch.object(usage, "api", self.api), patch.object(usage, "gpu_sample", return_value=(watts, 10)):
            return usage.classify("Carnac", "review", "local:1", "secret instruction",
                                  "secret sample", ["ok", "other"], db=self.db,
                                  expected=expected, tariff_usd_kwh=0.10)

    def rows(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute("select * from usage order by rowid")]

    def test_accounting_quality_and_persistence(self):
        self.run_call()
        self.run_call(expected="other", watts=None)
        first, second = self.rows()
        self.assertEqual((first["prompt_tokens"], first["output_tokens"], first["quality_correct"]),
                         (7, 3, 1))
        self.assertEqual(first["resident_bytes"], 100)
        self.assertEqual(first["digest"], "abc")
        self.assertAlmostEqual(first["gpu_cost_usd_est"], first["gpu_wh_est"] * .1 / 1000)
        self.assertEqual(second["status"], "success")
        self.assertEqual(second["quality_correct"], 0)
        self.assertIsNone(second["gpu_wh_est"])
        self.assertIsNone(second["gpu_cost_usd_est"])
        self.assertNotIn("secret", str(self.rows()))
        self.assertNotEqual(first["id"], second["id"])

    def test_failures_abstain_and_do_not_log_input(self):
        self.content = {"label": "off-schema"}
        self.assertIsNone(self.run_call()[1])
        self.timeout = True
        self.assertIsNone(self.run_call()[1])
        rows = self.rows()
        self.assertEqual([r["status"] for r in rows], ["failed", "failed"])
        self.assertEqual(rows[0]["output_tokens"], 3)
        self.assertIsNone(rows[1]["output_tokens"])
        self.assertNotIn("secret", str(rows))

    def test_remote_model_never_generates(self):
        self.remote = True
        self.assertIsNone(self.run_call()[1])
        self.assertNotIn("generate", self.names)
