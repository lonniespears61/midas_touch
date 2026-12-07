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
    seen = set()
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
        if (account, contract) in seen:
            raise ValueError("Duplicate account and contract in review snapshot")
        seen.add((account, contract))
        key = json.dumps([account, contract, bucket], separators=(",", ":"))
        event_id = "position-review:" + hashlib.sha256(key.encode()).hexdigest()
        events.append((event_id, {
            "paper_only": True, "paper_account_id": account,
            "contract_id": contract, "scheduled_at": due, "quantity": quantity,
        }))
        ids.append(event_id)
    with queue.db:
        queue.db.execute("BEGIN IMMEDIATE")
        for event_id, payload in events:
            queue.db.execute("INSERT OR IGNORE INTO events(id,stage,payload,status,updated_at) VALUES (?, 'position_review', ?, 'pending', ?)",
                             (event_id, json.dumps(payload,sort_keys=True), now.isoformat()))
        accounts = {account for account, _ in seen}
        for event_id, raw in queue.db.execute("SELECT id,payload FROM events WHERE stage='position_review' AND status IN ('pending','retry')").fetchall():
            payload = json.loads(raw)
            if payload["paper_account_id"] in accounts and datetime.fromisoformat(payload["scheduled_at"]) < datetime.fromisoformat(due):
                queue.db.execute("UPDATE events SET status='superseded',updated_at=? WHERE id=?", (now.isoformat(),event_id))
    return ids
