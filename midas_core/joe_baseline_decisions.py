"""Forward proposals for the existing combined replay baseline, not execution authority."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from importlib import import_module
import hashlib
import json

from midas_core.paper_session import contract_for, VERSION
from midas_core.option_quotes import quote_status
from midas_core.session_calendar import ET, in_core_session, session_hours

joe = import_module("agents.05-trader-joe.joe")


def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Explicit timestamp offset required")
    return dt.astimezone(timezone.utc)


def money(value):
    d = Decimal(str(value))
    if not d.is_finite() or d < 0:
        raise ValueError("Invalid amount")
    return d


def exact_quote(row, contract, now, side, qty):
    """Require matching current bid/ask and displayed side liquidity."""
    if not row or row.get("symbol", "").replace(" ", "") != contract:
        return None
    try:
        received = stamp(row["received_at"])
        event = datetime.fromtimestamp(row["quote_time"]/1000, timezone.utc)
        if not event <= received <= now or not in_core_session(event):
            return None
        if quote_status(row, int(now.timestamp()*1000)) != "fresh":
            return None
        size = money(row[side+"_size"])
        if size < qty:
            return None
        return money(row[side])
    except (KeyError, TypeError, ValueError, InvalidOperation, OverflowError, OSError):
        return None


def propose(record, *, now, quotes=None, position=None, entry_already_recorded=None,
            position_coverage_verified=False, estimated_round_trip_cost=None):
    """Emit a research candidate from trusted observations, never an order packet.

    The historical 10:00 ET signal and fixed 10:15 ET exit are preserved.
    Entry may be observed during the 10:00 minute only, a forward scheduling
    accommodation that must be validated separately. No automatic activation.
    Position is a persisted independently reviewed baseline position, not
    inferred from a forecast. Missing information fails closed.
    """
    if now.utcoffset() is None or record.get("provenance") not in {"paper_sandbox", "synthetic"}:
        raise ValueError("Explicit clock and provenance required")
    now = now.astimezone(timezone.utc)
    local = now.astimezone(ET)
    day = local.date()
    cutoff = datetime.combine(day, time(10), ET)
    end = cutoff + timedelta(minutes=15)
    pred = record.get("prediction") or {}
    jones = record.get("jones") or {}
    ids = [pred["prediction_id"]] if pred.get("prediction_id") else []
    market_ids = [jones["id"]] if jones.get("id") else []
    result = {"strategy": VERSION, "provenance": record["provenance"],
              "order_authorized": False, "research_only": True,
              "contract_id": None, "quantity": None, "reference_limit_price": None,
              "break_even_exit_bid": None, "expected_net_profit": None,
              "exit_due_at": end.isoformat()}

    def finish(action, reason, *, independent_position=False):
        # Position-only exits retain their original lineage and are merely proposals.
        pi, ji = ids, market_ids
        if independent_position:
            pi, ji = list(position.get("prediction_ids", [])), list(position.get("jones_ids", []))
        seed = json.dumps([record["provenance"], now.isoformat(), action, pi, ji,
                           result["contract_id"]], separators=(",", ":"))
        key = "baseline/" + hashlib.sha256(seed.encode()).hexdigest()[:24]
        if action in {"hold", "exit"} and (not pi or not ji):
            action, reason = "do_nothing", "baseline position lineage incomplete; manual review required"
        result["decision"] = joe.record_decision(key, now.isoformat(), action, reason,
                                                 VERSION, pi, ji, "SPY")
        return result

    if not in_core_session(now):
        return finish("do_nothing", "outside core session; manual review required for holdings")
    if position_coverage_verified is not True:
        return finish("do_nothing", "position coverage unverified")
    if position is not None:
        try:
            contract = position["contract_id"].replace(" ", "")
            qty = position["quantity"]
            entered = stamp(position["entry_at"])
            if (position.get("ownership_verified") is not True or position.get("paper_only") is not True
                    or position.get("strategy") != VERSION or type(qty) is not int or qty != 1
                    or not cutoff <= entered < cutoff+timedelta(minutes=1)
                    or entered > now or not contract.startswith("SPY"+day.strftime("%y%m%d"))
                    or position.get("available_quantity") != qty
                    or not position.get("prediction_ids") or not position.get("jones_ids")):
                raise ValueError("Unverified baseline position")
        except (KeyError, TypeError, ValueError, AttributeError):
            return finish("do_nothing", "position not verified as baseline; manual review required")
        result.update(contract_id=contract, quantity=qty)
        if now < end:
            return finish("hold", "fixed exit pending", independent_position=True)
        price = exact_quote((quotes or {}).get("options", {}).get(contract), contract, now, "bid", qty)
        if price is None:
            return finish("do_nothing", "fixed exit due; fresh executable bid missing; manual review required",
                          independent_position=True)
        result["reference_limit_price"] = str(price)
        return finish("exit", "fixed fifteen-minute exit due", independent_position=True)

    if not cutoff <= local < cutoff+timedelta(minutes=1):
        return finish("do_nothing", "outside historical entry window")
    if entry_already_recorded is not False:
        return finish("do_nothing", "entry already recorded or durable entry history unverified")
    bounds = session_hours(day)
    if not bounds or end >= bounds[1]:
        return finish("do_nothing", "exit horizon outside session")
    try:
        issued = stamp(pred["predicted_at"])
        received = stamp(jones["received_at"])
        view, = jones["timeframes"]
        latest = stamp(view["last_timestamp"])
        direction = pred["direction"]
        if (pred["decision"] != "prediction" or direction not in {"up","down"}
                or "SPY" not in pred["symbols"] or not ids or not market_ids
                or not cutoff <= issued <= now or received > issued
                or latest != cutoff.astimezone(timezone.utc)-timedelta(minutes=1)
                or latest+timedelta(minutes=1) > received
                or view["timeframe_minutes"] != 1 or view["bars"] != 5
                or view["trend"] != direction or jones["symbol"] != "SPY"
                or record.get("delay_minutes") != 0 or type(record.get("delay_minutes")) is not int):
            raise ValueError("No aligned verified forecast")
        contract = contract_for(day, direction, money(view["last_close"])).replace(" ", "")
    except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError):
        return finish("do_nothing", "missing or unaligned completed baseline evidence")
    if not quotes or quotes.get("session_check_passed") is not True:
        return finish("do_nothing", "simultaneous quote set unverified")
    price = exact_quote(quotes.get("options", {}).get(contract), contract, now, "ask", 1)
    if price is None:
        return finish("do_nothing", "fresh matching option ask or liquidity missing")
    try:
        cost = money(estimated_round_trip_cost)
    except (InvalidOperation, ValueError, TypeError):
        return finish("do_nothing", "round-trip costs unverified")
    result.update(contract_id=contract, quantity=1, reference_limit_price=str(price),
                  break_even_exit_bid=str(price+cost/100))
    return finish("enter", "baseline direction agreement and entry liquidity; research candidate, expected profit unvalidated")
