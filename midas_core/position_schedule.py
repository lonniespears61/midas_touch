"""Schedule reviews from reconciled paper positions, never submit orders."""
from datetime import datetime, timezone
import hashlib
import json


def schedule_position_reviews(queue, positions, now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("An aware timestamp is required")
    bucket = int(now.timestamp()) // 300
    due = datetime.fromtimestamp(bucket * 300, timezone.utc).isoformat()
    events = []
    ids = []
    for position in positions:
        if position.get("paper_only") is not True:
            raise ValueError("Only paper positions may be scheduled")
        account = position.get("paper_account_id")
        contract = position.get("contract_id")
        quantity = position.get("quantity")
        if not isinstance(account, str) or not account or not isinstance(contract, str) or not contract:
            raise ValueError("Account and contract identifiers are required")
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("A positive open position quantity is required")
        key = json.dumps([account, contract, bucket], separators=(",", ":"))
        event_id = "position-review:" + hashlib.sha256(key.encode()).hexdigest()
        events.append((event_id, {
            "paper_only": True, "paper_account_id": account,
            "contract_id": contract, "scheduled_at": due,
        }))
        ids.append(event_id)
    for event_id, payload in events:
        queue.enqueue(event_id, "position_review", payload)
    return ids
