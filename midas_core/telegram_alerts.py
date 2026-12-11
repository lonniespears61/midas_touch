"""Telegram alert transport; credentials are supplied outside the repository."""
import json
import os
import re
from urllib.request import Request, urlopen

from midas_core.runtime_alerts import FAILURES


class TelegramAlerts:
    def __init__(self, token, chat_id, *, opener=urlopen):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("Invalid Telegram bot configuration")
        if not re.fullmatch(r"-?[0-9]+", str(chat_id)):
            raise ValueError("Invalid Telegram recipient configuration")
        self._token = token
        self._chat_id = str(chat_id)
        self._opener = opener

    @classmethod
    def from_environment(cls):
        return cls(os.environ.get("MIDAS_TELEGRAM_BOT_TOKEN", ""),
                   os.environ.get("MIDAS_TELEGRAM_CHAT_ID", ""))

    def __call__(self, payload):
        code = payload.get("code")
        alert_id = payload.get("alert_id", "")
        if code not in FAILURES and code != "test_alert":
            return False
        if not isinstance(alert_id, str) or not re.fullmatch(r"[a-f0-9]{32}", alert_id):
            return False
        body = json.dumps({"chat_id": self._chat_id,
                           "text": f"MIDAS PAPER | {code} | Alert {alert_id}"}).encode()
        try:
            request = Request("https://api.telegram.org/bot" + self._token + "/sendMessage",
                              data=body, headers={"Content-Type": "application/json"},
                              method="POST")
            with self._opener(request, timeout=10) as response:
                result = json.loads(response.read())
            message = result.get("result", {})
            return (result.get("ok") is True and type(message.get("message_id")) is int
                    and str(message.get("chat", {}).get("id")) == self._chat_id)
        except Exception:
            # Never expose request URLs or raw provider errors containing tokens.
            return False


if __name__ == "__main__":
    from uuid import uuid4
    sender = TelegramAlerts.from_environment()
    raise SystemExit(0 if sender({"code": "test_alert", "alert_id": uuid4().hex}) else 1)
