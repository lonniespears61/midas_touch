"""Dependency-injected paper runtime cycle; no live broker configuration."""
from midas_core.event_worker import _process_locked
from midas_core.recovery_lock import exclusive_operation
from midas_core.session_calendar import in_core_session
from midas_core.order_status import classify_order_status
from midas_core.position_schedule import schedule_position_reviews


def run_cycle(queue, broker, read_positions, handlers, now, *, observe_positions=None, alert_sender=None):
    from midas_core.runtime_alerts import RuntimeAlerts
    alerts = RuntimeAlerts(queue.db)
    try:
        result = _run_cycle(queue, broker, read_positions, handlers, now,
                            observe_positions=observe_positions)
    except Exception:
        alerts.record("runtime_exception")
        if alert_sender is not None:
            alerts.deliver(alert_sender)
        raise
    alerts.record(result["status"])
    if alert_sender is not None:
        alerts.deliver(alert_sender)
    return result


def _run_cycle(queue, broker, read_positions, handlers, now, *, observe_positions=None):
    """Fail closed before processing if any submission status is uncertain.

    read_positions must return a current, account-scoped paper snapshot.
    Handlers must revalidate position and order evidence before execution.
    observe_positions is an optional read-only observer; it must not submit orders.
    """
    # Schedule read-only reviews independently of order authorization.
    positions = read_positions()
    if not isinstance(positions, list):
        return {"status": "blocked_positions", "processed": None}
    review_ids = schedule_position_reviews(queue, positions, now)
    if observe_positions is not None:
        observe_positions(positions, now)
    with exclusive_operation(queue.database_path):
        return _locked_cycle(queue, broker, handlers, now, review_ids)


def _locked_cycle(queue, broker, handlers, now, review_ids):
    try:
        reports = broker.reconcile_submissions()
    except Exception:
        return {"status": "blocked_reconciliation", "processed": None}
    if isinstance(reports,list):
        unknown = next((r for r in reports if isinstance(r,dict) and r.get("error_type")=="unknown_status"),None)
        if unknown:
            return {"status":"blocked_unknown_status","raw_status":unknown["raw_status"],"processed":None}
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
    readonly = handlers.get("position_review")
    if readonly and readonly.retry_safe:
        for event in queue.interrupted():
            if event["stage"] == "position_review":
                queue.fail(event["id"], "interrupted read-only position review")
    if queue.unresolved_claims():
        return {"status": "blocked_interrupted", "processed": None}
    results = []
    if readonly:
        for key in review_ids:
            result = _process_locked(queue, {"position_review":readonly}, exclusive=True, event_id=key)
            if result:
                results.append(result)
            if result == "reconcile":
                break
    other = {k:v for k,v in handlers.items() if k != "position_review"}
    if other and not in_core_session(now):
        return {"status":"outside_core_session","processed":None,"reviews":results}
    result = _process_locked(queue,other,exclusive=True) if other else None
    return {"status":"ready","processed":result or (results[-1] if results else None),"reviews":results}
