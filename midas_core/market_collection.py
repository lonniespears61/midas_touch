"""Provider-neutral read-only collection; caller supplies exchange calendar."""
from dataclasses import dataclass
from datetime import datetime, timezone
from midas_core.market_archive import minute, cutoff

@dataclass(frozen=True)
class MinuteSnapshot:
    timestamp: str
    candle: dict | None
    quotes: dict
    expected_contracts: tuple
    universe_verified: bool = False

def collect(archive, provider, timestamp, *, now=None):
    now = now or datetime.now(timezone.utc)
    ts = minute(timestamp)
    if ts < cutoff(now) or ts > now.astimezone(timezone.utc).isoformat():
        raise ValueError("Outside archive window")
    snapshot = provider.read_minute(ts)
    if minute(snapshot.timestamp) != ts:
        raise ValueError("Provider minute mismatch")
    return archive.record(ts, snapshot.candle, snapshot.quotes,
                          snapshot.expected_contracts,
                          universe_verified=snapshot.universe_verified, now=now)

def recover(archive, provider, expected_minutes, *, now=None, max_minutes=390):
    """One bounded pass; failures remain gaps. No paid fallback."""
    now = now or datetime.now(timezone.utc)
    if max_minutes < 1:
        raise ValueError("Positive recovery limit required")
    archive.prune(now)
    expected = sorted({minute(t) for t in expected_minutes
                       if cutoff(now) <= minute(t) <= now.astimezone(timezone.utc).isoformat()})
    gaps = archive.gaps(expected)
    failures = []
    for ts in gaps[:max_minutes]:
        try:
            collect(archive, provider, ts, now=now)
        except Exception as exc:
            failures.append((ts, type(exc).__name__))
    return {"attempted": min(len(gaps), max_minutes),
            "remaining": archive.gaps(expected), "failures": failures}

def read_for_ben(archive, expected_minutes, *, now=None):
    """Return complete minutes only, plus explicit exclusions."""
    now = now or datetime.now(timezone.utc)
    import json
    expected = sorted({minute(t) for t in expected_minutes
                       if cutoff(now) <= minute(t) <= now.astimezone(timezone.utc).isoformat()})
    excluded = set(archive.gaps(expected))
    rows = []
    for ts in expected:
        if ts in excluded:
            continue
        candle = archive.db.execute("SELECT payload FROM candles WHERE minute=?", (ts,)).fetchone()
        if candle is None:
            excluded.add(ts)
            continue
        quotes = {k: json.loads(v) for k,v in archive.db.execute(
            "SELECT contract,payload FROM quotes WHERE minute=?", (ts,))}
        rows.append(MinuteSnapshot(ts, json.loads(candle[0]), quotes, tuple(sorted(quotes)), True))
    return rows, sorted(excluded)
