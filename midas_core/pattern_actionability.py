"""Offline timing and quote economics for already discovered patterns.

No discovery, orders, fills or policy selection. Historical snapshots remain
sampling proxies. An upstream adapter must verify frozen definitions, occurrence
clocks, eligibility, and quote provenance; do not promote research results.
"""
from bisect import bisect_right
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from statistics import median


VERSION = 'pattern-actionability.v1'


def timing(clocks, *, recognized, cutoff, entry_delay, exit_delay, max_wait,
           max_gap, horizon=None, exit_signals=None):
    """Select first later sampled event; never search for a better price.

    clocks: ordered (event, receipt) pairs. Horizon is measured from recognition;
    alternatively supply all known-at exit matches (window start, recognition).
    Only matches wholly after modeled entry receipt can trigger an exit.
    """
    durations = (entry_delay, exit_delay, max_wait, max_gap)
    if (any(not isinstance(d, timedelta) or d < timedelta(0) for d in durations)
            or max_wait <= timedelta(0) or max_gap <= timedelta(0)
            or (horizon is None) == (exit_signals is None)
            or (horizon is not None and (not isinstance(horizon, timedelta) or horizon <= timedelta(0)))
            or not recognized < cutoff or len(clocks) > 10000):
        raise ValueError('Explicit bounded timing scenario required')
    events = [a for a, b in clocks]
    receipts = [b for a, b in clocks]
    if (any(t.utcoffset() is None for t in [recognized, cutoff, *events, *receipts])
            or any(a > b for a, b in clocks)
            or any(a >= b for a, b in zip(events, events[1:]))
            or any(a >= b for a, b in zip(receipts, receipts[1:]))):
        raise ValueError('Chronological causal quote clocks required')
    signals = [] if exit_signals is None else list(exit_signals)
    if len(signals) > 10000 or any(a.utcoffset() is None or b.utcoffset() is None or a > b for a, b in signals):
        raise ValueError('Explicit causal exit matches required')
    reference = bisect_right(receipts, recognized)-1
    result = dict(status='recognition_coverage_unknown', reference=None, entry=None, exit=None, exit_signal=None)
    if reference < 0 or recognized-events[reference] > max_gap:
        return result
    result['reference'] = reference

    def first(ready, previous):
        j = bisect_right(events, ready)
        if j >= len(events) or receipts[j] > ready+max_wait or receipts[j] >= cutoff:
            return None, 'no_timely_sample'
        if any(events[k]-events[k-1] > max_gap or events[k] <= receipts[k-1]
               for k in range(previous+1, j+1)):
            return None, 'coverage_gap'
        return j, None

    entry_ready = recognized+entry_delay
    if entry_ready >= cutoff or (horizon is not None and entry_ready >= recognized+horizon):
        return dict(result, status='entry_window_too_short')
    entry, problem = first(entry_ready, reference)
    if problem:
        return dict(result, status='entry_'+problem)
    if horizon is not None and receipts[entry] >= recognized+horizon:
        return dict(result, status='entry_window_too_short')
    result['entry'] = entry
    if horizon is not None:
        due = recognized+horizon
    else:
        due = min((b for a, b in signals if a >= receipts[entry] and b > receipts[entry]), default=None)
    if due is None:
        return dict(result, status='exit_signal_unobserved')
    result['exit_signal'] = due.isoformat()
    if due+exit_delay >= cutoff:
        return dict(result, status='exit_beyond_cutoff')
    exit_index, problem = first(due+exit_delay, entry)
    if problem:
        return dict(result, status='exit_'+problem)
    return dict(result, status='sampled_pair', exit=exit_index)


