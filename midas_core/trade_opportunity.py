"""Pi's bounded, read-only profit-oriented paper research interface.

Uses authorized exact-contract quote pairs, not underlying direction, midpoint
or simulated fills. No broker calls, account reads, order path or strategy
approval. The caller supplies independently verified source identity, quote
semantics, expiry cutoff and costs. Actual paper fills remain a separate
Ben evaluation input.
"""
from dataclasses import dataclass, field, InitVar
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import re

from midas_core.option_premium_learning import OptionContract
from midas_core.equity_learning_sessions import equity_windows
from midas_core.option_quotes import MAX_QUOTE_AGE_MS
from midas_core.probability_replay import HORIZONS
from midas_core.prospective_outcome_ledger import _iso, _json
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET, session_hours

VERSION = "exact-quote-pair-profit.v2"
MAX_PAIRS = 10000
FRESH = timedelta(milliseconds=MAX_QUOTE_AGE_MS)


def _decimal(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Invalid price or cost") from exc
    if not number.is_finite() or number < 0:
        raise ValueError("Nonfinite or negative price/cost")
    return number


def _id(value):
    return sha256(_json(value).encode()).hexdigest()


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class EquityInstrument:
    """Authorized US equity inventory identity, supplied by verified adapter.

    security_id must identify the same listing/share class across sessions,
    including corporate-action or symbol changes. A ticker alone is not proof.
    Admission (including approved premarket criteria) is verified upstream;
    this research interface neither scans nor grants order authority.
    """
    symbol: str
    category: str
    security_id: str

    def __post_init__(self):
        if (not isinstance(self.symbol,str) or
                not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}",self.symbol) or
                self.category not in ("US_STOCK","US_ETF") or
                not _nonblank(self.security_id)):
            raise ValueError("Exact verified US equity identity required")

    @property
    def provider_id(self):
        return self.symbol

    @property
    def multiplier(self):
        return 1

    @property
    def instrument(self):
        return "equity:" + _json([self.category,self.symbol,self.security_id])


@dataclass(frozen=True)
class VerifiedQuote:
    """Exact quote event/receipt; sizes in contracts or shares, prices in USD."""
    contract: OptionContract | EquityInstrument
    feed: str
    evidence_id: str
    event_at: datetime
    available_at: datetime
    bid: str
    ask: str
    bid_size: int
    ask_size: int
    delay_minutes: int
    provenance: str
    session_kind: str = "regular"
    session_policy: InitVar[dict | None] = None
    session_start: datetime = field(init=False)
    session_end: datetime = field(init=False)

    def __post_init__(self, session_policy):
        if not isinstance(self.contract, (OptionContract, EquityInstrument)):
            raise ValueError("Exact instrument identity required")
        c = self.contract
        event, receipt = utc(self.event_at), utc(self.available_at)
        day = event.astimezone(ET).date()
        if isinstance(c, OptionContract):
            # Preserve the existing same-day standard SPY option scope.
            match = re.fullmatch(r"SPY *(\d{6})([CP])(\d{8})", c.provider_id)
            if (not match or c.underlying != "SPY" or c.expiration != day or
                    c.multiplier != 100 or match[1] != day.strftime("%y%m%d") or
                    match[2] != ("C" if c.right == "call" else "P") or
                    Decimal(match[3])/1000 != _decimal(c.strike)):
                raise ValueError("Unverified same-day SPY contract identity")
            if self.session_kind != "regular" or session_policy is not None:
                raise ValueError("Option research requires verified core session")
            bounds = session_hours(day)
        else:
            if self.session_kind not in ("regular","premarket","afterhours"):
                raise ValueError("Unknown equity session")
            bounds = equity_windows(day,session_policy).get(self.session_kind)
        if (not bounds or not utc(bounds[0]) <= event < utc(bounds[1]) or
                not event <= receipt <= event+FRESH or
                type(self.delay_minutes) is not int or self.delay_minutes != 0):
            raise ValueError("Quote outside verified session, stale or delayed")
        bid, ask = _decimal(self.bid), _decimal(self.ask)
        if (not 0 < bid <= ask or
                type(self.bid_size) is not int or self.bid_size <= 0 or
                type(self.ask_size) is not int or self.ask_size <= 0 or
                not _nonblank(self.feed) or not _nonblank(self.evidence_id) or
                self.provenance not in ("forward_observation", "synthetic")):
            raise ValueError("Incomplete quote identity, sides, size or provenance")
        for name, value in (("event_at", event), ("available_at", receipt),
                            ("bid", bid), ("ask", ask),
                            ("session_start",utc(bounds[0])),("session_end",utc(bounds[1]))):
            object.__setattr__(self, name, value)

    @property
    def instrument_type(self):
        if isinstance(self.contract,OptionContract):
            return "option"
        return "stock" if self.contract.category=="US_STOCK" else "etf"

    @property
    def quantity_unit(self):
        return "contracts" if self.instrument_type=="option" else "shares"

    def record(self):
        return dict(contract=self.contract.instrument, feed=self.feed,
                    evidence_id=self.evidence_id, event_at=_iso(self.event_at),
                    available_at=_iso(self.available_at), bid=str(self.bid),
                    ask=str(self.ask), bid_size=self.bid_size,
                    ask_size=self.ask_size, delay_minutes=self.delay_minutes,
                    provenance=self.provenance, instrument_type=self.instrument_type,
                    quantity_unit=self.quantity_unit, session_kind=self.session_kind,
                    session_start=_iso(self.session_start),session_end=_iso(self.session_end))


