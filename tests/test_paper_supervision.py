import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from midas_core.paper_supervision import PaperSupervision

@patch.dict("os.environ", {"MIDAS_TELEGRAM_BOT_TOKEN":"", "MIDAS_TELEGRAM_CHAT_ID":"",
                           "MIDAS_TELEGRAM_ALERTS_ENABLED":""})
class SupervisionTests(unittest.TestCase):
    def test_credentials_alone_never_enable_messages(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ", {
                "MIDAS_TELEGRAM_BOT_TOKEN":"123:fake", "MIDAS_TELEGRAM_CHAT_ID":"123"}):
            monitor = PaperSupervision(Path(d)/"state.db")
            self.assertIsNone(monitor.alert_sender)
            self.assertTrue(monitor.stopped())

    def test_stop_precedes_network_and_retry_while_stopped_keeps_id(self):
        from midas_core.orchestrator import PaperOrchestrator
        now = datetime(2026,12,7,15,tzinfo=timezone.utc)
        sent = []
        with tempfile.TemporaryDirectory() as d, PaperOrchestrator(Path(d)/"events.db") as queue:
            path = Path(d)/"state.db"
            def send(payload):
                sent.append((payload, monitor.stopped(now)))
                return len(sent) > 1
            monitor = PaperSupervision(path, alert_sender=send)
            monitor.heartbeat(now)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE supervision SET stopped=0")
            broker = Mock()
            broker.reconcile_submissions.return_value = [{"resolved": False}]
            def cycle():
                return monitor.run_cycle(queue, broker, lambda: [], {},
                                         observe_positions=Mock(), clock=lambda: now)["status"]
            self.assertEqual(cycle(), "blocked_reconciliation")
            self.assertEqual(len(sent), 1)
            self.assertTrue(sent[0][1])
            self.assertEqual(sent[0][0]["code"], "blocked_reconciliation")
            monitor = PaperSupervision(path, alert_sender=send)
            self.assertEqual(cycle(), "stopped")
            self.assertEqual(cycle(), "stopped")
            self.assertEqual(sent, [sent[0], sent[0]])
            broker.reconcile_submissions.assert_called_once()

    def test_stopped_read_failure_uses_configured_sender_without_error_details(self):
        from midas_core.orchestrator import PaperOrchestrator
        with tempfile.TemporaryDirectory() as d, PaperOrchestrator(":memory:") as queue:
            sender = Mock(return_value=True)
            with patch.dict("os.environ", {"MIDAS_TELEGRAM_BOT_TOKEN":"123:fake","MIDAS_TELEGRAM_CHAT_ID":"123",
                                           "MIDAS_TELEGRAM_ALERTS_ENABLED":"1"}), \
                    patch("midas_core.telegram_alerts.TelegramAlerts.from_environment", return_value=sender):
                monitor = PaperSupervision(Path(d)/"state.db")
            with self.assertRaises(RuntimeError):
                monitor.run_cycle(queue, Mock(), Mock(side_effect=RuntimeError("private")), {},
                                  observe_positions=Mock())
            sender.assert_called_once()
            payload = sender.call_args.args[0]
            self.assertEqual(set(payload), {"alert_id","code"})
            self.assertEqual(payload["code"], "runtime_exception")
            self.assertTrue(monitor.stopped())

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

    def test_existing_failed_event_notifies_once_across_restart(self):
        from midas_core.orchestrator import PaperOrchestrator
        now = datetime(2026,12,7,15,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as d, PaperOrchestrator(Path(d)/"events.db") as queue:
            path = Path(d)/"state.db"
            queue.enqueue("x","analysis",{})
            queue.claim_next(["analysis"])
            queue.fail("x","private details",max_attempts=1)
            broker = Mock()
            sent = []
            def send(payload):
                self.assertTrue(PaperSupervision(path).stopped(now))
                sent.append(payload)
                return True
            for _ in range(2):
                monitor = PaperSupervision(path, alert_sender=send)
                result = monitor.run_cycle(queue,broker,lambda:[],{},observe_positions=Mock(),clock=lambda:now)
                self.assertEqual(result["status"],"stopped")
            self.assertEqual(len(sent),1)
            self.assertEqual(sent[0]["code"],"blocked_reconciliation")
            self.assertEqual(set(sent[0]),{"alert_id","code"})
            self.assertEqual(broker.mock_calls,[])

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
