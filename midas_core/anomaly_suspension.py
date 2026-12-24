"""Paper-entry suspension ledger; closing existing positions remains permitted."""
import sqlite3
from contextlib import closing
from datetime import timedelta
from midas_core.session_calendar import ET, session_hours

class AnomalySuspension:
    def __init__(self, database_path, *, verify_owner=None):
        self.database_path = database_path
        self.verify_owner = verify_owner
        with closing(sqlite3.connect(database_path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS warren_anomalies (event_id TEXT PRIMARY KEY, observed TEXT NOT NULL, through_day TEXT NOT NULL, manual INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS warren_releases (event_id TEXT PRIMARY KEY, authorization TEXT NOT NULL, released TEXT NOT NULL)")

            db.execute("CREATE TABLE IF NOT EXISTS warren_resets (id INTEGER PRIMARY KEY, through_row INTEGER NOT NULL, authorization TEXT NOT NULL, released TEXT NOT NULL)")

    @staticmethod
    def _day(now):
        if now.utcoffset() is None:
            raise ValueError("Aware clock required")
        return now.astimezone(ET).date()

    def record(self, event_id, now, *, pattern_identified=False):
        if not isinstance(event_id, str) or not event_id.strip() or type(pattern_identified) is not bool:
            raise ValueError("Valid anomaly identity and pattern evidence required")
        day = self._day(now)
        with closing(sqlite3.connect(self.database_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM warren_anomalies WHERE event_id=?", (event_id,)).fetchone():
                return
            count = db.execute("SELECT COUNT(*) FROM warren_anomalies WHERE rowid > COALESCE((SELECT MAX(through_row) FROM warren_resets),0)").fetchone()[0] + 1
            remaining = count
            while remaining:
                day += timedelta(days=1)
                if session_hours(day):
                    remaining -= 1
            db.execute("INSERT INTO warren_anomalies VALUES (?,?,?,?)",
                       (event_id, now.isoformat(), day.isoformat(), int(count >= 4 and not pattern_identified)))

    def authorize(self, event_id, now, *, authorization):
        """Release and reset only after trusted owner verification."""
        self._day(now)
        if not isinstance(authorization, str) or not authorization.strip():
            raise ValueError("Recorded owner authorization required")
        if self.verify_owner is None or self.verify_owner(event_id, authorization) is not True:
            raise PermissionError("Authenticated owner authorization required")
        with closing(sqlite3.connect(self.database_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = db.execute("SELECT rowid,event_id FROM warren_anomalies ORDER BY rowid DESC LIMIT 1").fetchone()
            if latest is None or latest[1] != event_id:
                raise ValueError("Authorization must identify latest anomaly")
            if db.execute("SELECT 1 FROM warren_resets WHERE through_row>=?", (latest[0],)).fetchone():
                raise ValueError("Anomaly already reset")
            db.execute("INSERT INTO warren_resets (through_row,authorization,released) VALUES (?,?,?)",
                       (latest[0], authorization, now.isoformat()))
            db.execute("INSERT OR IGNORE INTO warren_releases SELECT event_id,?,? FROM warren_anomalies WHERE manual=1 AND rowid<=?",
                       (authorization, now.isoformat(), latest[0]))

    def entry_block_reason(self, now):
        day = self._day(now).isoformat()
        with closing(sqlite3.connect(self.database_path)) as db, db:
            if db.execute("SELECT 1 FROM warren_anomalies a WHERE manual=1 AND NOT EXISTS (SELECT 1 FROM warren_releases r WHERE r.event_id=a.event_id)").fetchone():
                return "manual_anomaly_authorization_required"
            if db.execute("SELECT 1 FROM warren_anomalies WHERE through_day>=? AND rowid > COALESCE((SELECT MAX(through_row) FROM warren_resets),0)", (day,)).fetchone():
                return "anomaly_research_suspension"
        return None
