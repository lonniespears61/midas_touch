import io
import json
import unittest
from midas_core.telegram_alerts import TelegramAlerts

class TelegramTests(unittest.TestCase):
    def test_delivery(self):
        def opener(request, timeout):
            self.assertEqual(timeout, 10)
            self.assertEqual(json.loads(request.data)["chat_id"], "123")
            return io.BytesIO(b'{"ok":true,"result":{"message_id":1,"chat":{"id":123}}}')
        sender = TelegramAlerts("123:fake_token", "123", opener=opener)
        self.assertTrue(sender({"code":"test_alert","alert_id":"a"*32}))
        self.assertFalse(sender({"code":"secret","alert_id":"a"*32}))

    def test_wrong_recipient(self):
        sender = TelegramAlerts("123:fake_token", "123", opener=lambda *a, **k:
            io.BytesIO(b'{"ok":true,"result":{"message_id":1,"chat":{"id":456}}}'))
        self.assertFalse(sender({"code":"test_alert","alert_id":"a"*32}))

    def test_failure(self):
        def opener(*args, **kwargs):
            raise RuntimeError("123:fake_token")
        sender = TelegramAlerts("123:fake_token", "123", opener=opener)
        self.assertFalse(sender({"code":"test_alert","alert_id":"a"*32}))
