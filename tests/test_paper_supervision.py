import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from midas_core.paper_supervision import PaperSupervision

class SupervisionTests(unittest.TestCase):
    def test_stop_is_latched_across_restart_and_alert_is_deduplicated(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"supervision.sqlite"
            now=datetime(2026,12,7,15,tzinfo=timezone.utc)
            monitor=PaperSupervision(path)
            self.assertTrue(monitor.heartbeat(now))
            # Synthetic already-authorized session. No production arming API.
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE supervision SET stopped=0")
            self.assertFalse(monitor.stopped(now))
            self.assertTrue(monitor.stopped(now+timedelta(minutes=6)))
            self.assertTrue(monitor.heartbeat(now+timedelta(minutes=6)))
            for _ in range(2):
                monitor.stop("a","uncertain execution",now)
            self.assertTrue(PaperSupervision(path).stopped(now))
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM operator_alerts").fetchone(),(1,))

    def test_exhausted_event_causes_persistent_operator_alert(self):
        from midas_core.orchestrator import PaperOrchestrator
        with tempfile.TemporaryDirectory() as d, PaperOrchestrator(":memory:") as queue:
            monitor=PaperSupervision(Path(d)/"state.db")
            queue.enqueue("x","analysis",{})
            queue.claim_next(["analysis"])
            queue.fail("x","timeout",max_attempts=1)
            now=datetime(2026,12,7,15,tzinfo=timezone.utc)
            self.assertEqual(monitor.inspect_queue(queue,now),{"stopped":True,"events_requiring_review":1})
            self.assertEqual(queue.pending(),[])

    def test_stopped_cycle_observes_without_dispatch(self):
        from unittest.mock import Mock
        from midas_core.orchestrator import PaperOrchestrator
        with tempfile.TemporaryDirectory() as d, PaperOrchestrator(":memory:") as queue:
            monitor=PaperSupervision(Path(d)/"s.sqlite")
            now=datetime(2026,12,7,15,tzinfo=timezone.utc)
            broker,observer,handler=Mock(),Mock(),Mock()
            result=monitor.run_cycle(queue,broker,lambda:[],{"broker":handler},observe_positions=observer,clock=lambda:now)
            self.assertEqual(result["status"],"stopped")
            observer.assert_called_once_with([],now)
            self.assertEqual(broker.mock_calls,[])
            self.assertEqual(handler.mock_calls,[])
