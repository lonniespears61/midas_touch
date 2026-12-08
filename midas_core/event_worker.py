"""Single-step durable event worker; broker handlers must reconcile before recovery."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Handler:
    run: Callable
    retry_safe: bool = False


def process_one(queue, handlers, *, exclusive=False):
    """Claim one supported event; default to quarantine on handler failure."""
    from midas_core.recovery_lock import exclusive_operation
    with exclusive_operation(queue.database_path):
        return _process_locked(queue, handlers, exclusive=exclusive)


def _process_locked(queue, handlers, *, exclusive, event_id=None):
    event = queue.claim_next(handlers.keys(), exclusive=exclusive, event_id=event_id)
    if event is None:
        return None
    handler = handlers[event["stage"]]
    try:
        handler.run(event)
    except Exception as exc:
        if handler.retry_safe and event["stage"] in {"analysis", "position_review"}:
            queue.fail(event["id"], type(exc).__name__)
            return "retry_or_failed"
        queue.recover_claim(event["id"])
        return "reconcile"
    queue.complete(event["id"])
    return "complete"
