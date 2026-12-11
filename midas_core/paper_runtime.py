"""Dependency-injected paper runtime cycle; no live broker configuration."""
from midas_core.event_worker import process_one
from midas_core.position_schedule import schedule_position_reviews


def run_cycle(queue, broker, read_positions, handlers, now, *, observe_positions=None, alert_sender=None):
    from midas_core.runtime_alerts import RuntimeAlerts
    alerts = RuntimeAlerts(queue.database_path)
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
    if any((not isinstance(report.get("detail"), dict) or report["detail"].get("status") not in {"FILLED", "CANCELLED", "REJECTED", "FAILED", "EXPIRED"}) for report in reports):
        return {"status": "blocked_open_orders", "processed": None}
    if queue.unresolved_claims():
        return {"status": "blocked_interrupted", "processed": None}
    return {"status": "ready", "processed": process_one(queue, handlers)}
