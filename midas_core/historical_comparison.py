"""Compare independently evaluated historical candidates on matched sessions."""
import math
import statistics

def paired_net(candidate, baseline):
    """Compare final daily net values; never drop an incomplete session."""
    a, b = candidate["sessions"], baseline["sessions"]
    dates = [r["session"] for r in a]
    other = [r["session"] for r in b]
    if set(dates) != set(other):
        raise ValueError(f"Missing candidate sessions {sorted(set(other)-set(dates))}, missing baseline sessions {sorted(set(dates)-set(other))}")
    if not dates or dates != sorted(set(dates)) or dates != other:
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


def compare(packet):
    from midas_core.paper_session import replay
    if packet.get("comparison_evidence_verified") is not True:
        raise ValueError("Comparison requires verified matched source coverage")
    reports = {name: replay(packet, candidate=name)
               for name in ("combined", "jones", "carnac")}
    return {"reports": reports,
            "combined_minus_jones": paired_net(reports["combined"], reports["jones"]),
            "combined_minus_carnac": paired_net(reports["combined"], reports["carnac"])}


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = compare(json.loads(args.input.read_text(encoding="utf-8-sig")))
    from midas_core.atomic_output import write_json_new
    write_json_new(args.output, result)
