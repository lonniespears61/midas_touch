import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime
from midas_core.market_archive import MarketArchive
from midas_core.archive_live_cycle import capture_quotes
from midas_core.archive_live_runtime import LiveArchiveRuntime

class TestArchiveRestart(unittest.TestCase):
    def test_restart(self):
        with TemporaryDirectory() as directory:
            path=str(Path(directory)/"archive.db")
            ts="2026-12-04T15:30:00+00:00"
            now=datetime.fromisoformat("2026-12-04T15:30:30+00:00")
            quote=dict(bid=1,ask=2,delay_minutes=0,quote_timestamp=now.isoformat())
            a=MarketArchive(path)
            capture_quotes(a,ts,["C"],True,lambda _:{"quotes":{"C":quote}},now=now)
            a.close()
            a=MarketArchive(path)
            try:
                candle=dict(timestamp=ts,open=600,high=601,low=599,close=600,volume=1)
                runtime=LiveArchiveRuntime(a,lambda _: ([],False),lambda _: {},lambda:[candle],lambda _:False)
                self.assertIn(ts,runtime.pending)
                result=runtime.tick(datetime.fromisoformat("2026-12-04T15:31:00+00:00"))
                self.assertEqual(result["finalized"],[(ts,True)])
                self.assertEqual(a.gaps([ts]),[])
                self.assertEqual(a.db.execute("SELECT count(*) FROM pending_capture").fetchone(),(0,))
            finally:
                a.close()
