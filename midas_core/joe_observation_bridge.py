"""Connect persisted operational observations to Joe's research-only decisions.

Call after the observer saves its forward record and position check. This is
not an execution packet factory and cannot enqueue or authorize an order.
"""
from datetime import datetime, timezone
import hashlib
import json

from midas_core.joe_baseline_decisions import propose, stamp
from midas_core.launch_ledger import encode
from midas_core.session_calendar import ET


KIND = "joe_baseline_proposal"


def _latest(db, day, kind):
    row = db.execute("SELECT stamp,payload FROM launch WHERE day=? AND kind=? ORDER BY stamp DESC LIMIT 1",
                     (day, kind)).fetchone()
    return (stamp(row[0]), json.loads(row[1])) if row else (None, None)


def _fresh(at, now):
    return at is not None and 0 <= (now-at).total_seconds() <= 5


def _position_coverage(check, checked_at, now, provenance, position):
    if not check or not _fresh(checked_at, now):
        return False
    # The existing operational account probe has no provenance field. Its
    # trusted launch ledger is paper-only; synthetic drills must label theirs.
    if check.get("provenance", "paper_sandbox") != provenance:
        return False
    try:
        if (not _fresh(stamp(check["observed_at"]), now)
                or check["journal_account_matched"] is not True
                or check["positive_usd_equity"] is not True
                or check["order_authorized"] is not False
                or check.get("gap") is not False
                or type(check["open_order_count"]) is not int
                or check["open_order_count"] != 0
                or type(check["position_count"]) is not int):
            return False
        rows = check["positions"]
        if not isinstance(rows, list) or len(rows) != check["position_count"]:
            return False
        if position is None:
            return not rows
        # Raw observation alone does not prove available quantity or ownership.
        # A separately reviewed position must match the actual observed contract.
        return (len(rows) == 1 and position.get("ownership_verified") is True
                and position.get("paper_only") is True
                and isinstance(position.get("review_id"), str)
                and bool(position["review_id"].strip())
                and _fresh(stamp(position["reviewed_at"]), now)
                and rows[0]["contract_id"].replace(" ", "") == position["contract_id"].replace(" ", "")
                and rows[0].get("reported_quantity") in ("1", "1.0", "1.00")
                and type(position.get("quantity")) is int and position["quantity"] == 1
                and type(position.get("available_quantity")) is int
                and position["available_quantity"] == 1)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def evaluate(db, *, now, provenance="paper_sandbox", estimated_round_trip_cost=None,
             position=None):
    """Read existing launch records, persist exactly one result per observation.

    Requires an initialized private launch ledger and a trusted local caller.
    Entry proposals are limited to one per provenance/session, even across
    process restarts. They are not submissions or fills. Missing or old position
    coverage is passed as unverified. Stale forward records produce no proposal.
    """
    if now.utcoffset() is None or provenance not in ("paper_sandbox", "synthetic"):
        raise ValueError("Explicit clock and provenance required")
    if db.in_transaction:
        raise ValueError("Independent ledger transaction required")
    now = now.astimezone(timezone.utc)
    day = now.astimezone(ET).date().isoformat()
    db.execute("BEGIN IMMEDIATE")
    try:
        seen, record = _latest(db, day, "forward")
        if not record or not _fresh(seen, now):
            db.rollback()
            return None
        if (record.get("provenance") != provenance
                or record.get("order_authorized") is not False
                or record.get("mode") != "observation_only"
                or not _fresh(stamp(record["observed_at"]), now)):
            raise ValueError("Unverified forward observation")
        observation_key = hashlib.sha256(encode(record).encode()).hexdigest()
        prior = [json.loads(r[0]) for r in db.execute(
            "SELECT payload FROM launch WHERE day=? AND kind=?", (day, KIND))]
        for row in prior:
            if row["provenance"] == provenance and row["observation_key"] == observation_key:
                db.commit()
                return row
        entered = any(row["provenance"] == provenance and row["proposal"]["decision"]["action"] == "enter"
                      for row in prior)
        checked_at, check = _latest(db, day, "positions")
        coverage = _position_coverage(check, checked_at, now, provenance, position)
        proposal = propose(record, now=now, quotes=record.get("quotes"),
                           position=position, entry_already_recorded=entered,
                           position_coverage_verified=coverage,
                           estimated_round_trip_cost=estimated_round_trip_cost)
        if proposal["order_authorized"] is not False or proposal["research_only"] is not True:
            raise ValueError("Proposal boundary violated")
        result = dict(provenance=provenance, observation_key=observation_key,
                      observed_at=record["observed_at"],
                      position_observed_at=check.get("observed_at") if check else None,
                      position_coverage_verified=coverage, proposal=proposal,
                      order_authorized=False)
        db.execute("INSERT INTO launch VALUES (?,?,?,?)",
                   (day, KIND, now.isoformat(), encode(result)))
        db.commit()
        return result
    except BaseException:
        db.rollback()
        raise
