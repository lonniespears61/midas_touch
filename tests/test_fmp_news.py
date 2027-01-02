import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from research.fmp_news import HistoricalNews, keys, update, compare
from midas_core.prospective_outcome_ledger import _iso
from datetime import datetime, timezone


class HistoricalNewsTests(unittest.TestCase):
    def test_original_clock_and_missing_coverage(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"journal.db"
            source=sqlite3.connect(p)
            ledger=sqlite3.connect(":memory:")
            try:
                source.executescript("CREATE TABLE observations(id INTEGER);CREATE TABLE poll_history(source TEXT,attempted REAL,finished REAL,state TEXT);")
                source.execute("INSERT INTO poll_history VALUES('s',99,100,'ok')")
                ledger.executescript("CREATE TABLE news_evidence_config(singleton INTEGER,source TEXT,cursor INTEGER);CREATE TABLE news_observations(id INTEGER,version TEXT,payload TEXT,ingested_at TEXT,story TEXT,seen_at TEXT);")
                ledger.execute("INSERT INTO news_evidence_config VALUES(1,?,1)",(str(p),))
                mapping=[dict(day="2026-08-12",source_identity="1:2",symbol="ABC",evidence_id="dated-map")]
                news=HistoricalNews(ledger,source,dict(sources=[dict(id="s")]),mapping)
                ns=lambda x:x*1000000000
                args=("2026-08-12","1:2",ns(101),ns(120))
                self.assertEqual(news.context(*args)["label"],"covered_no_event")
                self.assertIsNone(news.context("2026-08-13","1:2",ns(101),ns(120)))
                self.assertIsNone(news.context(*args[:2],ns(101),ns(400)))
                payload=dict(source="s",clock_consistent=True,relevance_status="candidate",
                             freshness="fresh",affected_symbols=["ABC"],status="reported")
                stamp=lambda x:_iso(datetime.fromtimestamp(x,timezone.utc))
                ledger.execute("INSERT INTO news_observations VALUES(1,'v',? ,?,'story',?)",
                               (json.dumps(payload),stamp(130),stamp(110)))
                self.assertIsNone(news.context(*args))
                ledger.execute("UPDATE news_observations SET ingested_at=?",(stamp(115),))
                self.assertEqual(news.context(*args)["label"],"news:reported|rumor:none")
                source.execute("INSERT INTO observations VALUES(2)")
                self.assertIsNone(news.context(*args))
            finally:
                ledger.close();source.close()

    def test_matched_predictions_require_prior_support(self):
        model={}
        row=dict(pattern="p",context=dict(scope="s",label="news:reported"),
                 day="a",identity="x",gross_wave_return=.1,wave_minutes=3)
        for k in keys(row):update(model,k,row)
        self.assertIsNone(compare(model,row))
        row.update(day="b",identity="y")
        for k in keys(row):update(model,k,row)
        control=dict(row,context=dict(scope="s",label="covered_no_event"),
                     gross_wave_return=-.1)
        for k in keys(control):update(model,k,control)
        score=compare(model,row)
        self.assertGreater(score["brier_improvement"],0)
        self.assertEqual(score["market_news"]["probability"],1)
        self.assertEqual(score["market_news"]["expected_wave_minutes"],3)