@dataclass(frozen=True)
class QuotePair:
    entry: VerifiedQuote
    exit: VerifiedQuote

    def __post_init__(self):
        if not isinstance(self.entry, VerifiedQuote) or not isinstance(self.exit, VerifiedQuote):
            raise ValueError("Verified quote pair required")
        a,b = self.entry,self.exit
        if ((a.contract,a.feed,a.provenance) != (b.contract,b.feed,b.provenance)
                or (a.session_kind,a.session_start,a.session_end) !=
                   (b.session_kind,b.session_start,b.session_end)
                or a.available_at >= b.event_at or a.evidence_id == b.evidence_id):
            raise ValueError("Incompatible or nonchronological quote pair")


@dataclass(frozen=True)
class CostEstimate:
    """Round-trip USD estimates for the requested quantity; never actual fees.

    Explicit allocated operating expense is for this estimate only; daily
    actual accounting must allocate the reconciled charge once, not per trade.
    """
    version: str
    quantity: int
    fees: str
    slippage: str
    allocated_operating: str

    def __post_init__(self):
        if not _nonblank(self.version) or type(self.quantity) is not int or self.quantity <= 0:
            raise ValueError("Explicit cost model and quantity required")
        for field in ("fees", "slippage", "allocated_operating"):
            object.__setattr__(self, field, _decimal(getattr(self, field)))

    @property
    def total(self):
        return self.fees+self.slippage+self.allocated_operating

    def record(self):
        return dict(version=self.version, quantity=self.quantity,
                    fees=str(self.fees), slippage=str(self.slippage),
                    allocated_operating=str(self.allocated_operating),
                    estimated_total=str(self.total))


