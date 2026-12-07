"""Compose read-only data sources without treating unknown coverage as complete."""
from midas_core.market_collection import MinuteSnapshot
from midas_core.market_archive import minute
from midas_core.archive_quote_validation import filter_quotes

class ArchiveProvider:
    def __init__(self, read_bars, discover_contracts, read_quotes):
        self.read_bars = read_bars
        self.discover_contracts = discover_contracts
        self.read_quotes = read_quotes

    def read_minute(self, timestamp):
        ts = minute(timestamp)
        contracts, verified = self.discover_contracts(ts)
        contracts = tuple(sorted(set(contracts)))
        result = self.read_quotes(contracts)
        quotes = filter_quotes(result["quotes"], ts)
        bars = [b for b in self.read_bars() if minute(b["timestamp"]) == ts]
        if len(bars) > 1:
            raise ValueError("Duplicate source candles")
        return MinuteSnapshot(ts, bars[0] if bars else None, quotes,
                              contracts, verified is True)
