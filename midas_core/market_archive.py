"""Raw SPY archive; no broker calls or derived metrics."""
import calendar
import json
import sqlite3
from datetime import datetime, timezone

def minute(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.second or dt.microsecond:
        raise ValueError("Expected timezone-aware minute boundary")
    return dt.astimezone(timezone.utc).isoformat()

def cutoff(now):
    if now.tzinfo is None:
        raise ValueError("Expected aware clock")
    now = now.astimezone(timezone.utc)
    year, month = divmod(now.year * 12 + now.month - 1 - 6, 12)
    month += 1
    return now.replace(year=year, month=month,
                       day=min(now.day, calendar.monthrange(year, month)[1])).isoformat()

class MarketArchive:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS candles (
            minute TEXT PRIMARY KEY, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS quotes (
            minute TEXT NOT NULL, contract TEXT NOT NULL,
            payload TEXT NOT NULL, PRIMARY KEY(minute, contract));
        CREATE TABLE IF NOT EXISTS pending_capture (minute TEXT PRIMARY KEY, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS coverage (
            minute TEXT PRIMARY KEY, complete INTEGER NOT NULL,
            reason TEXT NOT NULL);
        """)

    def record(self, timestamp, candle, quotes, expected_contracts,
               *, universe_verified=False, now=None, pending_capture=False):
        ts = minute(timestamp)
        now = now or datetime.now(timezone.utc)
        if ts < cutoff(now) or ts > now.astimezone(timezone.utc).isoformat():
            raise ValueError("Minute outside retention window")
        expected = set(expected_contracts)
        quotes = dict(quotes)
        if set(quotes) - expected:
            raise ValueError("Unexpected contract")
        with self.db:
            if candle is not None:
                if any(candle.get(k) is None for k in ("open","high","low","close","volume")):
                    raise ValueError("Incomplete candle")
                self.db.execute("INSERT OR REPLACE INTO candles VALUES (?,?)",
                                (ts, json.dumps(candle, allow_nan=False)))
            for contract, quote in quotes.items():
                self.db.execute("INSERT OR REPLACE INTO quotes VALUES (?,?,?)",
                                (ts, contract, json.dumps(quote, allow_nan=False)))
            stored = dict(self.db.execute("SELECT contract,payload FROM quotes WHERE minute=?", (ts,)))
            valid = {k for k,v in stored.items() if all(json.loads(v).get(f) is not None
                     for f in ("bid","ask","quote_timestamp"))}
            has_candle = self.db.execute("SELECT 1 FROM candles WHERE minute=?", (ts,)).fetchone()
            complete = bool(universe_verified and expected and expected <= valid and has_candle)
            reason = "" if complete else "Incomplete or unverified coverage"
            self.db.execute("INSERT OR REPLACE INTO coverage VALUES (?,?,?)",
                            (ts, int(complete), reason))
            if pending_capture:
                payload = dict(minute=ts, expected_contracts=sorted(expected), universe_verified=universe_verified, missing=sorted(expected-valid), complete=complete)
                self.db.execute('INSERT OR REPLACE INTO pending_capture VALUES (?,?)', (ts,json.dumps(payload)))
        return complete

    def gaps(self, expected_minutes):
        return [ts for ts in map(minute, expected_minutes)
                if self.db.execute("SELECT complete FROM coverage WHERE minute=?", (ts,)).fetchone() != (1,)]

    def prune(self, now=None):
        boundary = cutoff(now or datetime.now(timezone.utc))
        with self.db:
            for table in ("candles", "quotes", "coverage", "pending_capture"):
                self.db.execute(f"DELETE FROM {table} WHERE minute < ?", (boundary,))

    def close(self):
        self.db.close()
