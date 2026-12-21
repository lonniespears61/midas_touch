"""Durable failure episodes. Delivery callback must deduplicate by alert ID."""
import sqlite3
from contextlib import closing, contextmanager
from uuid import uuid4

FAILURES = frozenset({"blocked_positions","blocked_reconciliation","blocked_unknown_status",
                      "blocked_open_orders","blocked_interrupted","runtime_exception"})

class RuntimeAlerts:
    def __init__(self, path):
        self.path = path

        # Reuse the coordinator connection for in-memory databases.
        with self.connection() as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS runtime_alerts (
                id TEXT PRIMARY KEY, code TEXT NOT NULL, active INTEGER NOT NULL,
                delivered INTEGER NOT NULL DEFAULT 0, occurrences INTEGER NOT NULL DEFAULT 1)""")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS runtime_alert_active ON runtime_alerts(code) WHERE active=1")
            db.execute("""CREATE TABLE IF NOT EXISTS operator_receipts (
                alert_id TEXT PRIMARY KEY REFERENCES runtime_alerts(id),
                received_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

    def acknowledge(self, alert_id, code):
        """Log one verified operator receipt. Never change delivery, stop or recovery state."""
        with self.connection() as db, db:
            return db.execute("""INSERT OR IGNORE INTO operator_receipts(alert_id)
                SELECT id FROM runtime_alerts WHERE id=? AND code=? AND delivered=1""",
                              (alert_id, code)).rowcount == 1

    @contextmanager
    def connection(self):
        if isinstance(self.path, sqlite3.Connection):
            yield self.path
        else:
            with closing(sqlite3.connect(self.path)) as db:
                yield db

    def record(self, status):
        if status not in FAILURES and status not in {"ready","outside_core_session"}:
            status = "runtime_exception"
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            if status in FAILURES:
                db.execute("UPDATE runtime_alerts SET active=0 WHERE active=1 AND code<>?", (status,))
                row = db.execute("SELECT id FROM runtime_alerts WHERE active=1 AND code=?", (status,)).fetchone()
                if row:
                    db.execute("UPDATE runtime_alerts SET occurrences=occurrences+1 WHERE id=?", row)
                else:
                    db.execute("INSERT INTO runtime_alerts(id,code,active) VALUES(?,?,1)", (uuid4().hex,status))
            else:
                db.execute("UPDATE runtime_alerts SET active=0 WHERE active=1")

    def deliver(self, send):
        """Retry pending alerts; sender must acknowledge True and honor stable IDs."""
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT id,code FROM runtime_alerts WHERE delivered=0 ORDER BY rowid").fetchall()
            count = 0
            for alert_id, code in rows:
                try:
                    acknowledged = send({"alert_id":alert_id,"code":code})
                except Exception:
                    continue
                if acknowledged is True:
                    db.execute("UPDATE runtime_alerts SET delivered=1 WHERE id=?", (alert_id,))
                    count += 1
            return count
