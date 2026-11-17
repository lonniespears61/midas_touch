"""BOAZ-derived technical measurements for Ben to evaluate as candidates.

Adapted from Quinn's BOAZ indicators/signals implementation. These are
observations, not approved trading rules.
"""
import statistics

CANDIDATE_VERSION = "boaz-candidates-v1"
EMA_LENGTHS = (9, 21, 50, 100, 200)


def ema(values, length):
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


def macd(values):
    fast, slow = ema(values, 12), ema(values, 26)
    line = [None if a is None or b is None else a - b for a, b in zip(fast, slow)]
    ready = [value for value in line if value is not None]
    compact_signal = ema(ready, 9)
    signal = [None] * (len(line) - len(ready)) + compact_signal
    hist = [None if a is None or b is None else a - b for a, b in zip(line, signal)]
    return line, signal, hist


def _sign(value):
    return 1 if value is not None and value > 0 else (-1 if value is not None and value < 0 else 0)


def measure(bars, session_vwap):
    closes = [float(row["close"]) for row in bars]
    emas = {length: ema(closes, length) for length in EMA_LENGTHS}
    last_emas = {str(length): series[-1] for length, series in emas.items()}
    present = [last_emas[str(length)] for length in EMA_LENGTHS]
    stack = "insufficient"
    if all(value is not None for value in present):
        stack = "up" if all(a > b for a, b in zip(present, present[1:])) else (
            "down" if all(a < b for a, b in zip(present, present[1:])) else "mixed")

    _, _, histogram = macd(closes)
    macd_hist = histogram[-1] if histogram else None
    macd_change = None
    ready_hist = [value for value in histogram if value is not None]
    if len(ready_hist) >= 2:
        macd_change = ready_hist[-1] - ready_hist[-2]

    bollinger = {"direction": None, "width_percent": None, "speed_percent": None}
    if len(closes) >= 20:
        latest = closes[-20:]
        mid = sum(latest) / 20
        spread = statistics.stdev(latest)
        width = (4 * spread / mid * 100) if mid else None
        bollinger["width_percent"] = width
        if len(closes) >= 25:
            earlier = closes[-25:-5]
            prior_mid = sum(earlier) / 20
            prior_spread = statistics.stdev(earlier)
            prior_width = (4 * prior_spread / prior_mid * 100) if prior_mid else None
            bollinger["direction"] = mid - prior_mid
            if width is not None and prior_width:
                bollinger["speed_percent"] = (width / prior_width - 1) * 100

    votes = {
        "bollinger": _sign(bollinger["direction"]) if (bollinger["speed_percent"] or 0) > 0 else 0,
        "ema_stack": {"up": 1, "down": -1}.get(stack, 0),
        "vwap": _sign(closes[-1] - session_vwap) if session_vwap is not None else 0,
        "macd": _sign(macd_hist),
    }
    up, down = sum(value == 1 for value in votes.values()), sum(value == -1 for value in votes.values())
    direction = "up" if up >= 3 else ("down" if down >= 3 else "mixed")
    return {
        "candidate_version": CANDIDATE_VERSION,
        "ema_values": last_emas,
        "ema_stack": stack,
        "macd_histogram": macd_hist,
        "macd_histogram_change": macd_change,
        "bollinger_direction": bollinger["direction"],
        "bollinger_width_percent": bollinger["width_percent"],
        "bollinger_speed_percent": bollinger["speed_percent"],
        "votes": votes,
        "candidate_direction": direction,
        "candidate_only": True,
        "source_logic": "Quinn BOAZ indicators/signals; adapted for Midas evaluation",
    }

