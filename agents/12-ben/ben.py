"""Ben: deterministic Midas prediction and paper-performance auditor."""
import argparse
import json
import math
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE if (BASE / "midas_core").exists() else BASE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from midas_core.evaluation import direction_success, contribution_summary, total_actual_cost, validate_records
DEFAULT_MONTHLY_COST = 20.59
DEFAULT_DAILY_TARGET = 10.0

def money(value): return round(float(value) + 0.0, 2)

def monthly_billing(payload, incremental_ids):
    required = {"subscription", "codex_usage"}
    if "monthly_bills" not in payload:
        estimate = float(payload.get("monthly_operating_cost", DEFAULT_MONTHLY_COST))
        if not math.isfinite(estimate) or estimate < 0:
            raise ValueError("Monthly operating cost must be finite and nonnegative")
        return estimate, {}, sorted(required), "unreconciled baseline"
    if "monthly_operating_cost" in payload:
        raise ValueError("Supply monthly_bills or the legacy baseline, never both")

    totals, pending, seen_ids, categories = {}, [], set(), set()
    for bill in payload["monthly_bills"]:
        category = bill["category"]
        if category not in required | {"other"}:
            raise ValueError("Unknown monthly bill category")
        bill_id = bill["id"]
        if not bill_id or bill_id in seen_ids or bill_id in incremental_ids:
            raise ValueError("Each charge must have a unique ID across billed costs")
        seen_ids.add(bill_id)
        categories.add(category)
        if bill.get("actual_amount") is None:
            pending.append(bill_id)
            continue
        amount = float(bill["actual_amount"])
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("Billed amount must be finite and nonnegative")
        totals[category] = totals.get(category, 0.0) + amount
    pending.extend(sorted(required - categories))
    return sum(totals.values()), totals, pending, "itemized monthly bills"

def _max_drawdown(values):
    running=peak=worst=0.0
    for value in values:
        running += float(value); peak=max(peak,running); worst=max(worst,peak-running)
    return worst

def validate_rule_test(suggestion):
    """Independently verify a candidate on disclosed holdout results."""
    test=suggestion.get("holdout_test",{})
    baseline=[float(x) for x in test.get("baseline_true_net",[])]
    candidate=[float(x) for x in test.get("candidate_true_net",[])]
    minimum=int(test.get("minimum_sample",20))
    if len(baseline) != len(candidate) or len(candidate) < minimum:
        raise ValueError("Rule change requires equal independent holdout samples meeting minimum_sample")
    baseline_total=sum(baseline); candidate_total=sum(candidate)
    baseline_drawdown=_max_drawdown(baseline); candidate_drawdown=_max_drawdown(candidate)
    passed=(candidate_total > baseline_total and candidate_total > 0 and
            candidate_drawdown <= baseline_drawdown)
    if not passed:
        raise ValueError("Candidate rule did not improve holdout true-net without increasing drawdown")
    return {"sample":len(candidate),"baseline_true_net":money(baseline_total),
            "candidate_true_net":money(candidate_total),
            "improvement":money(candidate_total-baseline_total),
            "baseline_max_drawdown":money(baseline_drawdown),
            "candidate_max_drawdown":money(candidate_drawdown),"passed":True}

def score_prediction(item):
    prediction, outcome = item["carnac"], item["market_outcome"]
    result = {
        "prediction_id": prediction["prediction_id"],
        "rules_version": prediction["rules_version"],
        "rule_ids": [rule["rule_id"] for rule in prediction.get("rules_fired", [])],
        "story_id": prediction.get("story_id"),
        "jones_observation_ids": outcome.get("jones_observation_ids", []),
        "predicted_direction": prediction["direction"] if prediction["decision"] == "prediction" else "no prediction",
        "predicted_magnitude": prediction.get("magnitude", "unknown"),
        "predicted_horizon": prediction.get("horizon", "unknown"),
        "observed_move_percent": None,
        "direction_outcome": "pending",
        "magnitude_outcome": "not-assessable",
    }
    if prediction["decision"] != "prediction":
        result["direction_outcome"] = "no prediction"
    elif outcome.get("invalidated"):
        result["direction_outcome"] = "invalidated"
    elif outcome.get("horizon_complete"):
        start, end = float(outcome["start_price"]), float(outcome["end_price"])
        if start <= 0: raise ValueError("Prediction start price must be positive")
        move = (end - start) / start * 100
        result["observed_move_percent"] = round(move, 4)
        success = direction_success(prediction, outcome["start_price"], outcome["end_price"])
        if success is None:
            result["direction_outcome"] = "pending"
            result["pending_reason"] = "steady tolerance unspecified"
        else:
            result["direction_outcome"] = "successful" if success else "unsuccessful"
    return result

