"""Ben: deterministic paper-performance auditor for Midas."""

import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_MONTHLY_COST = 20.59
DEFAULT_DAILY_TARGET = 10.0
PREDICTION_OUTCOMES = {"successful", "unsuccessful", "pending"}


def _money(value):
    return round(float(value) + 0.0, 2)


def validate(payload):
    mode = payload.get("mode")
    if mode not in {"paper", "live"}:
        raise ValueError("Mode must be paper or live")
    trading_days = int(payload["actual_trading_days_in_month"])
    covered_days = int(payload["trading_days_covered"])
    if trading_days <= 0 or covered_days < 0 or covered_days > trading_days:
        raise ValueError("Trading-day counts are invalid")

    prediction_ids = set()
    for item in payload.get("predictions", []):
        if item.get("id") in prediction_ids:
            raise ValueError("Prediction IDs must be unique")
        prediction_ids.add(item.get("id"))
        if not item.get("id") or item.get("outcome") not in PREDICTION_OUTCOMES:
            raise ValueError("Prediction must have an ID and valid outcome")

    trade_ids = set()
    for trade in payload.get("trades", []):
        trade_id = trade.get("id")
        if not trade_id or trade_id in trade_ids:
            raise ValueError("Trade IDs must be present and unique")
        trade_ids.add(trade_id)
        if trade.get("mode", mode) != mode:
            raise ValueError("Paper and live records cannot be combined")
        if trade.get("status") not in {"open", "closed"}:
            raise ValueError("Trade status must be open or closed")
        if trade.get("status") == "closed":
            if "gross_pnl" not in trade or "fees" not in trade:
                raise ValueError("Closed trades require gross_pnl and fees")
            if float(trade["fees"]) < 0:
                raise ValueError("Trade fees cannot be negative")


def audit(payload):
    validate(payload)
    predictions = payload.get("predictions", [])
    successful = sum(item["outcome"] == "successful" for item in predictions)
    unsuccessful = sum(item["outcome"] == "unsuccessful" for item in predictions)
    pending = sum(item["outcome"] == "pending" for item in predictions)
    evaluated = successful + unsuccessful

    closed = [trade for trade in payload.get("trades", []) if trade["status"] == "closed"]
    results = [_money(float(trade["gross_pnl"]) - float(trade["fees"])) for trade in closed]
    wins = [result for result in results if result > 0]
    losses = [-result for result in results if result < 0]
    breakeven = sum(result == 0 for result in results)
    count = len(results)

    win_rate = len(wins) / count if count else None
    loss_rate = len(losses) / count if count else None
    average_win = sum(wins) / len(wins) if wins else None
    average_loss = sum(losses) / len(losses) if losses else None
    payoff_ratio = average_win / average_loss if average_win is not None and average_loss else None
    expectancy = (
        win_rate * average_win - loss_rate * average_loss
        if win_rate is not None and average_win is not None and average_loss is not None
        else None
    )

    gross_realized = sum(float(trade["gross_pnl"]) for trade in closed)
    fees = sum(float(trade["fees"]) for trade in closed)
    trading_profit = gross_realized - fees

    monthly_cost = float(payload.get("monthly_operating_cost", DEFAULT_MONTHLY_COST))
    if monthly_cost < 0:
        raise ValueError("Monthly operating cost cannot be negative")
    trading_days = int(payload["actual_trading_days_in_month"])
    covered_days = int(payload["trading_days_covered"])
    allocated_cost = monthly_cost * covered_days / trading_days
    true_net = trading_profit - allocated_cost
    daily_target = float(payload.get("daily_true_net_target", DEFAULT_DAILY_TARGET))
    target = daily_target * covered_days

    suggestions = payload.get("suggested_rules", [])
    if any(not isinstance(item, dict) or not item.get("rule") or not item.get("evidence") for item in suggestions):
        raise ValueError("Each suggested rule requires rule and evidence")

    return {
        "agent": "Ben",
        "mode": payload["mode"],
        "period": payload.get("period", "unspecified"),
        "prediction_summary": {
            "total": len(predictions),
            "evaluated": evaluated,
            "successful": successful,
            "unsuccessful": unsuccessful,
            "pending": pending,
            "success_rate": round(successful / evaluated, 4) if evaluated else None,
        },
        "trade_summary": {
            "closed": count,
            "open": sum(trade["status"] == "open" for trade in payload.get("trades", [])),
            "winning": len(wins),
            "losing": len(losses),
            "breakeven": breakeven,
            "win_rate": round(win_rate, 4) if win_rate is not None else None,
            "average_win": _money(average_win) if average_win is not None else None,
            "average_loss": _money(average_loss) if average_loss is not None else None,
            "payoff_ratio": round(payoff_ratio, 4) if payoff_ratio is not None else None,
            "expectancy_per_closed_trade": _money(expectancy) if expectancy is not None else None,
        },
        "financial_summary": {
            "gross_realized_pnl": _money(gross_realized),
            "trade_level_fees": _money(fees),
            "trading_profit": _money(trading_profit),
            "monthly_operating_cost": _money(monthly_cost),
            "trading_days_covered": covered_days,
            "actual_trading_days_in_month": trading_days,
            "allocated_operating_cost": _money(allocated_cost),
            "true_net_profit": _money(true_net),
            "true_net_target": _money(target),
            "target_difference": _money(true_net - target),
            "target_met": true_net >= target,
        },
        "suggested_rules": [
            {"rule": item["rule"], "evidence": item["evidence"], "status": "awaiting explicit approval"}
            for item in suggestions
        ],
        "boundaries": [
            "Audit only; no trade decision or order.",
            "Paper and live performance are never combined.",
            "Suggested rules are not installed automatically.",
            "No success claim is made from win rate alone.",
        ],
    }


