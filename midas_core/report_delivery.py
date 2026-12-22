"""Shared daily-report delivery, extracted from existing launch_newsboy.

Use the existing newsboy table and private Telegram transport; no parallel
journal or scheduler. A crash or ambiguous network send is not retried.
"""
from datetime import timezone
from contextlib import closing
from pathlib import Path
import sqlite3

from midas_core.session_calendar import ET

def deliver_once(db, now, kind, text, sender):
    """Claim durably before network I/O. Ambiguous sends require manual review."""
    day = now.astimezone(ET).date().isoformat()
    with db:
        claimed = db.execute("INSERT OR IGNORE INTO newsboy VALUES (?,?,?,?,?)",
                             (day, kind, text, "sending", now.astimezone(timezone.utc).isoformat()))
    if not claimed.rowcount:
        return db.execute("SELECT state FROM newsboy WHERE day=? AND kind=?", (day, kind)).fetchone()[0]
    try:
        ok = sender.send_newsboy(text) is True
    except Exception:
        ok = False
    state = "sent" if ok else "unconfirmed"
    with db:
        db.execute("UPDATE newsboy SET state=? WHERE day=? AND kind=?", (state, day, kind))
    return state


def send_current(report, journal, now, *, sender=None):
    """Use an existing private operations journal, never create a new one.

    Do not silently run alongside a legacy daily/closing report. Operations
    must disable redundant scheduled reporting before enabling Jimmy.
    """
    from midas_core.jimmy_daily_report import deliver
    from midas_core.telegram_alerts import TelegramAlerts
    path=Path(journal).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=15)) as db:
        columns={row[1] for row in db.execute('PRAGMA table_info(newsboy)')}
        if columns!={'day','kind','body','state','stamp'}:
            raise ValueError('Existing operations report journal is incompatible')
        primary=[row[1] for row in sorted(db.execute('PRAGMA table_info(newsboy)'),key=lambda x:x[5]) if row[5]]
        if primary!=['day','kind']:
            raise ValueError('Existing report journal lacks durable delivery identity')
        day=now.astimezone(ET).date().isoformat()
        if db.execute("SELECT 1 FROM newsboy WHERE day=? AND kind IN ('daily','session-close')",(day,)).fetchone():
            return 'legacy_report_present'
        if sender is None:
            sender=TelegramAlerts.from_environment()
        return deliver(report,db,now,sender,deliver_once)
