"""Durable, idempotent paper-only Midas workflow coordinator."""
import json
import sqlite3
from datetime import datetime, timezone


class PaperOrchestrator:
    def __init__(self, database_path):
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
        current=self.db.execute("select attempts from events where id=?",(event_id,)).fetchone()
        if not current: raise KeyError(event_id)
        status="retry" if current[0]+1 < max_attempts else "failed"
        self.db.execute("update events set status=?,attempts=attempts+1,error=?,updated_at=? where id=?",
                        (status,str(error),datetime.now(timezone.utc).isoformat(),event_id)); self.db.commit()

    def _set(self,event_id,status,error):
        cur=self.db.execute("update events set status=?,error=?,updated_at=? where id=?",
                            (status,error,datetime.now(timezone.utc).isoformat(),event_id))
        if cur.rowcount != 1: raise KeyError(event_id)
        self.db.commit()