def render(report):
    p = report["prediction_summary"]
    t = report["trade_summary"]
    f = report["financial_summary"]
    rate = "not available" if p["success_rate"] is None else f'{p["success_rate"]:.1%}'
    win_rate = "not available" if t["win_rate"] is None else f'{t["win_rate"]:.1%}'
    lines = [
        f'# Ben audit — {report["period"]}',
        "",
        f'- Mode: {report["mode"]}',
        f'- Predictions: {p["total"]} total; {p["successful"]} successful; '
        f'{p["unsuccessful"]} unsuccessful; {p["pending"]} pending; success rate {rate}',
        f'- Closed trades: {t["closed"]}; wins {t["winning"]}; losses {t["losing"]}; '
        f'breakeven {t["breakeven"]}; win rate {win_rate}',
        f'- Average win: {t["average_win"]} | average loss: {t["average_loss"]} | '
        f'payoff ratio: {t["payoff_ratio"]}',
        f'- Expectancy per closed trade: {t["expectancy_per_closed_trade"]}',
        "",
        "## Profit",
        "",
        f'- Gross realized P/L: USD {f["gross_realized_pnl"]:.2f}',
        f'- Trade-level fees: USD {f["trade_level_fees"]:.2f}',
        f'- Trading profit: USD {f["trading_profit"]:.2f}',
        f'- Allocated operating cost: USD {f["allocated_operating_cost"]:.2f}',
        f'- True net profit: USD {f["true_net_profit"]:.2f}',
        f'- True net target: USD {f["true_net_target"]:.2f}',
        f'- Difference: USD {f["target_difference"]:.2f} | target met: {f["target_met"]}',
        "",
        "## Suggested rules",
        "",
    ]
    if report["suggested_rules"]:
        for item in report["suggested_rules"]:
            lines += [
                f'- Rule: {item["rule"]}',
                f'  Evidence: {item["evidence"]}',
                f'  Status: {item["status"]}',
            ]
    else:
        lines.append("- None")
    lines += ["", "## Boundaries", ""] + [f"- {item}" for item in report["boundaries"]]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=BASE / "runtime")
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    report = audit(payload)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "ben_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.output / "review.md").write_text(render(report) + "\n", encoding="utf-8")
    print(f"Ben report: {args.output / 'review.md'}")


if __name__ == "__main__":
    main()
