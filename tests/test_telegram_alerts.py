import io
import json
import unittest
from midas_core.telegram_alerts import TelegramAlerts

class TelegramTests(unittest.TestCase):
    def test_private_reply_prompt_and_isolated_drill(self):
        sent = []
        chat = {"type":"private","id":456}
        def opener(request, timeout):
            sent.append(json.loads(request.data))
            return io.BytesIO(json.dumps({"ok":True,"result":{"message_id":9,"chat":chat}}).encode())
        drill = TelegramAlerts("123:fake","456",opener=opener,drill=True)
        real = TelegramAlerts("123:fake","456",opener=opener)
        payload = {"code":"blocked_reconciliation","alert_id":"a"*32}
        for sender,other in ((drill,real),(real,drill)):
            self.assertTrue(sender(payload))
            markup = sent[-1]["reply_markup"]
            self.assertIs(markup["force_reply"],True)
            self.assertIn("ACK",markup["input_field_placeholder"])
            original = {"from":{"id":123,"is_bot":True},"chat":chat,"text":sent[-1]["text"]}
            reply = {"from":{"id":456,"is_bot":False},"chat":chat,"text":"Ack"}
            self.assertIsNone(sender._receipt(reply))
            reply["reply_to_message"] = original
            self.assertEqual(sender._receipt(reply),("a"*32,payload["code"]))
            self.assertIsNone(other._receipt(reply))
            for key in ("edit_date","forward_origin","via_bot","sender_chat"):
                self.assertIsNone(sender._receipt(dict(reply, **{key:1})))
        self.assertTrue(real(dict(payload,code="test_alert")))
        self.assertNotIn("reply_markup",sent[-1])

    def test_delivery(self):
        def opener(request, timeout):
            self.assertEqual(timeout, 10)
            self.assertEqual(json.loads(request.data)["chat_id"], "123")
            return io.BytesIO(b'{"ok":true,"result":{"message_id":1,"chat":{"type":"private","id":123}}}')
        sender = TelegramAlerts("123:fake_token", "123", opener=opener)
        self.assertTrue(sender({"code":"test_alert","alert_id":"a"*32}))
        self.assertFalse(sender({"code":"secret","alert_id":"a"*32}))

    def test_wrong_recipient(self):
        sender = TelegramAlerts("123:fake_token", "123", opener=lambda *a, **k:
            io.BytesIO(b'{"ok":true,"result":{"message_id":1,"chat":{"type":"private","id":456}}}'))
        self.assertFalse(sender({"code":"test_alert","alert_id":"a"*32}))

    def test_failure(self):
        def opener(*args, **kwargs):
            raise RuntimeError("123:fake_token")
        sender = TelegramAlerts("123:fake_token", "123", opener=opener)
        self.assertFalse(sender({"code":"test_alert","alert_id":"a"*32}))

    def test_refuse_groups(self):
        with self.assertRaises(ValueError):
            TelegramAlerts("123:fake", "-456")

    def test_private_ack_is_durable_and_cannot_resume_or_clear_failure(self):
        import sqlite3
        import tempfile
        from contextlib import closing
        from pathlib import Path
        from midas_core.runtime_alerts import RuntimeAlerts
        from midas_core.paper_supervision import PaperSupervision
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"events.db"
            supervisor = PaperSupervision(path, alert_sender=lambda p: False)
            alerts = RuntimeAlerts(path)
            alerts.record("blocked_reconciliation")
            with closing(sqlite3.connect(path)) as db:
                key = db.execute("SELECT id FROM runtime_alerts").fetchone()[0]
            chat = {"id":456, "type":"private"}
            original = {"from":{"id":123,"is_bot":True}, "chat":chat,
                        "text":"MIDAS PAPER | blocked_reconciliation | Alert "+key}
            ack = {"from":{"id":456,"is_bot":False}, "chat":chat,
                   "text":"ACK", "reply_to_message":original}
            updates = [{"message":ack}]

            def opener(req, timeout):
                self.assertTrue(req.full_url.endswith("/getUpdates"))
                self.assertEqual(req.data, b"")
                return io.BytesIO(json.dumps({"ok":True, "result":updates}).encode())

            sender = TelegramAlerts("123:fake", "456", opener=opener)
            self.assertEqual(sender.check_receipts(alerts)["new_receipts"], 0)
            self.assertTrue(alerts.deliver(lambda payload: True))
            updates[:] = [{"edited_message":ack}]
            for change in ({"text":"/resume"}, {"from":{"id":999,"is_bot":False}},
                           {"chat":{"type":"group","id":456}}, {"forward_origin":{}},
                           {"reply_to_message":dict(original, **{"from":{"id":789,"is_bot":True}})},
                           {"reply_to_message":dict(original,text=original["text"].replace(
                               "blocked_reconciliation","blocked_positions"))}):
                updates.append({"message":dict(ack, **change)})
            self.assertEqual(sender.check_receipts(alerts)["new_receipts"], 0)
            updates[:] = [{"message":ack}]*100
            self.assertEqual(sender.check_receipts(alerts), {"new_receipts":1,"page_full":True})
            self.assertEqual(sender.check_receipts(RuntimeAlerts(path))["new_receipts"], 0)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT active,delivered FROM runtime_alerts").fetchall(), [(1,1)])
                self.assertEqual(db.execute("SELECT stopped FROM supervision").fetchone(), (1,))

    def test_receipt_failure_never_returns_provider_exception(self):
        def fail(*a, **kw):
            raise RuntimeError("private")
        self.assertIsNone(TelegramAlerts("123:fake", "456", opener=fail).check_receipts(None))
