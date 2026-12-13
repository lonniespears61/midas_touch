"""Warren deterministic paper-risk gate. Unresolved inputs fail closed."""
from dataclasses import dataclass
from decimal import Decimal,InvalidOperation
from midas_core.orders import order_fingerprint
from datetime import datetime

@dataclass(frozen=True)
class RiskDecision:
    approved:bool
    reason:str

class Warren:
    def __init__(self,max_exposure=Decimal("0.20"),max_daily_loss=Decimal("0.05"), *, daily_profit_target=Decimal("10"), suspension=None):
        self.max_exposure=Decimal(str(max_exposure)); self.max_daily_loss=Decimal(str(max_daily_loss))
        self.daily_profit_target=Decimal(str(daily_profit_target))
        self.suspension=suspension
        if not all(x.is_finite() and x>0 for x in (self.max_exposure,self.max_daily_loss,self.daily_profit_target)):
            raise ValueError("Risk limits must be finite and positive")
    def assess(self,equity,committed,proposed_cost,daily_realized_pnl=0,fees=0):
        try: equity,committed,cost,pnl,fees=map(lambda x:Decimal(str(x)),(equity,committed,proposed_cost,daily_realized_pnl,fees))
        except InvalidOperation: return RiskDecision(False,"invalid_account_or_cost")
        if not all(x.is_finite() for x in (equity,committed,cost,pnl,fees)) or equity<=0 or committed<0 or cost<=0 or fees<0:
            return RiskDecision(False,"invalid_account_or_cost")
        total=cost+fees
        loss_limit=min(self.daily_profit_target,equity*self.max_daily_loss)
        if -pnl>=loss_limit:return RiskDecision(False,"daily_loss_limit_reached")
        # Long option premium and fees are fully at risk; reserve existing exposure too.
        if pnl-committed-total < -loss_limit:return RiskDecision(False,"projected_daily_loss_limit_exceeded")
        if total>equity*self.max_exposure:return RiskDecision(False,"single_trade_exposure_exceeded")
        if committed+total>equity:return RiskDecision(False,"insufficient_uncommitted_equity")
        return RiskDecision(True,"approved")
    @staticmethod
    def paper_capital_gate(evidence, committed, proposed_cost, fees):
        """Committed includes held and pending risk and unreleased costs, with no profit offsets."""
        if not isinstance(evidence,dict) or evidence.get("coverage_verified") is not True:
            return RiskDecision(False,"missing_capital_coverage")
        try:
            capital,available,power,held,pending,used,cost,fee = map(
                lambda x: Decimal(str(x)), (evidence["authorized"],evidence["uncommitted"],
                    evidence["buying_power"],evidence["held_risk"],evidence["pending_risk"],
                    committed,proposed_cost,fees))
        except (KeyError,InvalidOperation,ValueError):
            return RiskDecision(False,"invalid_capital_evidence")
        if (not all(x.is_finite() and x>=0 for x in (capital,available,power,held,pending,used,cost,fee))
                or capital<=0 or cost<=0 or used!=held+pending or available>capital-used):
            return RiskDecision(False,"invalid_capital_evidence")
        total=cost+fee
        if total>capital*Decimal(".20"):
            return RiskDecision(False,"authorized_trade_limit")
        if used+total>capital*Decimal(".30"):
            return RiskDecision(False,"authorized_combined_limit")
        if total>min(available,power):
            return RiskDecision(False,"insufficient_available_funds")
        return RiskDecision(True,"approved")

    def record(self,decision_id,timestamp,joe_decision_id,order,equity,committed,proposed_cost,
               daily_realized_pnl=0,fees=0,rules_version="warren-v2-bound",held_quantity=None,
               capital_evidence=None):
        if held_quantity is not None:
            quantity = order.get("quantity")
            covered = (order.get("side") == "sell_to_close" and
                       type(quantity) is int and type(held_quantity) is int and
                       0 < quantity <= held_quantity and proposed_cost == 0)
            result = RiskDecision(covered, "covered_close" if covered else "invalid_close")
        else:
            result=self.assess(equity,committed,proposed_cost,daily_realized_pnl,fees)
            if result.approved and order.get("execution_origin")=="webull_paper":
                result=self.paper_capital_gate(capital_evidence,committed,proposed_cost,fees)
            if self.suspension is not None:
                try:
                    blocked=self.suspension.entry_block_reason(datetime.fromisoformat(timestamp))
                except Exception:
                    blocked="anomaly_state_unavailable"
                if blocked:
                    result=RiskDecision(False,blocked)
        return {"id":decision_id,"agent":"Warren","type":"risk_decision","timestamp":timestamp,
                "rules_version":rules_version,"input_ids":[joe_decision_id,order["order_id"]],
                "order_id":order["order_id"],"order_fingerprint":order_fingerprint(order),
                "approved":result.approved,"reason":result.reason,"equity":str(equity),
                "committed":str(committed),"proposed_cost":str(proposed_cost),"fees":str(fees),
                "daily_realized_pnl":str(daily_realized_pnl),"paper_only":True,
                **({"held_quantity":held_quantity} if held_quantity is not None else {})}
