"""One independent, read-only Windows observer health sample. Never authorizes trading."""
import argparse
import http.client
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from midas_core.session_calendar import ET, session_hours
from midas_core.report_parts import parts


def flat(row):
    return (row.get("journal_account_matched") is True
            and row.get("positive_usd_equity") is True
            and row.get("order_authorized") is False
            and all(type(row.get(k)) is int and row[k] == 0
                    for k in ("position_count", "open_order_count")))


def sample(path, now, *, runtime=False):
    """Keep the original cron-only check separate from full scheduled coverage."""
    if now.utcoffset() is None:
        raise ValueError("Aware clock required")
    local = now.astimezone(ET)
    if not runtime and (local.weekday() >= 5 or not 9 <= local.hour < 16):
        return "idle"
    day = local.date()
    bounds = session_hours(day)
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.5)) as db:
        db.execute("BEGIN")

        def latest(kind):
            result = db.execute(
                "SELECT stamp,payload FROM launch WHERE day=? AND kind=? ORDER BY stamp DESC LIMIT 1",
                (day.isoformat(), kind)).fetchone()
            if result is None:
                raise ValueError("Missing evidence")
            stamp = datetime.fromisoformat(result[0])
            if stamp.utcoffset() is None or stamp > now or stamp.astimezone(ET).date() != day:
                raise ValueError("Invalid evidence time")
            return stamp, json.loads(result[1])

        started, startup = latest("startup")
        if startup.get("configuration_present") is not True or startup.get("order_authorized") is not False:
            return "fail"
        completed = started
        if bounds:
            opening, end = bounds
            pre, account = latest("preflight")
            # Daily settlement writes a second inventory under the same day.
            snapshot = db.execute("SELECT payload FROM launch WHERE day=? AND kind='inventory' AND stamp=?",
                                  (day.isoformat(), pre.astimezone(timezone.utc).isoformat())).fetchone()
            inventory = json.loads(snapshot[0]) if snapshot else {}
            if not (started <= pre and flat(account)
                    and inventory.get("status") in ("observed", "legacy")):
                return "fail"
            completed = pre
            if runtime and local >= opening - timedelta(minutes=26) and local < end:
                news, polls = latest("news")
                if (news < opening - timedelta(minutes=30) or now-news > timedelta(minutes=9)
                        or not polls or not any(p.get("state") in ("ok", "partial") for p in polls)):
                    return "fail"
            if local >= opening:
                at, positions = latest("positions")
                if (at < opening or at >= end + timedelta(minutes=5)
                        or not flat(positions) or positions.get("gap") is not False
                        or datetime.fromisoformat(positions["observed_at"]) != at):
                    return "fail"
                completed = at
                if local < end:
                    # Three-minute observer with 30 seconds of scheduling allowance.
                    forward, row = latest("forward")
                    ben, grades = latest("ben")
                    if runtime:
                        joe, item = latest("joe_baseline_proposal")
                        review, decision = latest("decision_review")
                        proposal = item["proposal"]
                        if not (forward <= joe <= review <= ben
                                and item["provenance"] == "paper_sandbox"
                                and datetime.fromisoformat(item["observed_at"]) == forward
                                and datetime.fromisoformat(item["position_observed_at"]) == at
                                and item["order_authorized"] is proposal["order_authorized"] is False
                                and proposal["research_only"] is True
                                and decision["order_authorized"] is False
                                and decision["decision_id"] == proposal["decision"]["id"]
                                and row["prediction"]["prediction_id"]
                                and row["quotes"]["source"] == "Webull PaperTrade sandbox"):
                            return "fail"
                    q = row["quotes"]
                    if not (now - at <= timedelta(seconds=210) and at <= forward <= ben
                            and isinstance(grades, list) and grades
                            and row.get("mode") == "observation_only"
                            and row.get("provenance") == "paper_sandbox"
                            and row.get("order_authorized") is False
                            and datetime.fromisoformat(row["observed_at"]) == forward
                            and type(row.get("delay_minutes")) is int and row["delay_minutes"] == 0
                            and (forward < opening + timedelta(minutes=5) or row.get("jones"))
                            and row.get("decision", {}).get("action") == "do_nothing"
                            and "market_error" in row and row["market_error"] is None
                            and q.get("order_authorized") is False
                            and q.get("session_check_passed") is True
                            and q.get("all_quotes_fresh_at_receipt") is True
                            and at <= datetime.fromisoformat(q["observed_at"]) <= forward):
                        return "fail"
                elif at < end:  # Short session: require close coverage before idle pings.
                    return "fail"
                elif runtime and (local.hour, local.minute) >= (18, 4):
                    report_at, report = latest("daily")
                    if report_at.astimezone(ET).hour < 18 or not report["report"]:
                        return "fail"
                    for i, body in enumerate(parts(report["report"])):
                        receipt = db.execute(
                            "SELECT state,body FROM newsboy WHERE day=? AND kind=?",
                            (day.isoformat(), "daily" if not i else f"daily-{i+1}")).fetchone()
                        if receipt != ("sent", body):
                            return "fail"
        failure = db.execute("SELECT MAX(stamp) FROM launch WHERE day=? AND kind='failure'",
                             (day.isoformat(),)).fetchone()[0]
        if failure and datetime.fromisoformat(failure) >= completed:
            return "fail"
        return "ok"


def ping(url, result):
    # Fixed host, no redirects, no payload, no URL in logs or process arguments.
    if result not in ("ok", "fail") or not re.fullmatch(
            r"https://hc-ping\.com/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", url):
        return False
    path = "/" + url.rsplit("/", 1)[1] + ("/fail" if result == "fail" else "")
    with closing(http.client.HTTPSConnection("hc-ping.com", timeout=4)) as client:
        client.request("POST", path, body=b"")
        with client.getresponse() as response:
            # Unknown and throttled UUIDs can also return HTTP 200.
            return response.status == 200 and response.read(32).strip() == b"OK"


def deliver(result):
    try:
        if ping(os.environ.get("MIDAS_HEALTHCHECKS_URL", ""), result):
            return result
    except Exception:
        pass
    return "delivery_failed"


def run(path, now, *, send=False):
    try:
        result = sample(path, now)
    except Exception:
        result = "fail"
    if send and result != "idle":
        return deliver(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    path = Path(os.environ["LOCALAPPDATA"]) / "Midas" / "Launch" / "launch.sqlite3"
    result = run(path, datetime.now(timezone.utc), send=args.send)
    print(result)
    return 0 if result in ("ok", "idle") else 1


if __name__ == "__main__":
    raise SystemExit(main())
