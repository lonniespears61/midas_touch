"""Offline SPY paper session replay. Run with python -m midas_core.paper_session INPUT."""
import argparse
import json
import math
import statistics
import sys
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from importlib import import_module
from pathlib import Path
from time import monotonic
from zoneinfo import ZoneInfo

from midas_core.adapters import carnac_records, cronkite_records, jones_record
from midas_core.option_quotes import quote_status
from midas_core.options import option_trade_outcome

carnac = import_module("agents.04-carnac.carnac")
jones = import_module("agents.02-mr-jones.jones")
joe = import_module("agents.05-trader-joe.joe")
warren = import_module("agents.agent_03_warren.risk")
felix = import_module("agents.15-felix.felix")
barry = import_module("agents.06-barry.barry")
ben = import_module("agents.12-ben.ben")

VERSION = "spy-news-jones-paper-v1"
ET = ZoneInfo("America/New_York")
MINUTE = timedelta(minutes=1)


def stamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("Source timestamps require an explicit offset")
    return result


def amount(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("Costs and account inputs must be finite and nonnegative")
    return number


def contract_for(day, direction, close):
    strike = Decimal(str(close)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    right = {"up": "C", "down": "P"}[direction]
    return f"SPY   {day:%y%m%d}{right}{int(strike)*1000:08d}"


def quote_at(rows, contract, cutoff):
    # Emulate an order one second after the decision. Only use updates seen by then.
    candidates = [q for q in rows if q["contract_id"] == contract
                  and stamp(q["available_at"]) <= cutoff]
    if not candidates:
        return None
    def ordering(q):
        return stamp(q["timestamp"]), stamp(q["available_at"])
    latest = max(candidates, key=ordering)
    if any(ordering(q) == ordering(latest) and q != latest for q in candidates):
        raise ValueError("Ambiguous simultaneous quotes for contract")
    event = stamp(latest["timestamp"])
    if event > stamp(latest["available_at"]):
        raise ValueError("Quote receipt precedes its event")
    snapshot = {**latest, "quote_time": int(event.timestamp() * 1000)}
    if quote_status(snapshot, int(cutoff.timestamp() * 1000)) != "fresh":
        return None
    return latest


def fill(decision, contract, quote, positions, equity, fee):
    closing = decision["action"] == "exit"
    side = "sell_to_close" if closing else "buy_to_open"
    price = float(quote["bid" if closing else "ask"])
    key, ts = decision["id"], decision["timestamp"]
    order = joe.create_order_intent({
        "order_id": key + "/order", "contract_id": contract, "side": side,
        "quantity": 1, "order_type": "limit", "limit_price": price, "time_in_force": "day",
        "execution_origin": "offline_replay"
    }, decision)
    risk = warren.Warren().record(key + "/risk", ts, key, order, equity, 0,
                                  0 if closing else price * 100, fees=fee,
                                  held_quantity=positions.get(contract, 0) if closing else None)
    validation = felix.validate_order(key + "/validation", ts, order, positions, [], risk)
    result = {"order": order, "risk": risk, "validation": validation,
              "quote_at": quote["timestamp"], "available_at": quote["available_at"]}
    if validation["valid"]:
        result["execution"] = barry.execute_paper(key + "/fill", ts, order, validation, risk, price)
    return result


def historical_decision(candidate, decision_id, timestamp, action, reason, inputs, market_ids):
    if candidate == "combined":
        return joe.record_decision(decision_id, timestamp, action, reason, VERSION, inputs, market_ids, "SPY")
    selected = list(market_ids) if candidate == "jones" else list(inputs) + list(market_ids)
    if action != "do_nothing" and not selected:
        raise ValueError("Historical decision requires source evidence")
    return {"id": decision_id, "agent": "Trader Joe", "type": "decision",
            "timestamp": timestamp, "rules_version": VERSION + "/" + candidate,
            "input_ids": selected, "action": action, "reason": reason,
            "symbol": "SPY", "paper_only": True, "execution_origin": "offline_replay"}


def session(row, rules, costs, *, candidate='combined'):
    if row["symbol"] != "SPY":
        raise ValueError("Session requires SPY underlying bars")
    day = date.fromisoformat(row["session"])
    cutoff = datetime.combine(day, time(10), ET)
    end = cutoff + 15 * MINUTE
    observations = {}
    for bar in row["bars"]:
        start, received = stamp(bar["timestamp"]), stamp(bar["available_at"])
        if received < start + MINUTE:
            raise ValueError("A completed bar cannot arrive before its end")
        if start in observations:
            raise ValueError("Duplicate bar timestamp")
        observations[start] = bar
    def completed(at):
        bar = observations.get(at - MINUTE)
        return bar if bar and stamp(bar["available_at"]) <= at else None

    bars = [completed(cutoff - n * MINUTE) for n in reversed(range(5))]
    eligible = []
    for story in row["stories"]:
        published, observed = stamp(story["published_at"]), stamp(story["observed_at"])
        if published > observed:
            raise ValueError("Story observation precedes publication")
        if (story["destination"] == "Carnac" and observed.astimezone(ET).date() == day
                and observed <= cutoff):
            eligible.append(story)
    source = max(eligible, key=lambda s: (stamp(s["observed_at"]), s["observation_id"]),
                 default={"story_id": f"{day}/no-story"})
    # Each packet story is a single as-observed version, not a later consolidated story.
    source = {**source, "observation_ids": [source["observation_id"]] if eligible else []}
    prediction = carnac.predict({**source, "prediction_created_at": cutoff.isoformat()}, rules)
    records = cronkite_records([source] if eligible else [], VERSION) + carnac_records([prediction])
    view = None
    if all(bars):
        jones.validate_candles(bars)
        view = jones.analyze_timeframe(bars, 1)
    direction = prediction["direction"]
    agree = (direction in {"up", "down"} and "SPY" in prediction["symbols"]
             and view and view["trend"] == direction)
    # All candidates retain the same completed-bar price reference and execution rules.
    if candidate == "jones":
        direction = view["trend"] if view else None
        agree = direction in {"up", "down"}
    elif candidate == "carnac":
        agree = direction in {"up", "down"} and "SPY" in prediction["symbols"] and bool(view)
    contract = contract_for(day, direction, view["last_close"]) if agree else None
    entry_at, exit_at = cutoff + timedelta(seconds=1), end + timedelta(seconds=1)
    quotes = row["quotes"]
    entry = quote_at(quotes, contract, entry_at) if contract else None
    can_enter = entry is not None and amount(entry["ask_size"]) >= 1
    if direction not in {"up", "down"} or "SPY" not in prediction["symbols"]:
        reason = "no directional SPY forecast"
    elif view is None:
        reason = "missing completed Jones bars"
    elif not agree:
        reason = "Jones trend disagrees with forecast"
    elif not can_enter:
        reason = "missing entry liquidity"
    else:
        reason = "direction agreement and entry liquidity"
    if candidate == "jones":
        reason = ("missing completed Jones bars" if view is None else
                  "no directional Jones trend" if direction not in {"up","down"} else
                  "missing entry liquidity" if not can_enter else "Jones trend and entry liquidity")
    elif candidate == "carnac" and agree:
        reason = "Carnac direction and entry liquidity" if can_enter else "missing entry liquidity"
    if candidate != "combined":
        reason = f"{candidate} candidate: {reason}"
    inputs = [prediction["prediction_id"]]
    market_ids = []
    if view:
        observation = jones_record({"symbol": "SPY", "source": VERSION, "timeframes": [view],
                                    "timeframe_agreement": view["trend"]})
        observation["timestamp"] = cutoff.isoformat()
        market_ids.append(observation["id"])
        records.append(observation)
    decision = historical_decision(candidate, f"{day}/entry", entry_at.isoformat(),
                                   "enter" if can_enter else "do_nothing", reason,
                                   inputs, market_ids)
    ending = completed(end)
    start = completed(cutoff)
    outcome = {"horizon_complete": bool(start and ending), "jones_observation_ids": market_ids}
    if outcome["horizon_complete"]:
        outcome.update(start_price=start["close"], end_price=ending["close"])
    result = {"session": str(day), "candidate": candidate, "candidate_direction": direction, "prediction": prediction, "jones": view, "decisions": [decision],
              "market_outcome": outcome, "orders": [], "trade": None, "status": "no_trade",
              "signal_records": records}
    if not can_enter:
        return result
    fee = costs["fee_per_side"]
    opening = fill(decision, contract, entry, {}, costs["equity"], fee)
    result["orders"].append(opening)
    if "execution" not in opening:
        result["status"] = "entry_rejected"
        return result
    trade = {"id": f"{day}/trade", "mode": "paper", "status": "open", "contract_id": contract,
             "joe_decision_id": decision["id"], "prediction_id": inputs[0] if candidate != "jones" else None,
             "jones_observation_ids": market_ids}
    result.update(trade=trade, status="unresolved_exit")
    # Offline position checks follow only the simulated opening fill. Each check
    # uses quotes received by its own timestamp, independent of the exit result.
    checks = []
    for minutes in (5, 10):
        at = entry_at + minutes * MINUTE
        quote = quote_at(quotes, contract, at)
        hold = historical_decision(candidate, f"{day}/hold/{minutes}", at.isoformat(), "hold",
                                   "fixed exit pending", inputs, market_ids)
        hold["input_ids"].append(opening["execution"]["id"])
        result["decisions"].append(hold)
        checks.append({"timestamp": at.isoformat(), "contract_id": contract, "quantity": 1,
                       "decision_id": hold["id"], "opening_fill_id": opening["execution"]["id"],
                       "fresh_bid": quote["bid"] if quote and amount(quote["bid_size"]) >= 1 else None})
    result["position_checks"] = checks
    exit_decision = historical_decision(candidate, f"{day}/exit", exit_at.isoformat(), "exit",
                                        "fixed fifteen-minute exit", inputs, market_ids)
    exit_decision["input_ids"].append(opening["execution"]["id"])
    result["decisions"].append(exit_decision)
    exit_quote = quote_at(quotes, contract, exit_at)
    if exit_quote is None or amount(exit_quote["bid_size"]) < 1:
        return result
    closing = fill(exit_decision, contract, exit_quote, {contract: 1}, costs["equity"], fee)
    result["orders"].append(closing)
    if "execution" in closing:
        pnl = option_trade_outcome(entry, exit_quote, fees=2 * fee, slippage=costs["round_trip_slippage"])
        trade.update(status="closed", gross_pnl=pnl["gross_pnl"], fees=pnl["fees"] + pnl["slippage"],
                     pricing=pnl)
        result["status"] = "closed"
    return result


def replay(packet, *, candidate="combined"):
    if candidate not in {"combined", "jones", "carnac"}:
        raise ValueError("Unknown historical candidate")
    if candidate != "combined" and packet.get("comparison_evidence_verified") is not True:
        raise ValueError("Comparison requires verified source coverage")
    dates = packet["trading_dates"]
    if not dates or dates != sorted(set(dates)) or any(d[:7] != dates[0][:7] for d in dates):
        raise ValueError("Expected unique chronological trading dates within one month")
    if [r["session"] for r in packet["sessions"]] != dates:
        raise ValueError("One input per registered session, including no-trade days, is required")
    month_days = packet["actual_trading_days_in_month"]
    if type(month_days) is not int or not len(dates) <= month_days <= 31:
        raise ValueError("Invalid monthly trading-day denominator")
    from midas_core.session_calendar import validate_sessions
    validate_sessions(dates, month_days)
    day_costs = packet.get("daily_cost_records", {})
    if set(day_costs) - set(dates):
        raise ValueError("Cost record outside registered sessions")
    ids = [c["id"] for items in day_costs.values() for c in items]
    if len(ids) != len(set(ids)):
        raise ValueError("Repeated daily cost record")
    rules = json.loads(Path(carnac.__file__).with_name("rules.json").read_text())
    if rules["version"] != "2026-11-24.1":
        raise ValueError("Carnac rules changed; version the replay before use")
    costs = {k: amount(packet[k]) for k in ("equity", "fee_per_side", "round_trip_slippage")}
    if costs["equity"] <= 0:
        raise ValueError("A positive paper account balance is required")
    rows = [session(r, rules, costs, candidate=candidate) for r in packet["sessions"]]
    daily = []
    for row in rows:
        records = row["signal_records"] + row["decisions"]
        for attempt in row["orders"]:
            order = attempt["order"]
            records.append({"id": order["order_id"], "agent": "Trader Joe", "type": "output",
                            "rules_version": VERSION, "input_ids": [order["joe_decision_id"]],
                            "timestamp": attempt["risk"]["timestamp"]})
            records.extend([attempt["risk"], attempt["validation"]])
            if "execution" in attempt:
                records.append(attempt["execution"])
        payload = {"mode": "paper", "trading_days_covered": 1,
                   "evaluation_records": records,
                   "actual_trading_days_in_month": packet["actual_trading_days_in_month"],
                   "monthly_bills": packet["monthly_bills"],
                   "cost_records": packet.get("daily_cost_records", {}).get(row["session"], []),
                   "trades": [row["trade"]] if row["trade"] else [],
                   "prediction_evaluations": [{"carnac": row["prediction"],
                                               "market_outcome": row["market_outcome"]}]}
        audited = ben.audit(payload)
        row["direction_grade"] = audited["prediction_results"][0]
        if candidate != "combined":
            direction = row["candidate_direction"]
            outcome = row["market_outcome"]
            grade = "unscorable"
            if direction in {"up", "down"} and outcome["horizon_complete"]:
                from midas_core.evaluation import direction_success
                success = direction_success({"direction": direction, "decision": "prediction"},
                                            outcome["start_price"], outcome["end_price"])
                grade = "unscorable" if success is None else ("successful" if success else "unsuccessful")
            row["candidate_direction_grade"] = grade
        row["financials"] = audited["financial_summary"]
        if row["status"] == "unresolved_exit":
            row["financials"].update(target_status="provisional", target_met=None,
                                    true_net_profit=None, target_difference=None)
        daily.append(row["financials"]["true_net_profit"])
    complete = all(r["status"] != "unresolved_exit" and r["financials"]["target_status"] == "final"
                   for r in rows)
    return {"strategy": VERSION if candidate == "combined" else VERSION + "/" + candidate, "sessions": rows, "session_count": len(rows),
            "paper_assumptions": costs,
            "closed_trades": sum(r["status"] == "closed" for r in rows),
            "unresolved_exits": sum(r["status"] == "unresolved_exit" for r in rows),
            "mean_daily_net": round(statistics.mean(daily), 2) if complete else None,
            "daily_net_sample_sd": round(statistics.stdev(daily), 2) if complete and len(daily)>1 else None,
            "max_daily_drawdown": round(ben._max_drawdown(daily), 2) if complete else None,
            "mean_meets_10": statistics.mean(daily) >= 10 if complete else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, help="New local report path")
    args = parser.parse_args()
    started = monotonic()
    print("STARTING", datetime.now(timezone.utc).isoformat(), "offline SPY paper replay", flush=True)
    try:
        packet = json.loads(args.input.read_text(encoding="utf-8-sig"))
        print("RUNNING", len(packet["sessions"]), "sessions", flush=True)
        from midas_core.atomic_output import write_json_new
        write_json_new(args.output, replay(packet))
    except Exception as exc:
        print("RESULT FAILED", str(exc), file=sys.stderr)
        raise
    finally:
        print("FINISHED", datetime.now(timezone.utc).isoformat(), f"{monotonic()-started:.2f}s")
    print("RESULT SUCCESS")


if __name__ == "__main__":
    main()
