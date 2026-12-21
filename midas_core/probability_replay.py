"""Offline Pi-to-Ben replay over verified, completed minute closes.

An experiment, not a trade signal. The caller verifies identities, exchange
session ordinals, source authorization and the development/reserve boundary.
Historical availability is explicitly approximated by bar completion.
"""
from collections import deque
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from math import isfinite

from midas_core.probability_learning import LearningKey, RollingTally
from midas_core.pythagoras import Snapshot, endpoint_return, utc

MINUTE = timedelta(minutes=1)
HORIZONS = (1, 3, 5, 15, 30, 60)


def _stamp(value):
    return utc(datetime.fromisoformat(value))


def _price(value):
    try:
        price = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('Invalid close') from exc
    if not price.is_finite() or price <= 0 or not isfinite(float(price)):
        raise ValueError('Invalid close')
    return price


def _movement(start, end, at, identity):
    return endpoint_return(start, end, 'basis_points',
                           Snapshot(identity, at, at, at)).value


def _metrics():
    return dict(issued=0, warmup=0, scored=0, abstained=0, invalidated=0,
                brier_sum=0.0, magnitude_error_sum=0.0,
                matched=0, matched_brier_sum=0.0, matched_magnitude_error_sum=0.0)


def _means(m):
    n, paired = m['scored'], m['matched']
    return {**m, 'brier': m['brier_sum']/n if n else None,
            'magnitude_mae_bp': m['magnitude_error_sum']/n if n else None,
            'matched_brier': m['matched_brier_sum']/paired if paired else None,
            'matched_magnitude_mae_bp': m['matched_magnitude_error_sum']/paired if paired else None}


