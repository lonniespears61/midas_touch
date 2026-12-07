"""Durable, idempotent paper-only Midas workflow coordinator."""
import json
import sqlite3
from datetime import datetime, timezone


class PaperOrchestrator:
    def __init__(self, database_path):
        self.database_path = database_path
        self.db = sqlite3.connect(database_path)
        self.db.execute("""create table if not exists events(
            id text primary key, stage text not null, payload text not null,
            status text not null, attempts integer not null default 0,
            updated_at text not null, error text)""")
        self.db.commit()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def enqueue(self, event_id, stage, payload):
        now=datetime.now(timezone.utc).isoformat()
        self.db.execute("insert or ignore into events(id,stage,payload,status,updated_at) values(?,?,?,?,?)",
                        (event_id,stage,json.dumps(payload,sort_keys=True),"pending",now))
        self.db.commit()

    def pending(self):
        rows=self.db.execute("select id,stage,payload,attempts from events where status in ('pending','retry') order by updated_at,id")
        return [{"id":r[0],"stage":r[1],"payload":json.loads(r[2]),"attempts":r[3]} for r in rows]

    def complete(self, event_id):
        self._set(event_id,"complete",None)

    def fail(self, event_id, error, max_attempts=3):
        with self.db:
            cur = self.db.execute(
                "UPDATE events SET status=CASE WHEN attempts+1 < ? THEN 'retry' ELSE 'failed' END, "
                "attempts=attempts+1,error=?,updated_at=? WHERE id=? AND status='running'",
                (max_attempts, str(error), datetime.now(timezone.utc).isoformat(), event_id))
            if cur.rowcount != 1:
                raise ValueError("Only a running event can fail")

    def _set(self,event_id,status,error):
        with self.db:
            cur = self.db.execute(
                "UPDATE events SET status=?,error=?,updated_at=? WHERE id=? AND status='running'",
                (status,error,datetime.now(timezone.utc).isoformat(),event_id))
            if cur.rowcount != 1:
                raise ValueError("Only a running event can complete")

    def claim_next(self, stages, *, exclusive=False, event_id=None):
        """Atomically claim one pending event from explicitly supported stages."""
        stages = tuple(stages)
        if not stages:
            return None
        placeholders = ",".join("?" for _ in stages)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if exclusive and self.db.execute("SELECT 1 FROM events WHERE status IN ('running','reconcile') LIMIT 1").fetchone():
                return None
            row = self.db.execute(
                "SELECT id,stage,payload,attempts FROM events "
                "WHERE status IN ('pending','retry') AND stage IN (" + placeholders +
                ") AND (? IS NULL OR id=?) ORDER BY updated_at,id LIMIT 1", (*stages,event_id,event_id)).fetchone()
            if row is None:
                return None
            self.db.execute("UPDATE events SET status='running',updated_at=? WHERE id=?",
                            (datetime.now(timezone.utc).isoformat(), row[0]))
            return {"id": row[0], "stage": row[1], "payload": json.loads(row[2]), "attempts": row[3]}

    def interrupted(self):
        """Inspect claimed events; never automatically replay them on startup."""
        rows = self.db.execute(
            "SELECT id,stage,payload,attempts FROM events WHERE status='running' ORDER BY id")
        return [{"id": r[0], "stage": r[1], "payload": json.loads(r[2]), "attempts": r[3]} for r in rows]

    def recover_claim(self, event_id):
        """After exclusive shutdown/reconciliation, complete or quarantine a claim."""
        status = "reconcile"
        with self.db:
            cur = self.db.execute(
                "UPDATE events SET status=?,updated_at=? WHERE id=? AND status='running'",
                (status, datetime.now(timezone.utc).isoformat(), event_id))
            if cur.rowcount != 1:
                raise ValueError("Event is not an interrupted claim")

    def unresolved_claims(self):
        """Return all claims requiring recovery or reconciliation."""
        rows = self.db.execute(
            "SELECT id,stage,status FROM events WHERE status IN ('running','reconcile') ORDER BY id")
        return [{"id": r[0], "stage": r[1], "status": r[2]} for r in rows]

    def resolve_reconciled(self, event_id, *, outcome, actor, evidence):
        from midas_core.recovery_lock import exclusive_operation
        with exclusive_operation(self.database_path):
            return self._resolve_reconciled(event_id, outcome=outcome, actor=actor, evidence=evidence)

    def _resolve_reconciled(self, event_id, *, outcome, actor, evidence):
        """Explicit recovery after exclusive shutdown and authoritative reconciliation.

        Never requeue an uncertain side effect. A new decision requires a new event.
        """
        if outcome not in ("confirmed_complete", "confirmed_no_effect"):
            raise ValueError("Explicit confirmed outcome required")
        if not all(isinstance(v, str) and v.strip() for v in (actor, evidence)):
            raise ValueError("Actor and reconciliation evidence required")
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("""CREATE TABLE IF NOT EXISTS event_resolution_audit (
                event_id TEXT PRIMARY KEY, outcome TEXT NOT NULL,
                actor TEXT NOT NULL, evidence TEXT NOT NULL, resolved_at TEXT NOT NULL)""")
            cur = self.db.execute(
                "UPDATE events SET status='complete',updated_at=? WHERE id=? AND status='reconcile'",
                (now, event_id))
            if cur.rowcount != 1:
                raise ValueError("Event is not quarantined")
            self.db.execute("INSERT INTO event_resolution_audit VALUES (?,?,?,?,?)",
                            (event_id, outcome, actor, evidence, now))
