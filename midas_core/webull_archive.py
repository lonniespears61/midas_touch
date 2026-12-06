"""Read-only Webull archive bridge. No order methods or paid fallback."""
from datetime import datetime, timezone
from midas_core.market_archive import minute, cutoff

def recover_spy_bars(archive, fetch_history, expected_minutes, *, now=None):
    """Reuse a single history response for all requested missing SPY bars.

    fetch_history is the existing Jones adapter bound to local credentials.
    Option coverage remains unverified; historical bars are not quote snapshots.
    """
    now = now or datetime.now(timezone.utc)
    archive.prune(now)
    expected = {minute(t) for t in expected_minutes
                if cutoff(now) <= minute(t) <= now.astimezone(timezone.utc).isoformat()}
    present = {row[0] for row in archive.db.execute("SELECT minute FROM candles")}
    missing = expected - present
    if not missing:
        return {"requests": 0, "recovered": 0, "missing": []}
    bars = {}
    for row in fetch_history():
        ts = minute(row["timestamp"])
        if ts in missing:
            if ts in bars:
                raise ValueError("Duplicate historical bar")
            bars[ts] = row
    for ts, row in sorted(bars.items()):
        archive.record(ts, row, {}, (), universe_verified=False, now=now)
    return {"requests": 1, "recovered": len(bars), "missing": sorted(missing - bars.keys())}
