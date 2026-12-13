import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock
from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.owner_authorization import ManualApproval
from midas_core.telegram_alerts import TelegramAlerts
from midas_core.approved_paper_execution import PaperDecisionRuntime


class ManualTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"sample.db"
        self.ledger = AnomalySuspension(self.path)
        self.now = datetime(2026,12,11,16,tzinfo=timezone.utc)
        for i in range(4):
            self.ledger.record(str(i), self.now)
        self.now += timedelta(days=10)
        self.messages = []
        def opener(request, timeout):
            self.assertTrue(request.full_url.endswith("/getUpdates"))
            return io.BytesIO(json.dumps(dict(ok=True,result=self.messages)).encode())
        self.sender = TelegramAlerts("123:fake", "456", opener=opener)
        self.auth = ManualApproval(self.path,self.sender,clock=lambda:self.now)

    def reply(self, command):
        return {"message":{"message_id":99,"chat":{"id":456,"type":"private"},
                "from":{"id":456,"is_bot":False},"text":command,"date":int(self.now.timestamp())}}

    def test_simulation_has_separate_command_and_no_access_to_operational_hold(self):
        from midas_core.owner_drill import OwnerDrill
        drill = OwnerDrill(self.sender,clock=lambda:self.now)
        self.addCleanup(drill.close)
        self.auth.begin("3")
        command = drill.begin("demo-3")
        self.assertTrue(command.startswith("TEST ONLY "))
        self.messages=[self.reply(command)]
        with self.assertRaises(PermissionError):
            self.auth.confirm("3")
        self.assertTrue(drill.verify())
        with self.assertRaises(PermissionError):
            drill.verify()
        self.assertEqual(self.ledger.entry_block_reason(self.now),"manual_anomaly_authorization_required")

    def test_copied_journal_cannot_use_original_challenge(self):
        import shutil
        self.messages=[self.reply(self.auth.begin("3"))]
        copy=self.path.with_name("copy.db")
        shutil.copyfile(self.path,copy)
        with self.assertRaises(PermissionError):
            ManualApproval(copy,self.sender,clock=lambda:self.now).confirm("3")

    def test_one_hold_only_survives_restart_and_preserves_counter(self):
        self.messages=[self.reply(self.auth.begin("3"))]
        ManualApproval(self.path,self.sender,clock=lambda:self.now).confirm("3")
        with self.assertRaises(PermissionError):
            self.auth.confirm("3")
        self.assertIsNone(self.ledger.entry_block_reason(self.now))
        self.ledger.record("4",self.now)
        self.assertEqual(self.ledger.entry_block_reason(self.now),"manual_anomaly_authorization_required")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM warren_resets").fetchone(),(0,))
            self.assertNotIn(self.messages[0]["message"]["text"],db.execute(
                "SELECT authorization FROM warren_releases").fetchone()[0])

    def test_reject_ack_forward_wrong_owner_replay_and_expiry(self):
        code=self.auth.begin("3")
        for changes in ({"text":"ACK"},{"forward_origin":{}},{"from":{"id":9,"is_bot":False}},
                        {"chat":{"id":456,"type":"group"}},{"date":1},{"edit_date":1}):
            msg=self.reply(code)
            msg["message"].update(changes)
            self.messages=[msg]
            with self.assertRaises(PermissionError):
                self.auth.confirm("3")
        self.messages=[self.reply(code)]
        self.now+=timedelta(minutes=5)
        with self.assertRaises(PermissionError):
            self.auth.confirm("3")

    def test_new_anomaly_invalidates_approval_and_wait_is_mandatory(self):
        self.messages=[self.reply(self.auth.begin("3"))]
        self.ledger.record("4",self.now)
        with self.assertRaises(PermissionError):
            self.auth.confirm("3")
        with self.assertRaises(PermissionError):
            self.auth.begin("4")
        with self.assertRaises(PermissionError):
            self.auth.begin("0")
        with self.assertRaises(ValueError):
            PaperDecisionRuntime.for_paper_account("x",self.path,verify_owner=Mock(return_value=True))
