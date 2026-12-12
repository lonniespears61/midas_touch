"""Telegram alert transport; credentials are supplied outside the repository."""
import json
import os
import re
from urllib.request import Request, HTTPRedirectHandler, build_opener

from midas_core.runtime_alerts import FAILURES, RuntimeAlerts


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class TelegramAlerts:
    def __init__(self, token, chat_id, *, opener=None):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("Invalid Telegram bot configuration")
        if not re.fullmatch(r"[1-9][0-9]*", str(chat_id)):
            raise ValueError("Invalid Telegram recipient configuration")
        self._token = token
        self._chat_id = str(chat_id)
        self._opener = opener or build_opener(_NoRedirect()).open

    def _private(self, message):
        chat = message.get("chat", {})
        return chat.get("type") == "private" and str(chat.get("id")) == self._chat_id

    def _receipt(self, message):
        sender = message.get("from", {})
        original = message.get("reply_to_message", {})
        bot = original.get("from", {})
        if (not self._private(message) or not self._private(original)
                or sender.get("is_bot") is not False or str(sender.get("id")) != self._chat_id
                or bot.get("is_bot") is not True or str(bot.get("id")) != self._token.split(":", 1)[0]
                or "forward_origin" in message or "forward_origin" in original
                or message.get("text", "").strip().upper() != "ACK"):
            return None
        match = re.fullmatch(r"MIDAS PAPER \| ([a-z_]+) \| Alert ([a-f0-9]{32})",
                             original.get("text", ""))
        if match and match[1] in FAILURES:
            return match[2], match[1]
        return None

    def check_receipts(self, alerts):
        """One non-consuming read. No offset, webhook changes, or reply messages."""
        try:
            request = Request("https://api.telegram.org/bot" + self._token + "/getUpdates",
                              data=b"", method="POST")
            with self._opener(request, timeout=10) as response:
                body = json.load(response)
            if body.get("ok") is not True or not isinstance(body.get("result"), list):
                return None
            updates = body["result"]
            receipts = {self._receipt(u["message"]) for u in updates if "message" in u}
        except Exception:
            return None
        count = sum(alerts.acknowledge(*item) for item in receipts if item)
        return {"new_receipts": count, "page_full": len(updates) >= 100}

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
                    and message["message_id"] > 0 and self._private(message))
        except Exception:
            # Never expose request URLs or raw provider errors containing tokens.
            return False


if __name__ == "__main__":
    import argparse
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    from uuid import uuid4
    parser = argparse.ArgumentParser(description="Check private ACK replies or send a test alert.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--receipts", type=Path, metavar="EVENT_DB")
    mode.add_argument("--send-test", action="store_true")
    args = parser.parse_args()
    sender = TelegramAlerts.from_environment()
    if args.receipts is not None:
        with closing(sqlite3.connect(args.receipts.resolve().as_uri()+"?mode=rw", uri=True)) as db:
            db.execute("SELECT id,code,delivered FROM runtime_alerts LIMIT 0")
            report = sender.check_receipts(RuntimeAlerts(db))
        if report is None:
            raise SystemExit("Telegram receipt check failed.")
        print(json.dumps(report))
        raise SystemExit(2 if report["page_full"] else 0)
    raise SystemExit(0 if sender({"code": "test_alert", "alert_id": uuid4().hex}) else 1)
