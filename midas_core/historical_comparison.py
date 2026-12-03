"""Compare independently evaluated historical candidates on matched sessions."""
import math
import statistics

def paired_net(candidate, baseline):
    """Compare final daily net values; never drop an incomplete session."""
    a, b = candidate["sessions"], baseline["sessions"]
    dates = [r["session"] for r in a]
    if not dates or dates != sorted(set(dates)) or dates != [r["session"] for r in b]:
        raise ValueError("Comparison requires identical chronological sessions")
    differences = []
    for left, right in zip(a, b):
        for row in (left, right):
            f = row["financials"]
            value = f.get("true_net_profit")
            if (row.get("status") == "unresolved_exit" or f.get("target_status") != "final"
                    or type(value) not in (int, float) or not math.isfinite(value)):
                return {"sessions": len(dates), "complete": False, "mean_daily_difference": None,
                        "sample_sd": None, "standard_error": None}
        differences.append(left["financials"]["true_net_profit"] - right["financials"]["true_net_profit"])
    sd = statistics.stdev(differences) if len(differences) > 1 else None
    return {"sessions": len(dates), "complete": True,
            "mean_daily_difference": statistics.mean(differences), "sample_sd": sd,
            "standard_error": sd / math.sqrt(len(differences)) if sd is not None else None}
