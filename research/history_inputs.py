"""Read-only connection from verified mapped OHLCV exports to Pi.
No scanner, broker reads, order authority, or reserved-data acquisition.
"""
import csv
import hashlib
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from research.shared_probability import Close, Market, Session, MINUTE, utc

FIELDS = {'bar_start_utc', 'bar_end_utc', 'bar_start_et', 'symbol', 'instrument_id',
          'session', 'open', 'high', 'low', 'close', 'volume'}


@dataclass(frozen=True)
class Identity:
    """Caller-verified dated mapping, not ownership or a ticker-only match."""
    symbol: str
    provider_id: str
    first_day: date
    last_day: date
    feed: str
    stable_id: str
    asset_class: str = 'equity'

    def market(self, kind):
        return Market(self.stable_id, self.asset_class, self.feed, 'minute_close', kind)


def mapped_sessions(path, expected_sha256, identities, windows, cutoff):
    """Read an already-authorized, mapped WP2A-format development CSV.

    windows maps (Eastern date, session kind) to verified aware session bounds.
    No inference of session calendar, mapping, adjustment or data entitlement.
    Availability is bar end for historical replay only. Never use as live receipt.
    Reject unapproved dates, mismatched source identity and malformed rows.
    """
    path = Path(path)
    cutoff = utc(cutoff)
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise ValueError('Expected independently verified export digest')
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected_sha256.lower():
        raise ValueError('Export digest mismatch')
    index = defaultdict(list)
    for m in identities:
        if m.first_day > m.last_day or not m.symbol or not m.provider_id:
            raise ValueError('Invalid dated identity')
        index[m.symbol, m.provider_id].append(m)
    groups = defaultdict(list)
    with path.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if not FIELDS.issubset(reader.fieldnames or []):
            raise ValueError('Missing mapped export fields')
        for row in reader:
            start = utc(datetime.fromisoformat(row['bar_start_utc']))
            end = utc(datetime.fromisoformat(row['bar_end_utc']))
            et = datetime.fromisoformat(row['bar_start_et'])
            day = et.date()
            kind = row['session']
            if utc(et) != start or end-start != MINUTE or end > cutoff:
                raise ValueError('Invalid interval or outside development cutoff')
            if start.second or start.microsecond:
                raise ValueError('Not a minute boundary')
            bounds = windows.get((day, kind))
            if bounds is None:
                raise ValueError('Session not authorized')
            opening, closing = map(utc, bounds)
            if not opening <= start < end <= closing <= cutoff:
                raise ValueError('Invalid session coverage')
            matching = [m for m in index[row['symbol'],row['instrument_id']]
                        if m.first_day <= day <= m.last_day]
            if len(matching) != 1:
                raise ValueError('Missing or ambiguous dated instrument mapping')
            try:
                o,h,l,c,v = (Decimal(row[k]) for k in ('open','high','low','close','volume'))
                if not all(x.is_finite() for x in (o,h,l,c,v)) or not 0 < l <= min(o,c) <= max(o,c) <= h or v <= 0:
                    raise ValueError('Invalid OHLCV')
            except (InvalidOperation, TypeError) as exc:
                raise ValueError('Invalid OHLCV') from exc
            market = matching[0].market(kind)
            groups[market,opening,closing].append(Close(end,end,float(c)))
    result = []
    for (market,start,end), closes in groups.items():
        s = Session(market,start,end,tuple(sorted(closes,key=lambda b:b.end)))
        list(s.segments(cutoff))  # reject duplicate times and invalid prices; preserve gaps
        result.append(s)
    return sorted(result,key=lambda s:(s.start,s.market.instrument_id,s.market.session_kind))


def candidate_status(price, previous_regular_close, public_float, *,
                     as_of, price_available, close_available, float_available,
                     previous_session_verified, public_float_verified):
    """Check supplied scanner evidence only; does not scan or recommend orders.

    The caller authenticates the last regular-session reference close, public
    float definition, currency (USD), current price and effective-date validity.
    A missing or later-known fact is insufficient evidence, not a zero value.
    """
    now = utc(as_of)
    if previous_session_verified is not True or public_float_verified is not True:
        return 'insufficient_evidence'
    if any(t is None for t in (price_available,close_available,float_available)):
        return 'insufficient_evidence'
    if any(utc(t)>now for t in (price_available,close_available,float_available)):
        return 'insufficient_evidence'
    if type(public_float) is not int or public_float <= 0:
        return 'insufficient_evidence'
    try:
        p,ref = Decimal(str(price)),Decimal(str(previous_regular_close))
        if not all(x.is_finite() and x>0 for x in (p,ref)):
            return 'insufficient_evidence'
    except (InvalidOperation,TypeError):
        return 'insufficient_evidence'
    return 'eligible_for_research' if p<Decimal('4') and public_float<=1_000_000 and p>=ref*Decimal('1.20') else 'outside_criteria'
