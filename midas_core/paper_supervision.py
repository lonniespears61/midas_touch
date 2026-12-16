"""Durable local stop, heartbeat and pending operator alerts for a paper supervisor."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from midas_core.session_calendar import in_core_session


class PaperSupervision:
    def __init__(self, path, *, alert_sender=None):
        import os
        from midas_core.telegram_alerts import TelegramAlerts
        self.alert_sender = alert_sender
        if alert_sender is None and os.environ.get("MIDAS_TELEGRAM_ALERTS_ENABLED") == "1":
            self.alert_sender = TelegramAlerts.from_environment()
        self.path=path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS supervision(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, heartbeat TEXT, session TEXT)")
            db.execute("INSERT OR IGNORE INTO supervision VALUES (1,1,NULL,NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS operator_alerts(id TEXT PRIMARY KEY, reason TEXT, observed_at TEXT)")

    def stop(self, key, reason, now):
        if now.utcoffset() is None or not key or not reason:
            raise ValueError("Timestamp, alert identity and reason required")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE supervision SET stopped=1 WHERE id=1")
            db.execute("INSERT OR IGNORE INTO operator_alerts VALUES (?,?,?)",(key,reason,now.isoformat()))

    def heartbeat(self, now):
        from midas_core.session_calendar import ET
        if now.utcoffset() is None:
            raise ValueError("Aware heartbeat required")
        day=now.astimezone(ET).date().isoformat()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            stopped,last,session=db.execute("SELECT stopped,heartbeat,session FROM supervision WHERE id=1").fetchone()
            elapsed=(now-datetime.fromisoformat(last)).total_seconds() if last else None
            if not in_core_session(now) or day!=session or elapsed is None or not 0<=elapsed<=300:
                stopped=1
            db.execute("UPDATE supervision SET stopped=?,heartbeat=?,session=? WHERE id=1",(stopped,now.isoformat(),day))
        return bool(stopped)

    def stopped(self, now=None):
        now=now or datetime.now(timezone.utc)
        if not in_core_session(now):
            return True
        with closing(sqlite3.connect(self.path)) as db:
            flag,last=db.execute("SELECT stopped,heartbeat FROM supervision WHERE id=1").fetchone()
        return bool(flag or not last or not 0<=(now-datetime.fromisoformat(last)).total_seconds()<=300)

    def inspect_queue(self, queue, now):
        """Observe the durable event queue without claiming work or replaying effects."""
        rows=queue.db.execute("SELECT id,status FROM events WHERE status IN ('failed','reconcile') ORDER BY id").fetchall()
        for key,state in rows:
            self.stop("event:"+key,state,now)
        return {"stopped":self.heartbeat(now),"events_requiring_review":len(rows)}

    def run_cycle(self, queue, broker, read_positions, handlers, *, observe_positions, clock=None):
        """Continue independent observation while stopping execution on recovery failures."""
        from midas_core.paper_runtime import run_cycle
        clock = clock or (lambda: datetime.now(timezone.utc))
        now = clock()
        alerts = None
        stopped_observation = False
        try:
            from midas_core.runtime_alerts import RuntimeAlerts
            alerts = RuntimeAlerts(queue.db)
            state = self.inspect_queue(queue,now)
            if state["stopped"]:
                # Existing queue failures must notify even when no runtime cycle runs.
                # Keep an active failure episode stable across stopped observations.
                if state["events_requiring_review"] and not queue.db.execute(
                        "SELECT 1 FROM runtime_alerts WHERE active=1 LIMIT 1").fetchone():
                    alerts.record("blocked_reconciliation")
                stopped_observation = True
                positions = read_positions()
                if not isinstance(positions,list):
                    raise ValueError("Invalid paper position snapshot")
                observe_positions(positions,now)
                result = {"status":"stopped","processed":None}
            else:
                # The runtime queues failures. Latch the stop before any network I/O.
                result = run_cycle(queue,broker,read_positions,handlers,now,observe_positions=observe_positions)
                end = clock()
                if result["status"].startswith("blocked_") or result.get("processed")=="reconcile":
                    self.stop("cycle:"+now.date().isoformat()+":"+result["status"],result["status"],end)
                    if result.get("processed")=="reconcile":
                        alerts.record("blocked_reconciliation")
                self.inspect_queue(queue,end)
        except Exception as exc:
            self.stop("cycle-error:"+now.date().isoformat(),type(exc).__name__,clock())
            if alerts is not None:
                if stopped_observation:
                    alerts.record("runtime_exception")
                if self.alert_sender is not None:
                    alerts.deliver(self.alert_sender)
            raise
        if self.alert_sender is not None:
            alerts.deliver(self.alert_sender)
        return result
