"""BOAZ-derived technical measurements for Ben to evaluate as candidates.

Adapted from Quinn's BOAZ indicators/signals implementation. These are
observations, not approved trading rules.
"""
import statistics
import sys
from pathlib import Path

# Jones also runs directly from its agent directory.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from midas_core.pythagoras import ema_series as ema, macd_series as macd

CANDIDATE_VERSION = "boaz-candidates-v1"
EMA_LENGTHS = (9, 21, 50, 100, 200)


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

