"""One-shot local authorization of one expired manual paper anomaly hold only."""
import argparse
import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request

from midas_core.session_calendar import ET
from midas_core.telegram_alerts import TelegramAlerts


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


class ManualApproval:
    def __init__(self, journal, sender, *, clock=lambda: datetime.now(timezone.utc)):
        self.path = Path(journal).resolve(strict=True).as_uri() + "?mode=rw"
        self.sender = sender
        self.owner = _hash(sender._token.split(":")[0] + "/" + sender._chat_id)
        self.clock = clock

    def _eligible(self, db, event, now):
        if now.utcoffset() is None:
            raise ValueError("Aware clock required")
        row = db.execute("""SELECT a.observed,a.through_day FROM warren_anomalies a
            LEFT JOIN warren_releases r USING(event_id)
            WHERE a.manual=1 AND a.event_id=? AND r.event_id IS NULL""", (event,)).fetchone()
        if not row or now.astimezone(ET).date().isoformat() <= row[1]:
            raise PermissionError("No eligible manual hold or cooldown incomplete")
        latest = db.execute("SELECT max(rowid) FROM warren_anomalies").fetchone()[0]
        return _hash(json.dumps([self.path,self.owner,event,*row,latest]))

    def _command(self):
        return "APPROVE PAPER HOLD " + secrets.token_hex(12)

    def begin(self, event):
        with closing(sqlite3.connect(self.path, uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            binding = self._eligible(db, event, now)
            db.execute("""CREATE TABLE IF NOT EXISTS manual_challenge(
                event_id TEXT PRIMARY KEY, binding TEXT, digest TEXT, issued INTEGER)""")
            command = self._command()
            db.execute("INSERT OR REPLACE INTO manual_challenge VALUES (?,?,?,?)",
                       (event,binding,_hash(command),int(now.timestamp())))
            return command

    def _messages(self):
        try:
            url = "https://api.telegram.org/bot" + self.sender._token + "/getUpdates"
            with self.sender._opener(Request(url, data=b""), timeout=10) as response:
                result = json.load(response)
            rows = result.get("result")
            if result.get("ok") is True and isinstance(rows,list) and len(rows)<100:
                return [r["message"] for r in rows if "message" in r]
        except Exception:
            pass
        raise PermissionError("Cannot verify private owner response")

    def confirm(self, event):
        messages = self._messages()
        with closing(sqlite3.connect(self.path, uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            binding = self._eligible(db,event,now)
            challenge = db.execute("""SELECT digest,issued FROM manual_challenge
                WHERE event_id=? AND binding=?""", (event,binding)).fetchone()
            if not challenge or not 0 <= now.timestamp()-challenge[1] < 300:
                raise PermissionError("Missing or expired challenge")
            digest, issued = challenge
            matched = [m for m in messages if self.sender._private(m)
                       and m.get("from",{}).get("is_bot") is False
                       and str(m["from"].get("id")) == self.sender._chat_id
                       and not any(k in m for k in ("forward_origin","via_bot","edit_date","sender_chat"))
                       and type(m.get("date")) is int and issued <= m["date"] <= now.timestamp()
                       and type(m.get("message_id")) is int and m["message_id"]>0
                       and secrets.compare_digest(_hash(m.get("text","")),digest)]
            if len(matched)!=1:
                raise PermissionError("One matching private approval required")
            evidence = json.dumps(dict(method="private-telegram-v1",binding=binding,
                owner=self.owner,challenge=digest,issued=issued,confirmed=matched[0]["date"],
                receipt=_hash(str(matched[0]["message_id"]))))
            db.execute("INSERT INTO warren_releases VALUES (?,?,?)",(event,evidence,now.isoformat()))
            db.execute("DELETE FROM manual_challenge WHERE event_id=?", (event,))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("begin","confirm"))
    parser.add_argument("journal")
    parser.add_argument("event")
    args = parser.parse_args()
    auth = ManualApproval(args.journal, TelegramAlerts.from_environment())
    if args.action == "begin":
        print("For this manual paper hold only, send the following to the paired bot within five minutes.")
        print(auth.begin(args.event))
    else:
        auth.confirm(args.event)
        print("Named manual hold released. No change to orders, supervisor or anomaly count.")