def evaluate(quotes, *, pattern_id, occurrence_id, frozen_at, observation_start,
             completed_at, recognized, cutoff, quantity, costs=None, **scenario):
    """Reuse existing exact-instrument, cost and net arithmetic contracts."""
    from midas_core.trade_opportunity import VerifiedQuote, QuotePair, CostEstimate
    from midas_core.trade_pattern_research import _same_market, _net
    from midas_core.session_calendar import ET
    if (not isinstance(pattern_id, str) or not pattern_id.strip()
            or not isinstance(occurrence_id, str) or not occurrence_id.strip()
            or type(quantity) is not int or quantity <= 0
            or (costs is not None and (not isinstance(costs, CostEstimate) or costs.quantity != quantity))
            or not quotes or any(not isinstance(q, VerifiedQuote) for q in quotes)):
        raise ValueError('Frozen pattern occurrence and verified quote evidence required')
    q0 = quotes[0]
    if (any(t.utcoffset() is None for t in (frozen_at, observation_start, completed_at, recognized, cutoff))
            or not frozen_at <= q0.session_start <= observation_start <= completed_at <= recognized < cutoff <= q0.session_end
            or frozen_at.astimezone(ET).date() >= q0.session_start.astimezone(ET).date()
            or any(_same_market(q) != _same_market(q0) for q in quotes)
            or len({q.evidence_id for q in quotes}) != len(quotes)):
        raise ValueError('Mixed market, duplicate evidence or non-frozen definition')
    plan = timing([(q.event_at, q.available_at) for q in quotes], recognized=recognized,
                  cutoff=cutoff, **scenario)
    policy = tuple(str(scenario[k]) for k in ('entry_delay','exit_delay','max_wait','max_gap'))
    policy += (str(scenario.get('horizon')) if scenario.get('horizon') is not None else 'first_post_entry_match',)
    row = dict(version=VERSION, pattern_id=pattern_id, occurrence_id=occurrence_id,
               frozen_at=frozen_at.isoformat(), timing_policy=policy, feed=q0.feed,
               instrument=q0.contract.instrument, session=q0.session_start.isoformat(), session_kind=q0.session_kind,
               instrument_type=q0.instrument_type, recognized=recognized.isoformat(),
               observation_start=observation_start.isoformat(), completed_at=completed_at.isoformat(),
               observation_seconds=(completed_at-observation_start).total_seconds(),
               recognition_lag_seconds=(recognized-completed_at).total_seconds(),
               quantity=quantity, provenance=q0.provenance, cost_model=costs.record() if costs else None,
               status=plan['status'], estimated_net=None, sampled_gross=None,
               actual_fills=False, order_authorized=False)
    if plan['entry'] is None:
        return row
    a = quotes[plan['entry']]
    row.update(entry_id=a.evidence_id, entry_seconds=(a.available_at-recognized).total_seconds(),
               exit_signal=plan['exit_signal'])
    if a.ask_size < quantity:
        return dict(row, status='insufficient_entry_size')
    if plan['exit'] is None:
        return row
    b = quotes[plan['exit']]
    row.update(exit_id=b.evidence_id, exit_signal=plan['exit_signal'],
               holding_seconds=(b.available_at-a.available_at).total_seconds(),
               recognition_to_exit_seconds=(b.available_at-recognized).total_seconds())
    if b.bid_size < quantity:
        return dict(row, status='insufficient_exit_size')
    QuotePair(a, b)
    gross = (b.bid-a.ask)*quantity*a.contract.multiplier
    reference = quotes[plan['reference']].bid
    row.update(sampled_gross=str(gross), same_side_bid_change=str(b.bid-reference),
               same_side_bid_return=str((b.bid-reference)/reference),
               break_even_additional_cost=str(gross),
               status='sampled_pair_costs_unknown' if costs is None else 'sampled_net_estimate',
               estimated_net=None if costs is None else str(_net(a,b,costs)))
    return row


def summarize(rows):
    """One frozen pattern/scenario per call; no portfolio or probability promotion."""
    if (not rows or len({r['pattern_id'] for r in rows}) != 1
            or len({r['occurrence_id'] for r in rows}) != len(rows)
            or len({(r['instrument_type'], r['provenance'], r['quantity'], repr(r['cost_model']),
                     r['frozen_at'], tuple(r['timing_policy']), r['feed'], r['session_kind']) for r in rows}) != 1):
        raise ValueError('One comparable pattern/scenario, distinct occurrences required')
    nets = [Decimal(r['estimated_net']) for r in rows if r['estimated_net'] is not None]
    n, k = len(rows), len(nets)
    wins = sum(x > 0 for x in nets)
    gross = [Decimal(r['sampled_gross']) for r in rows if r.get('sampled_gross') is not None]
    moves = [Decimal(r['same_side_bid_return']) for r in rows if r.get('same_side_bid_return') is not None]
    duration = [r['holding_seconds'] for r in rows if r.get('sampled_gross') is not None]
    return dict(recognitions=n, distinct_sessions=len({r['session'][:10] for r in rows}),
                distinct_instruments=len({r['instrument'] for r in rows}),
                statuses=dict(Counter(r['status'] for r in rows)), net_scored=k, net_unknown=n-k,
                positive_net=wins, scored_positive_fraction=wins/k if k else None,
                gross_scored=len(gross), scored_mean_gross=str(sum(gross)/len(gross)) if gross else None,
                sampled_return_range=[str(min(moves)),str(median(moves)),str(max(moves))] if moves else None,
                sampled_holding_seconds=[min(duration),median(duration),max(duration)] if duration else None,
                all_occurrence_positive_bounds=[wins/n,(wins+n-k)/n],
                scored_mean_net=str(sum(nets)/k) if k else None,
                complete_sample_mean_net=str(sum(nets)/n) if n == k else None,
                actual_fills=False, order_authorized=False)
