"""Daily private summary. No order instructions or raw broker data."""
from datetime import datetime, timezone

from midas_core.launch_ledger import read, save, score
from midas_core.session_calendar import ET


def deliver_once(db, now, kind, text, sender):
    """Claim durably before network I/O. Ambiguous sends require manual review."""
    day = now.astimezone(ET).date().isoformat()
    with db:
        claimed = db.execute("INSERT OR IGNORE INTO newsboy VALUES (?,?,?,?,?)",
                             (day, kind, text, "sending", now.astimezone(timezone.utc).isoformat()))
    if not claimed.rowcount:
        return db.execute("SELECT state FROM newsboy WHERE day=? AND kind=?", (day, kind)).fetchone()[0]
    try:
        ok = sender.send_newsboy(text) is True
    except Exception:
        ok = False
    state = "sent" if ok else "unconfirmed"
    with db:
        db.execute("UPDATE newsboy SET state=? WHERE day=? AND kind=?", (state, day, kind))
    return state


def summary(db, now, actual=None, *, drill=False):
    day = now.astimezone(ET).date().isoformat()
    rows = read(db, day, "forward")
    if any(r["provenance"] != ("synthetic" if drill else "paper_sandbox") for r in rows):
        raise ValueError("Mixed report provenance")
    grades = score(rows, now)
    states = [g["direction_outcome"] for g in grades
              if g["direction_outcome"] not in {"no prediction", "not applicable"}]
    correct = states.count("successful")
    total = correct + states.count("unsuccessful")
    accuracy = f"{correct}/{total} ({correct/total:.1%})" if total else "unavailable"
    stale = sum((r.get("quotes") or {}).get("session_check_passed") is not True for r in rows)
    skipped = sum(r["decision"]["action"] == "do_nothing" for r in rows)
    checks = read(db, day, "positions")
    gaps = sum(bool(c.get("gap")) for c in checks)
    failures = len(read(db, day, "failure"))
    label = "TEST ONLY / SYNTHETIC" if drill else "WEBULL PAPER / FORWARD"
    lines = [f"MIDAS NEWSBOY | {label} | {day}",
             f"{len(rows)} observation decisions, {skipped} abstentions. {len(checks)} position checks.",
             f"Checks with gaps {gaps}. Read errors {failures}. Unverified quote sets {stale}.",
             f"SPY prediction accuracy (15 min diagnostic) {accuracy}. Pending {len(states)-total}."]
    if actual and actual.get("status") == "final":
        lines.extend([f"Closed trades {actual['trades']}. Wins {actual['wins']}, losses {actual['losses']}, flat {actual['flat']} after order fees.",
                      f"USD gross {actual['gross_realized_pnl']}, total costs {actual['total_cost']}, net {actual['true_net_profit']}."])
    else:
        lines.extend(["Trades, wins and losses unverified. Gross, costs and net pending reconciliation.",
                      "No broker submission from this observation task."])
    if not rows:
        lesson = "No observation coverage. Check the PC task and feed."
    elif stale:
        lesson = "Some quotes failed freshness or completeness checks. Review feed delay."
    elif not total:
        lesson = "No scorable forecast pairs. Review forecast timing and coverage."
    else:
        lesson = f"{total-correct} of {total} scored forecasts missed. Review the linked inputs."
    lines.extend(["Lesson — " + lesson, "Rule suggestion — Keep rules unchanged pending independent validation."])
    text = "\n".join(lines)
    save(db, "daily", now, dict(grades=grades, financials=actual, report=text))
    return text