def validate(payload):
    mode = payload.get("mode")
    if mode not in {"paper", "live"}: raise ValueError("Mode must be paper or live")
    trading_days, covered_days = int(payload["actual_trading_days_in_month"]), int(payload["trading_days_covered"])
    if trading_days <= 0 or covered_days < 0 or covered_days > trading_days:
        raise ValueError("Trading-day counts are invalid")
    prediction_ids = []
    for item in payload.get("prediction_evaluations", []):
        prediction, outcome = item.get("carnac", {}), item.get("market_outcome", {})
        if any(field not in prediction for field in ("prediction_id", "rules_version", "decision", "direction")):
            raise ValueError("Carnac prediction lineage is incomplete")
        if prediction["decision"] == "prediction" and prediction["direction"] not in {"up", "down", "hold steady"}:
            raise ValueError("Directional predictions must be up, down, or hold steady")
        if prediction["decision"] == "prediction" and outcome.get("horizon_complete") and not outcome.get("invalidated") and (
            "start_price" not in outcome or "end_price" not in outcome
        ): raise ValueError("Completed outcomes require start and end prices")
        prediction_ids.append(prediction["prediction_id"])
    if len(prediction_ids) != len(set(prediction_ids)): raise ValueError("Prediction IDs must be unique")
    trade_ids, decision_ids = [], []
    for trade in payload.get("trades", []):
        if any(field not in trade for field in ("id", "joe_decision_id", "jones_observation_ids", "status")) or not trade["jones_observation_ids"]:
            raise ValueError("Trade lineage is incomplete")
        if trade.get("prediction_id") and trade["prediction_id"] not in prediction_ids:
            raise ValueError("Trade references an unknown prediction")
        if trade.get("mode", mode) != mode: raise ValueError("Paper and live records cannot be combined")
        if trade["status"] not in {"open", "closed"}: raise ValueError("Trade status must be open or closed")
        if trade["status"] == "closed" and ("gross_pnl" not in trade or "fees" not in trade):
            raise ValueError("Closed trades require gross_pnl and fees")
        if trade["status"] == "closed" and float(trade["fees"]) < 0: raise ValueError("Fees cannot be negative")
        trade_ids.append(trade["id"]); decision_ids.append(trade["joe_decision_id"])
    if len(trade_ids) != len(set(trade_ids)): raise ValueError("Trade IDs must be unique")
    valid_evidence = set(prediction_ids + trade_ids + decision_ids)
    for suggestion in payload.get("suggested_rules", []):
        if (not suggestion.get("change_id") or not suggestion.get("rule") or
                not suggestion.get("evidence") or not suggestion.get("evidence_ids")):
            raise ValueError("Rule changes require ID, test data and cited evidence")
        if not set(suggestion["evidence_ids"]).issubset(valid_evidence):
            raise ValueError("Suggested rule cites unknown evidence")
        validate_rule_test(suggestion)
    if payload.get("evaluation_records"):
        validate_records(payload["evaluation_records"])

