"""Private forward evidence. Nothing here can submit an order."""
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from midas_core.ben_forward_grading import grade, HORIZON
from midas_core.market_archive import cutoff
from midas_core.paper_fill_report import fill_inventory
from midas_core.ben_trade_review import review
from midas_core.session_calendar import ET, in_core_session



def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def initialize(db, now):
    db.execute("PRAGMA secure_delete=ON")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS launch(
            day TEXT, kind TEXT, stamp TEXT, payload TEXT NOT NULL,
            PRIMARY KEY(day,kind,stamp))""")
        db.execute("""CREATE TABLE IF NOT EXISTS newsboy(
            day TEXT, kind TEXT, body TEXT, state TEXT, stamp TEXT,
            PRIMARY KEY(day,kind))""")
        db.execute("DELETE FROM launch WHERE stamp < ?", (cutoff(now),))
        db.execute("DELETE FROM newsboy WHERE stamp < ?", (cutoff(now),))


def save(db, kind, now, value):
    if now.utcoffset() is None:
        raise ValueError("Aware clock required")
    with db:
        db.execute("INSERT INTO launch VALUES (?,?,?,?)",
                   (now.astimezone(ET).date().isoformat(), kind,
                    now.astimezone(timezone.utc).isoformat(), encode(value)))


def read(db, day, kind):
    return [json.loads(x[0]) for x in db.execute(
        "SELECT payload FROM launch WHERE day=? AND kind=? ORDER BY stamp", (day, kind))]


def score(records, as_of):
    """Pass frozen forecasts and the last eligible observations to Ben."""
    prices = []
    for record in records:
        quotes = record.get("quotes") or {}
        stock = quotes.get("underlying") or {}
        if stock.get("quote_status") != "fresh":
            continue
        stamp = datetime.fromtimestamp(stock["quote_time"]/1000, timezone.utc)
        received = datetime.fromisoformat(stock["received_at"])
        if not in_core_session(stamp) or not in_core_session(received):
            continue
        prices.append((received, dict(stock, id=hashlib.sha256(encode(stock).encode()).hexdigest(),
                                     observed_at=stamp.isoformat(), provenance=record["provenance"],
                                     freshness_verified=True)))
    results = []
    for record in records:
        prediction = record["prediction"]
        at = datetime.fromisoformat(prediction["predicted_at"])
        def latest(boundary):
            return next((q for t, q in reversed(prices) if t <= boundary
                         and q["provenance"] == record["provenance"]), None)
        results.append(grade(prediction, latest(at), latest(at + HORIZON),
                             as_of=as_of.isoformat(), provenance=record["provenance"]))
    return results


def inventory(journal, account, day):
    """Snapshot the operational journal read-only. Never migrate or resolve legacy rows."""
    key = hashlib.sha256(account.encode()).hexdigest()
    uri = Path(journal).resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as source:
        version = source.execute("PRAGMA data_version").fetchone()
        source.execute("BEGIN")
        claims = source.execute("SELECT order_id,client_id FROM webull_paper_submissions WHERE account_key=?",
                                (key,)).fetchall()
        tables = {r[0] for r in source.execute("SELECT name FROM sqlite_master")}
        if "paper_submission_state" not in tables:
            return dict(status="legacy", claims=len(claims), fills=[], incomplete_lineage=len(claims))
        orders = source.execute("""SELECT s.order_id,s.client_id,s.state,a.approved_at,a.metadata
            FROM paper_submission_state s LEFT JOIN paper_approval_evidence a USING(account_key,order_id)
            WHERE s.account_key=?""", (key,)).fetchall()
        if len(orders) != len(claims):
            raise ValueError("Incomplete account coverage")
        inv = fill_inventory(journal, key, account_id=account)
        source.rollback()
        if inv["claim_count"] != len(orders) or version != source.execute("PRAGMA data_version").fetchone():
            raise ValueError("Journal changed during read")
        selected = []
        for order, client, state, stamp, metadata in orders:
            if stamp and datetime.fromisoformat(stamp).astimezone(ET).date().isoformat() == day:
                approval = json.loads(metadata)
                selected.append(dict(order=order, client=client, state=state, approved_at=stamp,
                                     quantity=approval["intent"]["quantity"],
                                     decision=approval["joe_decision_id"], predictions=approval["prediction_ids"],
                                     snapshot=approval["snapshot_id"], execution=approval["execution_id"]))
        ids = {o["client"] for o in selected}
        for f in inv["fills"]:
            filled_today = datetime.fromisoformat(f["filled_time"]).astimezone(ET).date().isoformat() == day
            if filled_today != (f["client_id"] in ids):
                raise ValueError("Fill and session coverage disagree")
        for group in ("fills", "zero_fills"):
            inv[group] = [f for f in inv[group] if f["client_id"] in ids]
        inv.update(orders=selected, status="observed")
        return inv


def settle(inv, day, evidence):
    """Use independently reconciled settlement and costs. Never estimate missing bills."""
    if inv.get("status") != "observed" or inv["unresolved"] or inv["incomplete_lineage"]:
        return None
    if not evidence or evidence.get("session") != day:
        return None
    settlement = evidence["settlement"]
    operating = evidence["operating"]
    result = review(inv, session=day, provenance="Webull PaperTrade",
                    settlement=settlement, operating=operating)
    if result["status"] != "final":
        return None
    daily = result["daily"]
    return dict(daily, review=result, trades=len(result["trades"]), wins=result["wins"],
                losses=result["losses"], flat=result["breakeven"],
                total_cost=str(Decimal(daily["gross_realized_pnl"]) - Decimal(daily["true_net_profit"])))
