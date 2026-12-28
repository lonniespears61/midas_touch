"""Account-scoped Webull reads for the trusted local paper runtime."""
import copy
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from midas_core.approved_paper_execution import fresh, snapshot_id
from midas_core.webull_paper import paper_request, read_position_rows, _open_order_count


def equity_usd(balance,account):
    if not isinstance(balance,dict) or balance.get("account_id",account)!=account or balance.get("total_asset_currency")!="USD":
        raise ValueError("Unverified USD account balance")
    equity=Decimal(str(balance["total_net_liquidation_value"]))
    if not equity.is_finite() or equity<=0:
        raise ValueError("Invalid USD net liquidation value")
    return str(equity)


class AccountSnapshotReader:
    """Reconciliation supplies verified costs, owned lots and closeable quantities.

    The local timestamps bound the read interval. They do not certify provider latency.
    A request by ID returns its original evidence. None performs all reads again.
    """
    def __init__(self,client,account,reconcile,clock=lambda:datetime.now(timezone.utc)):
        self.client,self.account,self.reconcile,self.clock=client,account,reconcile,clock
        self.previous={}

    def __call__(self,key):
        if key is not None:
            stored=self.previous[key]
            fresh(stored["observed_at"],self.clock())
            return copy.deepcopy(stored)
        start=self.clock()
        balance=paper_request("balance",self.client.account_v2.get_account_balance,self.account)
        equity=equity_usd(balance,self.account)
        rows=read_position_rows(self.client,self.account)
        count=_open_order_count(self.client.order_v3,self.account)
        ledger=self.reconcile(self.account,tuple(copy.deepcopy(rows)))
        now=self.clock()
        fresh(start.isoformat(),now)
        fresh(ledger["observed_at"],now)
        if (ledger["account"]!=self.account or ledger["coverage_verified"] is not True
                or ledger["unresolved_claims"]!=[]):
            raise ValueError("Incomplete local reconciliation")
        # Provider holdings must agree with reconciled lots in both directions.
        from midas_core.webull_position_observation import _contract_id
        held={}
        stocks={}
        for row in rows:
            contract=_contract_id(row)
            if row.get("instrument_type") in ("EQUITY","STOCK"):
                symbol=row.get("symbol")
                if (not isinstance(symbol,str) or not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}",symbol)
                        or row.get("currency")!="USD" or not row.get("instrument_id")):
                    raise ValueError("Unverified stock holding identity")
                contract=symbol
                stocks[symbol]=str(row["instrument_id"])
            qty=Decimal(str(row["quantity"]))
            if not contract or contract in held or not qty.is_finite() or qty<=0 or qty!=qty.to_integral_value():
                raise ValueError("Unsupported broker holding")
            held[contract]=int(qty)
        positions=ledger["positions"]
        mapped={}
        for p in positions:
            k=p["contract_id"].replace(" ","")
            if (k in mapped or p["account"]!=self.account or type(p["quantity"]) is not int
                or type(p["available_quantity"]) is not int or not 0<=p["available_quantity"]<=p["quantity"]):
                raise ValueError("Unverified closeable quantity")
            if k in stocks:
                identity=p.get("instrument_identity","")
                if not identity.startswith("equity:") or p.get("provider_instrument_id")!=stocks[k]:
                    raise ValueError("Stock listing reconciliation missing")
                category,symbol,security_id=json.loads(identity[len("equity:"):])
                if category!="US_STOCK" or symbol!=k or not security_id:
                    raise ValueError("Stock listing identity mismatch")
            mapped[k]=p["quantity"]
        if mapped!=held:
            raise ValueError("Broker and owned holdings disagree")
        values={}
        for k in ("fees","daily_realized_pnl","committed"):
            amount=Decimal(str(ledger[k]))
            if not amount.is_finite() or (k!="daily_realized_pnl" and amount<0):
                raise ValueError("Invalid reconciliation amount")
            values[k]=str(amount)
        snapshot=dict(account=self.account,equity=equity,positions=copy.deepcopy(positions),
                      ownership_verified=True,open_order_count=count,observed_at=min(start,datetime.fromisoformat(ledger["observed_at"])).isoformat(),**values)
        self.previous={snapshot_id(snapshot):copy.deepcopy(snapshot)}
        return snapshot
