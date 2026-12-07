"""Offline, audited operator recovery. No broker client, retry or order submission."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from midas_core.orchestrator import PaperOrchestrator
from midas_core.recovery_lock import exclusive_operation


def migrate(database):
    """Add recovery evidence beside existing claims without rewriting their identity."""
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS webull_paper_submissions (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
            client_id TEXT NOT NULL UNIQUE, PRIMARY KEY (account_key, order_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_claim_resolution (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, actor TEXT NOT NULL,
            evidence TEXT NOT NULL, resolved_at TEXT NOT NULL,
            PRIMARY KEY(account_key, order_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_terminal_evidence (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, detail TEXT NOT NULL,
            observed_at TEXT NOT NULL, PRIMARY KEY(account_key, order_id))""")

        db.execute("""CREATE TABLE IF NOT EXISTS paper_broker_ack (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, observed_at TEXT NOT NULL,
            PRIMARY KEY(account_key, order_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_order_terms (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, contract TEXT NOT NULL,
            side TEXT NOT NULL, quantity INTEGER NOT NULL, PRIMARY KEY(account_key, order_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_observed_detail (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, detail TEXT NOT NULL,
            PRIMARY KEY(account_key, order_id))""")

        db.execute("""CREATE TABLE IF NOT EXISTS paper_approval_evidence (
            account_key TEXT NOT NULL, order_id TEXT NOT NULL, approved_at TEXT NOT NULL, metadata TEXT NOT NULL,
            PRIMARY KEY(account_key,order_id))""")
        db.execute("""CREATE VIEW IF NOT EXISTS paper_submission_state AS
            SELECT s.account_key,s.order_id,s.client_id,
            CASE WHEN t.order_id IS NOT NULL THEN 'terminal'
                 WHEN r.order_id IS NOT NULL THEN 'confirmed_not_placed'
                 WHEN a.order_id IS NOT NULL THEN 'acknowledged'
                 ELSE 'uncertain' END AS state
            FROM webull_paper_submissions s
            LEFT JOIN paper_terminal_evidence t USING(account_key,order_id)
            LEFT JOIN paper_claim_resolution r USING(account_key,order_id)
            LEFT JOIN paper_broker_ack a USING(account_key,order_id)""")


def resolve_submission_locked(database, account_key, order_id, actor, evidence, client_id=None):
    if not all(isinstance(v, str) and v.strip() for v in (actor, evidence)):
        raise ValueError("Actor and authoritative broker evidence required")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT client_id FROM webull_paper_submissions WHERE account_key=? AND order_id=?",
            (account_key, order_id)).fetchone()
        if not row or (client_id is not None and row[0] != client_id):
            raise ValueError("No matching paper claim")
        if db.execute("SELECT 1 FROM paper_terminal_evidence WHERE account_key=? AND order_id=?",
                      (account_key, order_id)).fetchone():
            raise ValueError("Claim already has terminal broker evidence")
        if db.execute("SELECT 1 FROM paper_broker_ack WHERE account_key=? AND order_id=?",
                      (account_key, order_id)).fetchone():
            raise ValueError("Broker already acknowledged the claim")
        db.execute("INSERT INTO paper_claim_resolution VALUES (?,?,?,?,?)",
                   (account_key, order_id, actor, evidence,
                    datetime.now(timezone.utc).isoformat()))



def resolve(database, packet):
    if not Path(database).is_file():
        raise ValueError("Existing journal required")
    common = ("actor", "evidence", "id", "outcome")
    if not all(isinstance(packet.get(k), str) and packet[k].strip() for k in common):
        raise ValueError("Explicit identity, outcome, operator and evidence reference required")
    key, actor, evidence = (packet[k] for k in ("id", "actor", "evidence"))
    if packet["outcome"] in {"confirmed_complete", "confirmed_no_effect"}:
        with exclusive_operation(database), PaperOrchestrator(database) as queue:
            row = queue.db.execute("SELECT status FROM events WHERE id=?", (key,)).fetchone()
            if row == ("running",):
                queue.recover_claim(key)
            queue._resolve_reconciled(key, outcome=packet["outcome"], actor=actor, evidence=evidence)
    elif packet["outcome"] == "confirmed_not_placed":
        if not all(isinstance(packet.get(k), str) and packet[k].strip() for k in ("paper_account_id", "client_order_id")):
            raise ValueError("Exact account and client order identity required")
        account_key = hashlib.sha256(packet["paper_account_id"].encode()).hexdigest()
        with exclusive_operation(database):
            migrate(database)
            resolve_submission_locked(database, account_key, key, actor, evidence, packet["client_order_id"])
    else:
        raise ValueError("Uncertain or unsupported outcome")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("evidence_packet", type=Path)
    args = parser.parse_args()
    from time import monotonic
    start=monotonic()
    print("Starting offline recovery verification",flush=True)
    try:
        resolve(args.database, json.loads(args.evidence_packet.read_text(encoding="utf-8-sig")))
    except Exception as exc:
        raise SystemExit(f"Recovery failed ({type(exc).__name__}). No order action.") from None
    print(f"Audited recovery recorded in {monotonic()-start:.2f}s. No order action.")


if __name__ == "__main__":
    main()