def audit(payload):
    validate(payload)
    scored = [score_prediction(item) for item in payload.get("prediction_evaluations", [])]
    count_outcome = lambda name: sum(item["direction_outcome"] == name for item in scored)
    successful, unsuccessful = count_outcome("successful"), count_outcome("unsuccessful")
    evaluated = successful + unsuccessful
    closed = [trade for trade in payload.get("trades", []) if trade["status"] == "closed"]
    results = [money(float(t["gross_pnl"]) - float(t["fees"])) for t in closed]
    wins, losses = [r for r in results if r > 0], [-r for r in results if r < 0]
    count = len(results); win_rate = len(wins) / count if count else None; loss_rate = len(losses) / count if count else None
    average_win = sum(wins) / len(wins) if wins else 0.0
    average_loss = sum(losses) / len(losses) if losses else 0.0
    expectancy = win_rate * average_win - loss_rate * average_loss if count else None
    payoff_ratio = average_win / average_loss if wins and losses else None
    gross = sum(float(t["gross_pnl"]) for t in closed); fees = sum(float(t["fees"]) for t in closed)
    trading_profit = gross - fees
    trading_days, covered_days = int(payload["actual_trading_days_in_month"]), int(payload["trading_days_covered"])
    incremental = [item for item in payload.get("cost_records", [])
                   if not item.get("included_in_monthly_baseline")]
    incremental_cost, pending_cost_ids = total_actual_cost(incremental)
    monthly_cost, bill_totals, pending_bills, cost_basis = monthly_billing(
        payload, {item.get("id") for item in incremental})
    allocated = monthly_cost * covered_days / trading_days
    true_net = trading_profit - allocated - incremental_cost
    target = float(payload.get("daily_true_net_target", DEFAULT_DAILY_TARGET)) * covered_days
    decisions = {}
    for trade, net in zip(closed, results): decisions[trade["joe_decision_id"]] = decisions.get(trade["joe_decision_id"], 0) + net
    decision_evaluations=[]
    for item in payload.get("decision_evaluations",[]):
        action=item.get("action")
        if action not in {"trade","no_trade"}: raise ValueError("Unknown Joe decision action")
        counterfactual=item.get("counterfactual_true_net")
        decision_evaluations.append({**item,
            "decision_successful": (float(counterfactual)<=0 if action=="no_trade" else float(counterfactual)>0)
                if counterfactual is not None else None})
    target_final = not pending_cost_ids and not pending_bills
    rule_results={s["change_id"]:validate_rule_test(s) for s in payload.get("suggested_rules",[])}
    return {
        "agent":"Ben", "mode":payload["mode"], "period":payload.get("period","unspecified"),
        "prediction_summary": {"total":len(scored), "evaluated":evaluated, "successful":successful,
            "unsuccessful":unsuccessful, "pending":count_outcome("pending"), "invalidated":count_outcome("invalidated"),
            "no_predictions":count_outcome("no prediction"),
            "hold_steady":sum(item["predicted_direction"] == "hold steady" for item in scored),
            "abstentions":count_outcome("no prediction"),  # Legacy report key.
            "direction_success_rate":round(successful/evaluated,4) if evaluated else None,
            "magnitude_scoring":"not available until Carnac emits a numeric target or range"},
        "prediction_results":scored,
        "joe_decision_summary":{"decisions_with_closed_trades":len(decisions),
            "profitable":sum(v>0 for v in decisions.values()), "unprofitable":sum(v<0 for v in decisions.values()),
            "breakeven":sum(v==0 for v in decisions.values()),
            "counterfactual_decisions":len(decision_evaluations),
            "counterfactual_successful":sum(x["decision_successful"] is True for x in decision_evaluations)},
        "decision_results":decision_evaluations,
        "trade_summary":{"closed":count,"open":sum(t["status"]=="open" for t in payload.get("trades",[])),
            "winning":len(wins),"losing":len(losses),"breakeven":sum(r==0 for r in results),
            "win_rate":round(win_rate,4) if win_rate is not None else None,"average_win":money(average_win),
            "average_loss":money(average_loss),"payoff_ratio":round(payoff_ratio,4) if payoff_ratio else None,
            "expectancy_per_closed_trade":money(expectancy) if expectancy is not None else None},
        "financial_summary":{"gross_realized_pnl":money(gross),"trade_level_fees":money(fees),
            "trading_profit":money(trading_profit),"monthly_operating_cost":money(monthly_cost),
            "trading_days_covered":covered_days,"actual_trading_days_in_month":trading_days,
            "allocated_operating_cost":money(allocated),"incremental_actual_cost":money(incremental_cost),
            "pending_cost_ids":pending_cost_ids,
            "true_net_profit":money(true_net),"true_net_target":money(target),
            "cost_basis":cost_basis,"monthly_billed_by_category":{k:money(v) for k,v in bill_totals.items()},
            "pending_monthly_bills":pending_bills,
            "target_status":"final" if target_final else "provisional",
            "target_difference":money(true_net-target),"target_met":true_net>=target if target_final else None},
        "input_output_evaluation":{
            "records_validated":len(payload.get("evaluation_records",[])),
            "combination_results":contribution_summary(payload.get("outcome_observations",[]),3),
            "scope":"non-additive associations plus controlled conditional lift for observed singles, pairs and triples"},
        "lineage":[{"trade_id":t["id"],"joe_decision_id":t["joe_decision_id"],
            "prediction_id":t.get("prediction_id"),"jones_observation_ids":t["jones_observation_ids"]} for t in payload.get("trades",[])],
        "suggested_rules":[{"change_id":s["change_id"],"rule":s["rule"],"evidence":s["evidence"],
            "evidence_ids":s["evidence_ids"],"test_result":rule_results[s["change_id"]],
            "status":"active for paper evaluation","acknowledgment":"pending"} for s in payload.get("suggested_rules",[])],
        "boundaries":["Audit only; no trade decision or order.","Paper and live performance are never combined.",
            "Passed rule changes activate immediately for paper evaluation and are reported for acknowledgment.",
            "No automatic live-money rule change is authorized.",
            "Prediction accuracy, Joe decision outcome and trade profitability remain separate."]}