def replay_probability(payload, *, evidence=None):
    """Pi forecasts, then Ben scores original forecasts and learns once.

    Candidate parameters are frozen by the input. Each sequence has its own
    rolling tally, including the pooled baseline (lookback 0). The same target
    is used for matched comparisons. Gaps/session ends invalidate unfinished
    forecasts, never substitute another minute. No strategy promotion.
    """
    provenance = payload['provenance']
    if provenance not in ('historical_development', 'synthetic'):
        raise ValueError('Explicit offline development provenance required')
    instrument, feed, basis, kind = (payload['market'][k] for k in
                                      ('instrument', 'feed', 'price_basis', 'session_kind'))
    horizon = payload['horizon_minutes']
    if type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError('Unsupported horizon')
    candidates = []
    for row in payload['candidates']:
        lookback, window = row['lookback'], row['window_sessions']
        if type(lookback) is not int or not 0 <= lookback <= 60 or type(window) is not int or not 1 <= window <= 90:
            raise ValueError('Candidate outside experimental bounds')
        candidates.append((lookback, window))
    if not candidates or len(set(candidates)) != len(candidates) or len(candidates) > 64:
        raise ValueError('Use distinct, bounded candidate methods')
    ids = {c: f'lookback={c[0]};window={c[1]};session_gap.v1' for c in candidates}
    # Validate identity even if the input contains no price observations.
    LearningKey(instrument, feed, basis, kind, 'identity.v1', horizon, 1)
    tallies = {c: {} for c in candidates}
    totals = {c: _metrics() for c in candidates}
    max_lookback = max(1, max(c[0] for c in candidates))
    previous_ordinal, previous_end = -1, None
    days = []

    def emit(row):
        if evidence is not None:
            evidence(row)

    for session in payload['sessions']:
        ordinal, opening, closing = session['ordinal'], _stamp(session['start']), _stamp(session['end'])
        if (type(ordinal) is not int or ordinal <= previous_ordinal or opening >= closing or
                (previous_end is not None and opening < previous_end) or
                any(t.second or t.microsecond for t in (opening, closing))):
            raise ValueError('Sessions must be ordered, distinct and nonoverlapping')
        previous_ordinal, previous_end = ordinal, closing
        for models in tallies.values():
            for pattern, model in list(models.items()):
                model.advance(ordinal)
                if not model.estimate()['n']:
                    del models[pattern]
        recent = deque(maxlen=max_lookback)
        pending = {}
        day = {c: _metrics() for c in candidates}
        last, last_price = opening, None

        def bump(candidate, name, value=1):
            totals[candidate][name] += value
            day[candidate][name] += value

        def invalidate(reason):
            for _, rows in pending.values():
                for candidate, _, _, ident in rows:
                    bump(candidate, 'invalidated')
                    emit(dict(event='invalidated', forecast_id=ident, reason=reason))
            pending.clear()

        for bar in session['closes']:
            at, available = _stamp(bar['end']), _stamp(bar['available'])
            if (not last < at <= closing or at.second or at.microsecond or available != at):
                raise ValueError('Replay requires ordered minute closes available at completion')
            price = _price(bar['price'])
            identity = f'{instrument}|{feed}|{basis}|{kind}|{at.isoformat()}'
            if at-last != MINUTE:
                invalidate('missing_minute')
                recent.clear()
                last_price = None
            # Ben observes the exact due endpoint, scores, then learns.
            if at in pending:
                reference, rows = pending.pop(at)
                observed = _movement(reference, price, at, identity)
                graded = []
                for candidate, model, forecast, ident in rows:
                    grade = model.learn(forecast, key=forecast.key, session=ordinal,
                                        target_at=at, available_at=available, as_of=at,
                                        return_bp=observed)
                    if grade['status'] not in ('scored', 'abstained'):
                        raise ValueError('Duplicate forecast outcome in replay')
                    bump(candidate, grade['status'])
                    if grade['status'] == 'scored':
                        bump(candidate, 'brier_sum', grade['brier'])
                        bump(candidate, 'magnitude_error_sum', grade['magnitude_error_bp'])
                        graded.append((candidate, grade))
                    emit(dict(event='outcome', forecast_id=ident, available_at=at.isoformat(),
                              observed_return_bp=str(observed), **grade))
                if len(graded) == len(candidates):
                    for candidate, grade in graded:
                        bump(candidate, 'matched')
                        bump(candidate, 'matched_brier_sum', grade['brier'])
                        bump(candidate, 'matched_magnitude_error_sum', grade['magnitude_error_bp'])
            if last_price is not None:
                delta = _movement(last_price, price, at, identity)
                recent.append('U' if delta > 0 else 'D' if delta < 0 else 'F')
            last, last_price = at, price
            if at + horizon*MINUTE > closing:
                continue
            # Pi sees only the current contiguous prefix, never later closes.
            forecasts = []
            for candidate in candidates:
                lookback, window = candidate
                if len(recent) < max(1, lookback):
                    bump(candidate, 'warmup')
                    continue
                pattern = ''.join(list(recent)[-lookback:]) if lookback else 'pooled'
                models = tallies[candidate]
                if pattern not in models:
                    key = LearningKey(instrument, feed, basis, kind,
                                      f'{ids[candidate]}:{pattern}', horizon, window)
                    models[pattern] = RollingTally(key)
                    models[pattern].advance(ordinal)
                model = models[pattern]
                f = model.forecast(session=ordinal, reference_at=at, decision_at=available)
                ident = f'{identity}|{horizon}|{ids[candidate]}'
                forecasts.append((candidate, model, f, ident))
                bump(candidate, 'issued')
                emit(dict(event='forecast', forecast_id=ident, method=ids[candidate], pattern=pattern,
                          reference_at=at.isoformat(), decision_at=available.isoformat(),
                          target_at=f.target_at.isoformat(), reference_price=str(price),
                          n=f.n, probabilities=f.probabilities, mean_abs_bp=f.mean_abs_bp))
            if forecasts:
                pending[at + horizon*MINUTE] = (price, forecasts)
        invalidate('session_end_or_missing_target')
        days.append(dict(ordinal=ordinal, start=opening.isoformat(),
                         candidates={ids[c]: _means(day[c]) for c in candidates}))
    return dict(provenance=provenance, market=payload['market'], horizon_minutes=horizon,
                availability='bar_completion_approximation', status='exploratory',
                rule_changes_applied=False, profit_evaluated=False,
                candidates={ids[c]: _means(totals[c]) for c in candidates}, sessions=days)
