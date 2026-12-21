"""Offline SPY frequency baseline; no trade decisions or broker access."""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path

import numpy as np

# Reuse the existing verified historical export and forward-return convention.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.wp2b_baseline import DIGEST, HORIZONS, forward

LOOKBACK = 8  # Eight close-to-close moves; nine completed minute closes.


def observations(closes, horizon):
    """Caller provides one contiguous, completed regular-session price series."""
    c = np.asarray(closes, dtype=float)
    if c.ndim != 1 or not np.all(np.isfinite(c) & (c > 0)):
        raise ValueError("Invalid closes")
    if type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError("Unsupported horizon")
    if len(c) <= LOOKBACK + horizon:
        return
    signs = np.sign(np.diff(c))
    windows = np.lib.stride_tricks.sliding_window_view(signs, LOOKBACK)
    # Each window ends at the starting close of its corresponding outcome.
    for w, change in zip(windows, forward(c, horizon)[LOOKBACK:]):
        pattern = tuple(int(np.count_nonzero(w == s)) for s in (1, -1, 0))
        yield pattern, float(change)


def distribution(values):
    """Empirical frequencies and mean absolute moves, conditional on direction."""
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {"n": 0, "status": "no_observations"}
    if not np.all(np.isfinite(a)):
        raise ValueError("Nonfinite outcomes")
    outcomes = {}
    for label, subset in (("up", a[a > 0]), ("down", a[a < 0]), ("unchanged", a[a == 0])):
        outcomes[label] = {"count": int(len(subset)), "probability": len(subset) / len(a),
                           "mean_abs_bp": float(np.mean(np.abs(subset))) if len(subset) else None}
    return {"n": int(len(a)), "status": "exploratory", "outcomes": outcomes,
            "mean_signed_bp": float(np.mean(a)), "mean_abs_bp": float(np.mean(np.abs(a)))}


def fit(sessions):
    """Separate session inputs; no windows or outcomes cross a session boundary."""
    groups = defaultdict(list)
    day_counts = defaultdict(set)
    for day, closes in sessions:
        for h in HORIZONS:
            for pattern, change in observations(closes, h):
                key = (h, pattern)
                groups[key].append(change)
                day_counts[key].add(day)
    return {key: dict(distribution(values), sessions=len(day_counts[key]))
            for key, values in groups.items()}


def development_sessions(path):
    """Reuse the exact WP2A digest and its already-inspected development split."""
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Expected verified WP2A export")
    with path.open(newline="") as stream:
        groups = [(day, list(rows)) for day, rows in groupby(csv.DictReader(stream),
                  lambda r: r["bar_start_et"][:10])]
    if len(groups) != 90 or [d for d, _ in groups] != sorted(set(d for d, _ in groups)):
        raise ValueError("Unexpected archive sessions")
    for day, rows in groups[:63]:
        regular = [r for r in rows if r["session"] == "regular"]
        ends = [datetime.fromisoformat(r["bar_end_utc"]) for r in regular]
        if (len(ends) != 390 or any(t.utcoffset() is None for t in ends)
                or any(b-a != timedelta(minutes=1) for a, b in zip(ends, ends[1:]))):
            raise ValueError(f"Incomplete regular session {day}")
        yield day, [float(r["close"]) for r in regular]


def main(path):
    sessions = list(development_sessions(path))
    model = fit(sessions)
    for (h, pattern), result in sorted(model.items()):
        print(json.dumps(dict(result, instrument="SPY", horizon_minutes=h,
                              pattern=dict(zip(("up", "down", "unchanged"), pattern)),
                              development_start=sessions[0][0], development_end=sessions[-1][0],
                              source_sha256=DIGEST, lookback_moves=LOOKBACK)))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