def assess(quote, pairs, *, as_of, horizon_minutes, exit_cutoff,
           costs, min_support):
    """Return one empirical candidate or an explicit no-trade research result.

    No transfer across contracts/feeds, no extrapolation of underlying moves.
    Match exact historical entry bid/ask to current bid/ask, require the same
    elapsed horizon and displayed size, and use only pairs fully known by
    decision time. Choose chronological nonoverlapping windows, not winners.
    The resulting fraction and mean are descriptive estimates, not calibrated
    probabilities or proof of fillability. The minimum support and verified
    broker exit cutoff are explicit caller policy inputs, not chosen here.
    """
    if (not isinstance(quote, VerifiedQuote) or not isinstance(costs, CostEstimate)
            or type(horizon_minutes) is not int or horizon_minutes not in HORIZONS
            or horizon_minutes <= 1 or type(min_support) is not int
            or not 1 <= min_support <= MAX_PAIRS):
        raise ValueError("Explicit bounded trade research inputs required")
    if not isinstance(pairs,(list,tuple)) or len(pairs)>MAX_PAIRS:
        raise ValueError("Expected bounded verified quote pairs")
    now, cutoff = utc(as_of),utc(exit_cutoff)
    target = quote.event_at+timedelta(minutes=horizon_minutes)
    end = quote.session_end
    if not quote.available_at <= now <= quote.event_at+FRESH:
        raise ValueError("Current quote not fresh and available")
    if not now < cutoff <= end:
        raise ValueError("Verified exit cutoff must be within remaining session")
    factor = Decimal(quote.contract.multiplier*costs.quantity)
    debit = quote.ask*factor
    option=quote.instrument_type=="option"
    base = dict(version=VERSION, provenance=quote.provenance, paper_only=True,
                instrument_type=quote.instrument_type, quantity_unit=quote.quantity_unit,
                instrument_id=quote.contract.provider_id,
                instrument_identity=quote.contract.instrument,
                session_kind=quote.session_kind,
                order_authorized=False, method_selected=False, actual_fills=False,
                contract_id=quote.contract.provider_id,
                contract_identity=quote.contract.instrument, feed=quote.feed,
                as_of=_iso(now), horizon_minutes=horizon_minutes,
                entry=dict(side="buy_to_open" if option else "buy", ask_limit=str(quote.ask),
                           evidence=quote.record(), quantity=costs.quantity),
                exit=dict(side="sell_to_close" if option else "sell", research_target_at=_iso(target),
                          verified_exit_cutoff=_iso(cutoff),
                          estimated_break_even_bid=str(quote.ask+costs.total/factor)),
                costs=costs.record(), minimum_support=min_support,
                purchase_exposure=str(debit),
                estimated_full_purchase_loss_with_costs=str(debit+costs.total),
                probability_net_profit=None, expected_net_profit=None,
                average_positive_net=None, average_negative_net=None,
                worst_observed_net=None, sample_count=0, profitable_count=0,
                evidence_pairs=[], excluded_overlaps=0)
    if option:
        base.update(maximum_premium_at_risk=str(debit),
                    estimated_full_premium_loss_with_costs=str(debit+costs.total))
    def finish(status):
        base["status"]=status
        base["proposal_id"]=_id(base)
        return base

    if target>=cutoff:
        return finish("no_trade_target_beyond_cutoff")
    if min(quote.ask_size,quote.bid_size)<costs.quantity:
        return finish("no_trade_insufficient_displayed_size")

    eligible=[]
    seen={quote.event_at:quote.record()}
    seen_ids={quote.evidence_id:quote.event_at}
    for pair in pairs:
        if not isinstance(pair,QuotePair):
            raise ValueError("Expected verified quote pair")
        a,b=pair.entry,pair.exit
        if ((a.contract,a.feed,a.provenance) !=
                (quote.contract,quote.feed,quote.provenance)):
            raise ValueError("No cross-contract/feed/provenance transfer")
        if b.available_at>now:
            raise ValueError("Future quote outcome forbidden")
        # The same source event cannot contribute two different observations.
        for q in (a,b):
            k=q.event_at
            value=q.record()
            if ((k in seen and seen[k]!=value) or
                    (q.evidence_id in seen_ids and seen_ids[q.evidence_id]!=k)):
                raise ValueError("Conflicting quote evidence")
            seen[k]=value
            seen_ids[q.evidence_id]=k
        if (a.session_kind==quote.session_kind
                and b.event_at-a.event_at==timedelta(minutes=horizon_minutes)
                and a.bid==quote.bid and a.ask==quote.ask
                and a.ask_size>=costs.quantity and b.bid_size>=costs.quantity
                and b.event_at<=cutoff):
            eligible.append(pair)

    # Repeated captures of the same window are not extra samples. Reject
    # conflicting observations at a shared event instead of picking a winner.
    windows={}
    for pair in eligible:
        k=(pair.entry.event_at,pair.exit.event_at)
        if k in windows and windows[k]!=pair:
            raise ValueError("Conflicting or duplicated window evidence")
        windows[k]=pair
    nets=[]
    last=None
    for pair in sorted(windows.values(),key=lambda p:(p.entry.event_at,p.exit.event_at)):
        a,b=pair.entry,pair.exit
        if last is not None and a.event_at<=last:
            base["excluded_overlaps"]+=1
            continue
        last=b.event_at
        # Ask-to-bid captures the spread. Slippage is an additional estimate,
        # not another spread charge; actual fills and costs are separate.
        net=(b.bid-a.ask)*factor-costs.total
        nets.append(net)
        base["evidence_pairs"].append(dict(
            entry_id=a.evidence_id, exit_id=b.evidence_id,
            entry_at=_iso(a.event_at), exit_at=_iso(b.event_at),
            entry_ask=str(a.ask), exit_bid=str(b.bid), estimated_net=str(net)))
    base["sample_count"]=len(nets)
    wins=[x for x in nets if x>0]
    losses=[x for x in nets if x<0]
    base["profitable_count"]=len(wins)
    if len(nets)<min_support:
        return finish("insufficient_evidence")
    base.update(probability_net_profit=str(Decimal(len(wins))/len(nets)),
                expected_net_profit=str(sum(nets)/len(nets)),
                average_positive_net=str(sum(wins)/len(wins)) if wins else None,
                average_negative_net=str(sum(losses)/len(losses)) if losses else None,
                worst_observed_net=str(min(nets)))
    # Positive mean is a research screen only. No risk approval, minimum
    # probability, automatic strategy selection or actual order creation.
    return finish("research_candidate" if sum(nets)>0 else "no_trade_nonpositive_mean")
