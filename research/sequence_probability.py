"""Offline ordered eight-move frequency experiment; no trading interfaces."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from research.probability_baseline import HORIZONS, LOOKBACK, forward
from research.early_spy_evaluation import sessions

PRIOR = 20.0  # Fixed before evaluation; no fitting on evaluation outcomes.
LABELS = ('up', 'down', 'unchanged')


def sequence_rows(closes, horizon):
    c = np.asarray(closes, dtype=float)
    if c.ndim != 1 or not np.all(np.isfinite(c) & (c > 0)):
        raise ValueError('Invalid closes')
    if type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError('Unsupported horizon')
    if len(c) <= LOOKBACK + horizon:
        return
    windows = np.lib.stride_tricks.sliding_window_view(np.sign(np.diff(c)), LOOKBACK)
    for w, change in zip(windows, forward(c, horizon)[LOOKBACK:]):
        seq = tuple(map(int, w))
        yield seq, float(change)


def count_key(seq):
    return tuple(seq.count(s) for s in (1, -1, 0))


def stats():
    return np.zeros((2, 3))  # counts, sums of absolute returns by direction


def add(a, v):
    k = 0 if v > 0 else 1 if v < 0 else 2
    a[0, k] += 1
    a[1, k] += abs(v)


def estimate(a, parent=None):
    """Empirical distribution, or shrink toward a parent via pseudo-observations."""
    n = float(a[0].sum())
    if parent is not None:
        pn = parent[0].sum()
        if pn <= 0:
            raise ValueError('Empty parent')
        a = a + PRIOR * parent / pn
    total = float(a[0].sum())
    if total <= 0:
        raise ValueError('Empty sample')
    return dict(n=int(n), probability=a[0] / total,
                conditional_mean_abs_bp=np.divide(a[1], a[0], out=np.full(3, np.nan), where=a[0] > 0),
                mean_abs_bp=float(a[1].sum() / total))


def fit_horizon(days, h):
    pool, counts, seqs = stats(), defaultdict(stats), defaultdict(stats)
    for _, c in days:
        for seq, v in sequence_rows(c, h):
            for a in (pool, counts[count_key(seq)], seqs[seq]):
                add(a, v)
    return pool, dict(counts), dict(seqs)


def forecast(model, seq):
    pool, counts, seqs = model
    count = counts.get(count_key(seq), pool)
    exact = seqs.get(seq, stats())
    return estimate(pool), estimate(count), estimate(exact, count)


def interval(daily, seed=20261220):
    """Ratio of paired sums; resample whole days, not overlapping windows."""
    a = np.array(daily, dtype=float)
    rng = np.random.default_rng(seed)
    sums = a[rng.integers(0, len(a), (3000, len(a)))].sum(axis=1)
    return [float(v) for v in np.percentile(sums[:, :-1] / sums[:, -1:], [2.5, 97.5], axis=0).T.flatten()]


def run(days):
    if len(days) != 96 or [d for d, _ in days] != sorted(set(d for d, _ in days)):
        raise ValueError('Expected 96 ordered distinct sessions')
    train, test = days[:64], days[64:]
    results = []
    for h in HORIZONS:
        model = fit_horizon(train, h)
        daily, seen, unseen = [], 0, 0
        pool, counts, seqs = model
        cache = {}
        for _, c in test:
            row = np.zeros(7)
            for seq, v in sequence_rows(c, h):
                if seq in seqs:
                    seen += 1
                else:
                    unseen += 1
                if seq not in cache:
                    cache[seq] = forecast(model, seq)
                y = np.array([v > 0, v < 0, v == 0])
                for j, f in enumerate(cache[seq]):
                    row[j] += np.sum((f['probability'] - y)**2)
                    row[j+3] += abs(f['mean_abs_bp'] - abs(v))
                row[6] += 1
            daily.append(row)
        a = np.asarray(daily)
        means = a.sum(axis=0)[:6] / a[:, 6].sum()
        paired = np.column_stack((a[:, 2]-a[:, 0], a[:, 2]-a[:, 1],
                                  a[:, 5]-a[:, 3], a[:, 5]-a[:, 4], a[:, 6]))
        results.append(dict(horizon=h, matched=int(a[:, 6].sum()),
                            seen=seen, unseen=unseen, training_sequences=len(seqs),
                            brier=means[:3].tolist(), magnitude_mae=means[3:].tolist(),
                            sequence_minus_pool_brier_ci=interval(paired)[:2],
                            sequence_minus_count_brier_ci=interval(paired)[2:4],
                            sequence_minus_pool_magnitude_ci=interval(paired)[4:6],
                            sequence_minus_count_magnitude_ci=interval(paired)[6:8]))
    return dict(prior=PRIOR, model_order=['pooled', 'count', 'sequence'],
                primary_horizon=15, train=[train[0][0], train[-1][0]],
                evaluation=[test[0][0], test[-1][0]], results=results)


if __name__ == '__main__':
    print(json.dumps(run(sessions(Path(sys.argv[1]))), indent=2))
