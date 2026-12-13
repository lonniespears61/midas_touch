"""Connect Joe's review-only proposals to Warren diagnostics and Ben. No execution."""
import json
from datetime import datetime
from decimal import Decimal
from midas_core.ben_decision_review import review
from midas_core.joe_observation_bridge import evaluate, KIND
from midas_core.joe_warren_review import review as risk_review, KIND as RISK
from midas_core.launch_ledger import read
from midas_core.session_calendar import ET


def inputs(directory, now):
    """Private research estimate only. Never infer ownership from a proposed order."""
    day = now.astimezone(ET).date().isoformat()
    path = directory / ("review-cost-" + day + ".json")
    if not path.is_file():
        return None
    evidence = json.loads(path.read_text(encoding="utf-8"))
    stamp = datetime.fromisoformat(evidence["verified_at"])
    value = Decimal(str(evidence["round_trip_usd"]))
    if (evidence.get("session") != day or evidence.get("verified") is not True
            or not str(evidence.get("source") or "").strip() or stamp.utcoffset() is None
            or stamp > now or not value.is_finite() or value < 0):
        raise ValueError("Invalid cost evidence")
    return evidence


def record_proposal(db, now, *, cost=None, position=None, readers=None, provenance="paper_sandbox"):
    item = evaluate(db, now=now, provenance=provenance, position=position,
                    estimated_round_trip_cost=cost["round_trip_usd"] if cost else None)
    if item is None:
        return None
    decision = item["proposal"]["decision"]
    if decision["action"] in ("enter", "exit") and readers is not None:
        risk_review(db, decision["id"], now=now, provenance=provenance, **readers)
    return item


def decisions(db, day, rows, now, source, trade=None):
    items = read(db, day, KIND)
    if any(r["provenance"] != source for r in rows + items):
        raise ValueError("Mixed proposal sources")
    actions = [i["proposal"]["decision"] for i in items]
    covered = {i["observed_at"] for i in items}
    # Preserve abstentions when the evidence was too old for a new proposal.
    actions.extend(r["decision"] for r in rows if r["prediction"]["predicted_at"] not in covered)
    risks = {r["decision_id"]: r for r in read(db, day, RISK) if r["provenance"] == source}
    rejected = []
    for decision in actions:
        risk = risks.get(decision["id"])
        if risk and risk["risk_approved"] is False and risk["risk_id"]:
            rejected.append(dict(decision_id=decision["id"], timestamp=risk["reviewed_at"],
                                 evidence_id=risk["risk_id"], stage="Warren", reason=risk["reason"]))
    return review(actions, provenance=source, as_of=now.isoformat(), trade_review=trade,
                  rejections=rejected)
