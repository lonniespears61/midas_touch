"""Independent live archive scheduler; no trading calls."""
import json
from datetime import datetime, timezone, timedelta
from midas_core.archive_live_cycle import capture_quotes, finalize_candle

class LiveArchiveRuntime:
    def __init__(self, archive, discover, read_quotes, read_bars, is_session_minute):
        self.archive=archive
        self.discover=discover
        self.read_quotes=read_quotes
        self.read_bars=read_bars
        self.is_session_minute=is_session_minute
        self.last_attempt=None
        self.archive.db.execute('CREATE TABLE IF NOT EXISTS pending_capture (minute TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        self.pending={k:json.loads(v) for k,v in self.archive.db.execute('SELECT minute,payload FROM pending_capture')}
        if self.pending:
            self.last_attempt=datetime.fromisoformat(max(self.pending))
        self.prune_day=None

    def tick(self, now=None):
        now=now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Aware clock required")
        now=now.astimezone(timezone.utc)
        target=now.replace(second=0,microsecond=0)
        ts=target.isoformat()
        report={"captured":None,"finalized":[],"errors":[]}
        if self.prune_day != now.date():
            self.archive.prune(now)
            self.prune_day=now.date()
        if self.is_session_minute(target) and (self.last_attempt is None or target>self.last_attempt):
            self.last_attempt=target
            try:
                contracts, verified=self.discover(ts)
                capture=capture_quotes(self.archive,ts,contracts,verified,self.read_quotes,now=now)
                with self.archive.db:
                    self.archive.db.execute('INSERT OR REPLACE INTO pending_capture VALUES (?,?)',(ts,json.dumps(capture)))
                self.pending[ts]=capture
                report["captured"]=capture
            except Exception as exc:
                report["errors"].append(("capture",type(exc).__name__))
        closed={t for t in self.pending if t<ts}
        if closed:
            try:
                from midas_core.market_archive import minute
                bars={}
                for row in self.read_bars():
                    key=minute(row["timestamp"])
                    if key in closed:
                        if key in bars:
                            raise ValueError("Duplicate candle")
                        bars[key]=row
                for key,row in sorted(bars.items()):
                    complete=finalize_candle(self.archive,self.pending[key],row,now=now)
                    with self.archive.db:
                        self.archive.db.execute('DELETE FROM pending_capture WHERE minute=?',(key,))
                    del self.pending[key]
                    report["finalized"].append((key,complete))
            except Exception as exc:
                report["errors"].append(("finalize",type(exc).__name__))
        expired=(target-timedelta(days=1)).isoformat()
        for key in list(self.pending):
            if key<expired:
                with self.archive.db:
                    self.archive.db.execute('DELETE FROM pending_capture WHERE minute=?',(key,))
                del self.pending[key]
        return report