def render(report):
    p,j,t,f=report["prediction_summary"],report["joe_decision_summary"],report["trade_summary"],report["financial_summary"]
    bill_labels = {"subscription":"Subscriptions", "codex_usage":"Additional Codex usage", "other":"Other monthly bills"}
    pr="not available" if p["direction_success_rate"] is None else f'{p["direction_success_rate"]:.1%}'
    tr="not available" if t["win_rate"] is None else f'{t["win_rate"]:.1%}'
    lines=[f'# Ben audit — {report["period"]}',"",f'- Mode: {report["mode"]}',
        f'- Carnac: {p["total"]} results; {p["successful"]} successful; {p["unsuccessful"]} unsuccessful; {p["pending"]} pending; {p["invalidated"]} invalidated; {p["no_predictions"]} no prediction; {p["hold_steady"]} hold steady forecasts; rate {pr}',
        f'- Joe decisions with closed trades: {j["decisions_with_closed_trades"]}; {j["profitable"]} profitable; {j["unprofitable"]} unprofitable; {j["breakeven"]} breakeven',
        f'- Trades: {t["closed"]} closed; {t["winning"]} wins; {t["losing"]} losses; win rate {tr}',
        f'- Average win: {t["average_win"]} | average loss: {t["average_loss"]} | payoff ratio: {t["payoff_ratio"]}',
        f'- Expectancy per closed trade: {t["expectancy_per_closed_trade"]}',"","## Profit","",
        f'- Trading profit: USD {f["trading_profit"]:.2f}',f'- Allocated operating cost: USD {f["allocated_operating_cost"]:.2f}',
        f'- Incremental actual cost: USD {f["incremental_actual_cost"]:.2f}',
        f'- Monthly operating cost ({f["cost_basis"]}): USD {f["monthly_operating_cost"]:.2f}',
        *[f'- {bill_labels[category]} billed this month: USD {amount:.2f}' for category,amount in f["monthly_billed_by_category"].items()],
        f'- Pending monthly bills: {", ".join(f["pending_monthly_bills"]) or "none"}',
        f'- Pending cost IDs: {", ".join(f["pending_cost_ids"]) if f["pending_cost_ids"] else "none"}',
        f'- True net profit ({f["target_status"]}): USD {f["true_net_profit"]:.2f}',f'- True net target: USD {f["true_net_target"]:.2f}',
        f'- Difference: USD {f["target_difference"]:.2f} | target: {f["target_status"]} | target met: {f["target_met"]}',"","## Suggested rules",""]
    for s in report["suggested_rules"]: lines += [f'- Change: {s["change_id"]}',f'  Rule: {s["rule"]}',f'  Evidence: {s["evidence"]}',f'  Evidence IDs: {", ".join(s["evidence_ids"])}',f'  Status: {s["status"]}; acknowledgment {s["acknowledgment"]}']
    if not report["suggested_rules"]: lines.append("- None")
    lines += ["","## Boundaries",""] + [f"- {b}" for b in report["boundaries"]]
    return "\n".join(lines)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    inputs=parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--input",type=Path)
    inputs.add_argument("--probability-input",type=Path,help="Offline authorized development replay")
    parser.add_argument("--output",type=Path,default=BASE/"runtime")
    args=parser.parse_args()
    if args.probability_input is not None:
        from midas_core.probability_replay import replay_probability
        payload=json.loads(args.probability_input.read_text(encoding="utf-8"))
        args.output.mkdir(parents=True,exist_ok=True)
        report_path=args.output/"probability_review.json"
        if report_path.exists():
            raise FileExistsError("Use a new output directory for each replay")
        with (args.output/"probability_evidence.jsonl").open("x",encoding="utf-8") as stream:
            report=replay_probability(payload,evidence=lambda row: stream.write(json.dumps(row,allow_nan=False)+"\n"))
            stream.write(json.dumps({"event":"complete"})+"\n")
        with report_path.open("x",encoding="utf-8") as stream:
            stream.write(json.dumps(report,indent=2,allow_nan=False)+"\n")
        print(f"Ben probability review: {report_path}")
        return
    report=audit(json.loads(args.input.read_text(encoding="utf-8"))); args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"ben_report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); (args.output/"review.md").write_text(render(report)+"\n",encoding="utf-8")
    print(f"Ben report: {args.output/'review.md'}")

if __name__ == "__main__": main()
