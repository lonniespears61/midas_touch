"""Read-only archive scheduling primitives; exchange calendar supplied by caller."""
from collections import deque
from datetime import datetime, timezone, timedelta
from threading import Lock
from time import monotonic
from midas_core.market_collection import collect

class RequestBudget:
    def __init__(self, limit=30, archive_limit=25, clock=monotonic):
        if not 0 < archive_limit <= limit:
            raise ValueError("Invalid limits")
        self.limit, self.archive_limit, self.clock = limit, archive_limit, clock
        self.events = deque()
        self.lock = Lock()

    def acquire(self, *, archive=True):
        with self.lock:
            now = self.clock()
            while self.events and now-self.events[0][0] >= 60:
                self.events.popleft()
            if len(self.events) >= self.limit:
                return False
            if archive and sum(a for _,a in self.events) >= self.archive_limit:
                return False
            self.events.append((now,archive))
            return True

class ArchiveRuntime:
    def __init__(self, archive, provider, is_session_minute):
        self.archive, self.provider = archive, provider
        self.is_session_minute = is_session_minute
        self.last_attempt = None
        self.last_prune_day = None

    def tick(self, now=None):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Aware clock required")
        now = now.astimezone(timezone.utc)
        if self.last_prune_day != now.date():
            self.archive.prune(now)
            self.last_prune_day = now.date()
        target = now.replace(second=0,microsecond=0)-timedelta(minutes=1)
        if not self.is_session_minute(target) or (self.last_attempt is not None and target <= self.last_attempt):
            return None
        self.last_attempt = target
        try:
            complete = collect(self.archive,self.provider,target.isoformat(),now=now)
            return dict(minute=target.isoformat(),complete=complete)
        except Exception as exc:
            return dict(minute=target.isoformat(),complete=False,error=type(exc).__name__)
