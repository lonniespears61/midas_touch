"""Research only: no broker access, orders, or strategy authorization."""
import sqlite3
from decimal import Decimal
from datetime import datetime

def timestamp(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError("Timezone required")
    return t

def money(value):
    d = Decimal(str(value))
    if not d.is_finite() or d < 0:
        raise ValueError("Invalid monetary value")
    return d

class ShadowRecorder:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS shadow_opportunities (
                id TEXT PRIMARY KEY, symbol TEXT NOT NULL, catalyst TEXT NOT NULL,
                signal TEXT NOT NULL, decision TEXT NOT NULL, latency_ms REAL NOT NULL,
                entry_time TEXT NOT NULL, entry_ask TEXT NOT NULL, quantity INTEGER NOT NULL,
                entry_cost TEXT NOT NULL, exit_time TEXT, exit_bid TEXT, exit_cost TEXT, net TEXT)""")

    def enter(self, id, symbol, catalyst, signal, decision, quote_time, ask,
              quantity, displayed_size, cost, max_quote_age_seconds=1):
        s,d,q = map(timestamp,(signal,decision,quote_time))
        if not id or not symbol or not catalyst or not s <= d <= q:
            raise ValueError("Invalid opportunity chronology")
        if not 0 <= (q-d).total_seconds() <= max_quote_age_seconds <= 1:
            raise ValueError("Quote outside execution window")
        if type(quantity) is not int or type(displayed_size) is not int or not 0 < quantity <= displayed_size:
            raise ValueError("Insufficient displayed liquidity")
        price, fee = money(ask), money(cost)
        if price == 0:
            raise ValueError("Zero ask")
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO shadow_opportunities VALUES (?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL)",
                       (id,symbol,catalyst,signal,decision,(d-s).total_seconds()*1000,quote_time,str(price),quantity,str(fee)))

    def exit(self, id, quote_time, bid, displayed_size, cost):
        t = timestamp(quote_time)
        price, fee = money(bid), money(cost)
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT entry_time,entry_ask,quantity,entry_cost,exit_time FROM shadow_opportunities WHERE id=?", (id,)).fetchone()
            if not row or row[4] is not None:
                raise ValueError("Unknown or closed opportunity")
            if t <= timestamp(row[0]) or type(displayed_size) is not int or displayed_size < row[2]:
                raise ValueError("Invalid exit quote or liquidity")
            net = (price-Decimal(row[1]))*row[2]-Decimal(row[3])-fee
            db.execute("UPDATE shadow_opportunities SET exit_time=?,exit_bid=?,exit_cost=?,net=? WHERE id=?",
                       (quote_time,str(price),str(fee),str(net),id))
            return net

    def results(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM shadow_opportunities ORDER BY signal,id")]
