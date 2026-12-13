"""Bind the existing supervised queue to approved paper execution. No scheduler or CLI."""
from midas_core.event_worker import Handler
from midas_core.launch_ledger import inventory, save
from midas_core.session_calendar import ET


def supervised_cycle(supervisor, queue, runtime, ledger, *, read_positions, observe_positions,
                     review_position):
    """The trusted host supplies the configured runtime. Only decision IDs cross the queue."""
    broker = runtime.broker
    clock = runtime.clock

    def dispatch(event):
        payload = event["payload"]
        key = payload.get("decision_id")
        if (not isinstance(key, str) or not key.strip() or set(payload) != {"decision_id"}
                or event["id"] != "approved/" + key or event["attempts"] != 0
                or supervisor.stopped(clock())):
            raise ValueError("Unverified paper queue event")
        # execute() obtains Joe's original record and checks independent authority,
        # snapshot, risk, position ownership, Felix, reconciliation and quote gates.
        result = runtime.execute(key)
        at = clock()
        save(ledger, "ack", at, dict(decision_id=key, client_id=result["client_order_id"]))
        reports = broker.reconcile_submissions()
        current = inventory(broker._database, broker._account_id, at.astimezone(ET).date().isoformat())
        save(ledger, "inventory", clock(), current)
        if (not reports or any(r.get("resolved") is not True for r in reports)
                or current.get("status") != "observed" or current["unresolved"]
                or current["incomplete_lineage"] or broker.open_order_count() != 0):
            raise RuntimeError("Paper reconciliation pending")
        matches = [f for f in current["fills"] if f["client_id"] == result["client_order_id"]]
        if len(matches) != 1 or matches[0]["order_id"] != key + "/order":
            raise RuntimeError("No verified matching fill")
        fill = matches[0]
        terms = [o for o in current["orders"] if o["client"] == fill["client_id"]]
        if len(terms) != 1 or terms[0]["quantity"] != fill["quantity"]:
            raise RuntimeError("Partial paper fill requires review")
        expected = sum(f["quantity"] * (1 if f["side"] == "buy_to_open" else -1)
                       for f in current["fills"] if f["contract"] == fill["contract"])
        positions = read_positions()
        if not isinstance(positions, list) or any(
                p.get("paper_account_id") != broker._account_id or p.get("paper_only") is not True
                or type(p.get("quantity")) is not int or p["quantity"] < 1
                or not p.get("contract_id") for p in positions):
            raise RuntimeError("Unverified positions after fill")
        held = sum(p["quantity"] for p in positions
                   if p["contract_id"].replace(" ", "") == fill["contract"].replace(" ", ""))
        if held != expected:
            raise RuntimeError("Fill and position disagree")
        observe_positions(positions, clock())
        save(ledger, "confirmed", clock(), dict(decision_id=key, client_id=fill["client_id"],
                                               held=held, quantity=fill["quantity"]))

    handlers = {"approved_paper": Handler(dispatch),
                "position_review": Handler(review_position, retry_safe=True)}
    return supervisor.run_cycle(queue, broker, read_positions, handlers,
                                observe_positions=observe_positions, clock=clock)
