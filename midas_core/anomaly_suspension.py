"""Paper-entry suspension ledger; closing existing positions remains permitted."""
import sqlite3
from datetime import timedelta
from midas_core.session_calendar import ET, session_hours

class AnomalySuspension:
    def __init__(self, database_path):
        self.database_path = database_path
        with sqlite3.connect(database_path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS warren_anomalies (event_id TEXT PRIMARY KEY, observed TEXT NOT NULL, through_day TEXT NOT NULL, manual INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS warren_releases (event_id TEXT PRIMARY KEY, authorization TEXT NOT NULL, released TEXT NOT NULL)")

    @staticmethod
    def _day(now):
        if now.utcoffset() is None:
            raise ValueError("Aware clock required")
        return now.astimezone(ET).date()

    def record(self, event_id, now, *, pattern_identified=False):
        if not isinstance(event_id, str) or not event_id.strip() or type(pattern_identified) is not bool:
            raise ValueError("Valid anomaly identity and pattern evidence required")
        day = self._day(now)
        with sqlite3.connect(self.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM warren_anomalies WHERE event_id=?", (event_id,)).fetchone():
                return
            count = db.execute("SELECT COUNT(*) FROM warren_anomalies").fetchone()[0] + 1
            remaining = count
            while remaining:
                day += timedelta(days=1)
                if session_hours(day):
                    remaining -= 1
            db.execute("INSERT INTO warren_anomalies VALUES (?,?,?,?)",
                       (event_id, now.isoformat(), day.isoformat(), int(count >= 4 and not pattern_identified)))

    def authorize(self, event_id, now, *, authorization):
        """Caller must authenticate Lonnie before invoking this method."""
        self._day(now)
        if not isinstance(authorization, str) or not authorization.strip():
            raise ValueError("Recorded owner authorization required")
        with sqlite3.connect(self.database_path) as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM warren_anomalies WHERE event_id=? AND manual=1", (event_id,)).fetchone():
                raise ValueError("No matching manual hold")
            db.execute("INSERT INTO warren_releases VALUES (?,?,?)", (event_id, authorization, now.isoformat()))

    def entry_block_reason(self, now):
        day = self._day(now).isoformat()
        with sqlite3.connect(self.database_path) as db:
            if db.execute("SELECT 1 FROM warren_anomalies a WHERE manual=1 AND NOT EXISTS (SELECT 1 FROM warren_releases r WHERE r.event_id=a.event_id)").fetchone():
                return "manual_anomaly_authorization_required"
            if db.execute("SELECT 1 FROM warren_anomalies WHERE through_day>=?", (day,)).fetchone():
                return "anomaly_research_suspension"
        return None
