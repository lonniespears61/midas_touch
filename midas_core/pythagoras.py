"""Pi: deterministic, versioned measurements over identified input snapshots."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import isfinite


def utc(stamp):
    if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        raise ValueError("Expected an offset-aware datetime")
    return stamp.astimezone(timezone.utc)


@dataclass(frozen=True)
class Snapshot:
    """Identity covers ordered inputs, instrument, session and source revision.

    observed_at is the last input event; available_at includes receipt latency.
    """
    input_id: str
    observed_at: datetime
    available_at: datetime
    as_of: datetime

    def __post_init__(self):
        if not self.input_id.strip() or utc(self.available_at) < utc(self.observed_at):
            raise ValueError("Invalid snapshot identity or availability")
        utc(self.as_of)


@dataclass(frozen=True)
class Measurement:
    snapshot: Snapshot
    formula: str
    units: str
    value: object
    status: str


def _result(snapshot, formula, units, value, status="ready"):
    if utc(snapshot.available_at) > utc(snapshot.as_of):
        return Measurement(snapshot, formula, units, None, "input_not_available")
    return Measurement(snapshot, formula, units, value, status)


def ema_series(values, length):
    """SMA seed and recurrence retained from the Midas BOAZ candidate module."""
    if type(length) is not int or length < 1:
        raise ValueError("EMA length must be a positive integer")
    result = [None] * len(values)
    if len(values) < length:
        return result
    current = sum(values[:length]) / length
    result[length - 1] = current
    weight = 2 / (length + 1)
    for index in range(length, len(values)):
        current += weight * (values[index] - current)
        result[index] = current
    return result


def macd_series(values):
    fast, slow = ema_series(values, 12), ema_series(values, 26)
    line = [None if b is None else a - b for a, b in zip(fast, slow)]
    signal = [None] * min(25, len(values)) + ema_series(line[25:], 9)
    histogram = [None if b is None else a - b for a, b in zip(line, signal)]
    return line, signal, histogram


def ema(values, length, snapshot):
    if not all(isfinite(x) for x in values):
        raise ValueError("Nonfinite series")
    series = ema_series(values, length)
    last = series[-1] if series else None
    return _result(snapshot, f"ema.sma_seed.{length}.v1", "price", last,
                   "warmup" if last is None else "ready")


def macd(values, snapshot):
    if not all(isfinite(x) for x in values):
        raise ValueError("Nonfinite series")
    series = macd_series(values)
    ready = len(values) >= 34
    return _result(snapshot, "macd.12_26_9.sma_seed.v1", "price",
                   tuple(row[-1] for row in series) if ready else None,
                   "ready" if ready else "warmup")


def _prices(start, end):
    prices = Decimal(str(start)), Decimal(str(end))
    if not all(p.is_finite() and p > 0 for p in prices):
        raise ValueError("Endpoints must be finite positive prices")
    return prices


def endpoint_return(start, end, unit, snapshot):
    scales = {"fraction": 1, "percent": 100, "basis_points": 10000}
    if unit not in scales:
        raise ValueError("Unknown return unit")
    start, end = _prices(start, end)
    return _result(snapshot, "endpoint.simple.v1", unit, (end-start)*scales[unit]/start)


def direction_success(prediction, start, end):
    direction = prediction["direction"]
    band = prediction.get("steady_band_percent")
    if direction in {"unclear", "no prediction"} or (direction == "hold steady" and band is None):
        return None
    tolerance = Decimal(str(band if band is not None else 0))
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError("Invalid steady band percent")
    start, end = _prices(start, end)
    delta = (end-start)*100
    limit = start*tolerance
    observed = "up" if delta > limit else "down" if delta < -limit else "hold steady"
    return direction == observed


def grade_direction(prediction, start, end, snapshot):
    success = direction_success(prediction, start, end)
    return _result(snapshot, "direction.percent_band.v1", "boolean", success,
                   "ungraded" if success is None else "ready")


def completed_bar(candles, minutes, snapshot):
    """Aggregate one wall-clock bucket of ordered, start-stamped minute bars."""
    if minutes not in (1, 3, 5) or type(minutes) is not int:
        raise ValueError("Supported intervals are 1, 3 and 5 minutes")
    formula = f"ohlcv.completed.{minutes}m.v1"
    units = "OHLC in source price units, volume in source quantity units"
    if len(candles) != minutes:
        return _result(snapshot, formula, units, None, "incomplete_bucket")
    starts = [datetime.fromisoformat(row["timestamp"]) for row in candles]
    first = starts[0]
    timestamps = [utc(t) for t in starts]
    if (first.minute % minutes or first.second or first.microsecond or
            any(t != timestamps[0] + timedelta(minutes=i) for i, t in enumerate(timestamps))):
        return _result(snapshot, formula, units, None, "incomplete_bucket")
    if timestamps[-1] > utc(snapshot.observed_at):
        raise ValueError("Observation timestamp precedes the final source bar")
    end = timestamps[-1] + timedelta(minutes=1)
    if end > utc(snapshot.available_at):
        raise ValueError("A completed bar cannot be available before its end")
    for row in candles:
        o, h, l, c, v = (row[k] for k in ("open", "high", "low", "close", "volume"))
        if not all(isfinite(x) for x in (o,h,l,c,v)) or not 0 < l <= min(o,c) <= max(o,c) <= h or v < 0:
            raise ValueError("Invalid OHLCV")
    bar = aggregate_ohlcv(candles)
    bar["end"] = end.isoformat()
    return _result(snapshot, formula, units, bar)


def aggregate_ohlcv(rows):
    """Reduction for a nonempty bucket whose eligibility the caller has checked."""
    return {
        "timestamp": rows[0]["timestamp"],
        "open": rows[0]["open"],
        "high": max(row["high"] for row in rows),
        "low": min(row["low"] for row in rows),
        "close": rows[-1]["close"],
        "volume": sum(row["volume"] for row in rows),
    }
