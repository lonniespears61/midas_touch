import tempfile
import unittest
from pathlib import Path
from midas_core.runtime_alerts import RuntimeAlerts

class RuntimeAlertTests(unittest.TestCase):
    def test_retry_restart_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"runtime.db"
            a = RuntimeAlerts(path)
            a.record("blocked_positions")
            a.record("blocked_positions")
            seen = []
            def reject(payload):
                seen.append(payload)
                return False
            self.assertEqual(a.deliver(reject),0)
            a = RuntimeAlerts(path)
            def accept(payload):
                seen.append(payload)
                return True
            self.assertEqual(a.deliver(accept),1)
            self.assertEqual(seen[0],seen[1])
            self.assertEqual(a.deliver(accept),0)
            a.record("ready")
            a.record("blocked_positions")
            self.assertEqual(a.deliver(accept),1)
            self.assertNotEqual(seen[1]["alert_id"],seen[2]["alert_id"])

    def test_secret_never_delivered(self):
        with tempfile.TemporaryDirectory() as d:
            a = RuntimeAlerts(Path(d)/"runtime.db")
            a.record("secret-token-123")
            seen = []
            a.deliver(lambda payload: seen.append(payload) or True)
            self.assertEqual(seen[0]["code"],"runtime_exception")
            self.assertEqual(set(seen[0]),{"code","alert_id"})
