"""Dependency-injected paper runtime cycle; no live broker configuration."""
from midas_core.event_worker import process_one
from midas_core.order_status import classify_order_status
from midas_core.position_schedule import schedule_position_reviews


def run_cycle(queue, broker, read_positions, handlers, now, *, observe_positions=None):
    """Fail closed before processing if any submission status is uncertain.

    read_positions must return a current, account-scoped paper snapshot.
    Handlers must revalidate position and order evidence before execution.
    observe_positions is an optional read-only observer; it must not submit orders.
    """
    # Schedule read-only reviews independently of order authorization.
    positions = read_positions()
    if not isinstance(positions, list):
        return {"status": "blocked_positions", "processed": None}
    schedule_position_reviews(queue, positions, now)
    if observe_positions is not None:
        observe_positions(positions, now)
    try:
        reports = broker.reconcile_submissions()
    except Exception:
        return {"status": "blocked_reconciliation", "processed": None}
    if not isinstance(reports, list) or any(
        not isinstance(report, dict) or report.get("resolved") is not True
        for report in reports
    ):
        return {"status": "blocked_reconciliation", "processed": None}
    for report in reports:
        detail = report.get("detail")
        if not isinstance(detail, dict):
            return {"status": "blocked_open_orders", "processed": None}
        raw = detail.get("status")
        classification = classify_order_status(raw)
        if classification == "unknown":
            return {"status": "blocked_unknown_status", "raw_status": raw, "processed": None}
        if classification == "open":
            return {"status": "blocked_open_orders", "processed": None}
    try:
        open_count = broker.open_order_count()
    except Exception:
        return {"status": "blocked_open_orders", "processed": None}
    if type(open_count) is not int or open_count != 0:
        return {"status": "blocked_open_orders", "processed": None}
    if queue.unresolved_claims():
        return {"status": "blocked_interrupted", "processed": None}
    return {"status": "ready", "processed": process_one(queue, handlers, exclusive=True)}
