"""Offline durable policy state; not wired to broker. Caller verifies exchange calendar and identity."""
import sqlite3
import json
from dataclasses import asdict
from decimal import Decimal
from datetime import datetime, timezone, date
from daily_policy_reference import Policy

class PolicyStore:
    def __init__(self, path, *, calendar=None, clock=None):
        if calendar is None:
            from daily_policy_calendar import ExchangeCalendar
            calendar = ExchangeCalendar()
        self.calendar = calendar
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS policy_events (seq INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS suspended_sessions (session TEXT PRIMARY KEY)")

    @staticmethod
    def _state(db):
        row = db.execute("SELECT state FROM policy_events ORDER BY seq DESC LIMIT 1").fetchone()
        if not row:
            return Policy()
        data = json.loads(row[0])
        data["target"] = Decimal(data["target"])
        return Policy(**data)

    def read(self):
        with sqlite3.connect(self.path) as db:
            return self._state(db)

    def apply(self, event_id, kind, **payload):
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("Event identity required")
        encoded = json.dumps(payload, sort_keys=True)
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT kind,payload FROM policy_events WHERE event_id=?", (event_id,)).fetchone()
            state = self._state(db)
            if previous:
                if previous != (kind, encoded):
                    raise ValueError("Conflicting event identity")
                return state
            if kind == "anomaly" and type(payload.get("pattern_identified")) is bool:
                session = payload.get('session')
                if self.calendar is None or not isinstance(session, str) or not self.calendar.is_session(session):
                    raise ValueError('Anomaly requires verified exchange session')
                if date.fromisoformat(session).isoformat() != session:
                    raise ValueError('Noncanonical session')
                state = state.anomaly(pattern_identified=payload['pattern_identified'])
            elif kind == "research" and type(payload.get("continuing_risk")) is bool:
                state = state.complete_research(**payload)
            elif kind == "session":
                session = payload.get("session")
                if self.calendar is None or not isinstance(session, str) or not self.calendar.is_session(session):
                    raise ValueError("Verified exchange session required")
                if date.fromisoformat(session).isoformat() != session:
                    raise ValueError("Noncanonical session")
                close = self.calendar.session_close(session)
                now = self.clock()
                if close.tzinfo is None or now.tzinfo is None or now < close:
                    raise ValueError("Session has not closed")
                row = db.execute("SELECT payload FROM policy_events WHERE kind='anomaly' ORDER BY seq DESC LIMIT 1").fetchone()
                anchor = json.loads(row[0]).get("session") if row else None
                if not anchor or session <= anchor:
                    raise ValueError("Session must follow recorded anomaly")
                if state.remaining_sessions == 0:
                    raise ValueError("No suspension to serve")
                db.execute("INSERT INTO suspended_sessions VALUES (?)", (session,))
                state = state.complete_suspended_session()
            else:
                raise ValueError("Unsupported event; manual release not implemented")
            data = asdict(state)
            data["target"] = str(state.target)
            db.execute("INSERT INTO policy_events(event_id,kind,payload,state) VALUES (?,?,?,?)", (event_id,kind,encoded,json.dumps(data,sort_keys=True)))
            return state
