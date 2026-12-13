"""Daily private summary. No order instructions or raw broker data."""
import json
from datetime import timezone

from midas_core.launch_ledger import read, save, score
from midas_core.launch_decisions import decisions
from midas_core.newsboy_ben_report import build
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
    source = "synthetic" if drill else "paper_sandbox"
    rows = read(db, day, "forward")
    trade = (actual or {}).get("review")
    grades = score(rows, now)
    review = decisions(db, day, rows, now, source, trade)
    current = dict(day=day, prediction_grades=grades, decision_review=review, trade_review=trade)
    history = {}
    for key, raw in db.execute("SELECT day,payload FROM launch WHERE kind='daily' AND day<? ORDER BY stamp",
                               (day,)):
        earlier = json.loads(raw).get("session")
        if earlier and earlier["day"] == key and earlier["decision_review"]["provenance"] == source:
            history[key] = earlier
    checks = read(db, day, "positions")
    gaps = sum(bool(c.get("gap")) for c in checks)
    operational = dict(position_gaps=gaps if checks else None, feed_errors=len(read(db, day, "failure")))
    result = build(day, [*history.values(), current], provenance=source, as_of=now.isoformat(),
                   operational=operational)
    actions = [d["action"] for d in review["decisions"]]
    stale = sum((r.get("quotes") or {}).get("session_check_passed") is not True for r in rows)
    extra = [f"Review only — enter {actions.count('enter')}, hold {actions.count('hold')}, "
             f"exit {actions.count('exit')}, skip {actions.count('do_nothing')}.",
             f"Position checks {len(checks)}. Unverified quote sets {stale}."]
    if not rows:
        extra.append("No observation coverage. Check the PC task and feeds.")
    if any(d["reason"] == "round-trip costs unverified" for d in review["decisions"]):
        extra.append("Entry skipped because round-trip costs were unverified.")
    if any("fixed exit due" in d["reason"] for d in review["decisions"]):
        extra.append("Exit bid missing at review. Check open positions manually.")
    text = result["report"] + "\n" + "\n".join(extra)
    save(db, "daily", now, dict(result, grades=grades, session=current, report=text))
    return text


def parts(text):
    """Stay within Telegram limits and use a stable send key for each part."""
    if len(text) <= 3800:
        return [text]
    header, _, body = text.partition("\n")
    chunks = []
    while body:
        stop = len(body) if len(body) <= 3500 else body.rfind("\n", 0, 3500)
        if stop <= 0:
            stop = 3500
        chunks.append(body[:stop])
        body = body[stop:].lstrip("\n")
    return [f"{header} | {i}/{len(chunks)}\n{chunk}" for i, chunk in enumerate(chunks, 1)]
