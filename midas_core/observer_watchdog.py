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


def flat(row):
    return (row.get("journal_account_matched") is True
            and row.get("positive_usd_equity") is True
            and row.get("order_authorized") is False
            and all(type(row.get(k)) is int and row[k] == 0
                    for k in ("position_count", "open_order_count")))


def sample(path, now):
    """For a Healthchecks cron check each weekday minute from 09:00 to 15:59 ET."""
    if now.utcoffset() is None:
        raise ValueError("Aware clock required")
    local = now.astimezone(ET)
    if local.weekday() >= 5 or not 9 <= local.hour < 16:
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
            if stamp > now or stamp.astimezone(ET).date() != day:
                raise ValueError("Invalid evidence time")
            return stamp, json.loads(result[1])

        started, startup = latest("startup")
        if startup.get("configuration_present") is not True or startup.get("order_authorized") is not False:
            return "fail"
        completed = started
        if bounds:
            opening, end = bounds
            pre, account = latest("preflight")
            inv, inventory = latest("inventory")
            if not (started <= pre == inv and flat(account)
                    and inventory.get("status") in ("observed", "legacy")):
                return "fail"
            completed = inv
            if local >= opening:
                at, positions = latest("positions")
                if (at < opening or not flat(positions) or positions.get("gap") is not False
                        or datetime.fromisoformat(positions["observed_at"]) != at):
                    return "fail"
                completed = at
                if local < end:
                    # Three-minute observer with 30 seconds of scheduling allowance.
                    forward, row = latest("forward")
                    ben, grades = latest("ben")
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
            return response.status == 200


def run(path, now, *, send=False):
    try:
        result = sample(path, now)
    except Exception:
        result = "fail"
    if send and result != "idle":
        try:
            if not ping(os.environ.get("MIDAS_HEALTHCHECKS_URL", ""), result):
                return "delivery_failed"
        except Exception:
            return "delivery_failed"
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
