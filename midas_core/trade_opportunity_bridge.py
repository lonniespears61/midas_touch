"""Bounded read-only adapter from collector captures to Pi opportunity research.

The collector owns capture and inventory. This module never starts it, calls
a provider, modifies its database, places orders or backfills forecasts.
Scope is a trusted caller's independently verified source/identity/admission
record; a raw collector snapshot or a caller string alone proves none of it.
"""
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3

from midas_core.trade_opportunity import (
    EquityInstrument, OptionContract, VerifiedQuote, QuotePair, CostEstimate,
    FRESH, MAX_PAIRS, assess, _id,
)
from midas_core.probability_replay import HORIZONS
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc

FEED = "webull.openapi.sandbox.market-data.v3"
MAX_ROWS = 10000
MAX_LOOKBACK = timedelta(days=7)


@dataclass(frozen=True)
class SnapshotScope:
    """Explicit verified source mapping; evidence references must be auditable.

    valid_from is the earliest verified admission and unbroken identity/basis
    interval. A corporate action or changed provider identity requires a new
    interval; no implied historical continuity. Size and USD semantics must
    be verified independently, not inferred from numeric magnitudes.
    """
    instrument: OptionContract | EquityInstrument
    provider_instrument_id: str
    valid_from: datetime
    verified_at: datetime
    verification_id: str
    size_unit: str
    session_policy: dict | None = None

    def __post_init__(self):
        if not isinstance(self.instrument,(OptionContract,EquityInstrument)):
            raise ValueError("Exact authorized instrument required")
        expected="contracts" if isinstance(self.instrument,OptionContract) else "shares"
        if (self.size_unit!=expected or
                not isinstance(self.provider_instrument_id,str) or not self.provider_instrument_id.strip() or
                not isinstance(self.verification_id,str) or not self.verification_id.strip() or
                utc(self.valid_from)>utc(self.verified_at) or
                (self.session_policy is not None and not isinstance(self.session_policy,dict))):
            raise ValueError("Verified mapping, admission, units and knowledge time required")

    @property
    def category(self):
        return "US_OPTION" if isinstance(self.instrument,OptionContract) else self.instrument.category

    @property
    def symbol(self):
        return self.instrument.provider_id


class Ineligible(ValueError):
    """Reason code safe to report without exposing raw data or credentials."""


def _identifier(value):
    if type(value) not in (str,int) or not str(value).strip():
        return None
    return str(value)


def _integer(value):
    if type(value) is int:
        return value
    if isinstance(value,str) and value.isascii() and value.isdigit():
        return int(value)
    raise Ineligible("unknown_quantity_or_multiplier")


def _multiplier(value):
    # Webull emits exact integral multipliers as decimal strings. Keep
    # displayed-size parsing strict; this exception is for metadata only.
    if type(value) is int:
        return value
    if (isinstance(value, str) and value.isascii() and len(value) <= 64
            and value.split(".")[0].isdigit()
            and (value.count(".") == 0 or (value.count(".") == 1
                 and value.split(".")[1] and set(value.split(".")[1]) == {"0"}))):
        return int(value.split(".")[0])
    raise Ineligible("unknown_quantity_or_multiplier")


def _event(value):
    # Existing quote_status verifies epoch milliseconds, not bar timestamps,
    # last-trade times, receipt times or a guessed seconds-to-ms conversion.
    if type(value) is not int or not 10**12 <= value < 10**13:
        raise Ineligible("unknown_quote_timestamp")
    return datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=value)


def _normalize(scope, received, status, raw, now):
    if status!="received_unverified":
        raise Ineligible("snapshot_not_received")
    try:
        data=json.loads(raw)
        if not isinstance(data,dict):
            raise Ineligible("unsupported_snapshot_shape")
        receipt=utc(datetime.fromisoformat(received))
        if (_iso(receipt)!=received or data.get("received_at")!=received or
                receipt>now or receipt<utc(scope.valid_from)):
            raise Ineligible("unverified_receipt")
        if data.get("provider")!=FEED or data.get("symbol")!=scope.symbol:
            raise Ineligible("unverified_source_or_symbol")
        if type(data.get("delay_minutes")) is not int or data["delay_minutes"]!=0:
            raise Ineligible("unknown_or_nonzero_delay")
        event=_event(data.get("quote_time"))
        if not utc(scope.valid_from)<=event<=receipt<=event+FRESH:
            raise Ineligible("stale_or_outside_identity_interval")
        # Collector session is the mode, not independent proof of session;
        # VerifiedQuote checks actual calendar/policy bounds as well.
        kind=data.get("session")
        if kind not in ("regular","premarket","afterhours"):
            raise Ineligible("unknown_session")
        instrument=scope.instrument
        contract=data.get("contract")
        if isinstance(instrument,OptionContract):
            if not isinstance(contract,dict):
                raise Ineligible("missing_contract_metadata")
            if (contract.get("symbol")!=scope.symbol or
                    contract.get("underlying_symbol")!=instrument.underlying or
                    contract.get("expiration_date")!=instrument.expiration.isoformat() or
                    str(contract.get("option_type","")).lower() not in
                        (instrument.right,instrument.right[0]) or
                    Decimal(str(contract.get("strike_price")))!=Decimal(instrument.strike) or
                    _multiplier(contract.get("multiplier"))!=instrument.multiplier or
                    _identifier(contract.get("instrument_id"))!=scope.provider_instrument_id):
                raise Ineligible("contract_metadata_mismatch")
            if data.get("instrument_id") is not None and _identifier(data["instrument_id"])!=scope.provider_instrument_id:
                raise Ineligible("instrument_identity_mismatch")
        elif _identifier(data.get("instrument_id"))!=scope.provider_instrument_id:
            raise Ineligible("instrument_identity_mismatch")
        # Never accept a conflicting currency. An absent currency is covered
        # only by the independently verified USD scope described above.
        for item in (data,contract if isinstance(contract,dict) else {}):
            for field in ("currency","currency_code"):
                if item.get(field) is not None and item[field]!="USD":
                    raise Ineligible("non_usd_or_unknown_currency")
        if any(data.get(k) is None for k in ("bid","ask","bid_size","ask_size")):
            raise Ineligible("missing_quote_side_or_size")
        ident=_id([FEED,scope.category,scope.symbol,received,"snapshot",
                   data.get("quote_time"),scope.verification_id])
        return VerifiedQuote(instrument,FEED,ident,event,receipt,data["bid"],data["ask"],
                             _integer(data["bid_size"]),_integer(data["ask_size"]),
                             data["delay_minutes"],"forward_observation",kind,scope.session_policy)
    except Ineligible:
        raise
    except (ValueError,TypeError,KeyError,InvalidOperation,OverflowError):
        raise Ineligible("invalid_quote_or_metadata") from None


def _same_market_fields(q):
    # Repeated receipt of one unchanged source event is not another sample.
    return (q.bid,q.ask,q.bid_size,q.ask_size,q.session_kind,q.session_start,q.session_end)


def read_snapshot_window(source, scope, *, start, as_of, synthetic=False, receipt_end=None):
    """Read a bounded historical window; no forecast or order issuance.

    The caller independently verifies scope and restricts authorized research
    dates. Both actual event and receipt times are preserved.
    """
    now=utc(as_of)
    if (not isinstance(scope,SnapshotScope) or type(synthetic) is not bool
            or utc(scope.verified_at)>now or not timedelta(0)<now-utc(start)<=MAX_LOOKBACK):
        raise ValueError("Bounded verified snapshot window required")
    upper=now if receipt_end is None else utc(receipt_end)
    if not utc(start)<upper<=now:
        raise ValueError("Invalid historical receipt boundary")
    start=max(utc(start),utc(scope.valid_from))
    path=Path(source).resolve(strict=True)
    report=dict(instrument=scope.symbol,category=scope.category,
                verification_id=scope.verification_id,as_of=_iso(now),
                order_authorized=False,actual_fills=False,method_selected=False,
                rows=0,eligible_events=0,matched_pairs=0,excluded={},
                assessment=None,receipt_end=_iso(upper),provenance="synthetic" if synthetic else "forward_observation")
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=15)) as db:
        db.execute("PRAGMA query_only=ON")
        columns={row[1] for row in db.execute("PRAGMA table_info(captures)")}
        if not {"received","category","symbol","kind","status","payload"}<=columns:
            raise ValueError("Unsupported collector captures schema")
        # Use the collector's market cursor index, never scan all instruments.
        indexes={row[1] for row in db.execute("PRAGMA index_list(captures)")}
        if "captures_market_cursor" not in indexes:
            report["status"]="missing_bounded_market_index"
            return report,{},None
        index_columns=[row[2] for row in db.execute("PRAGMA index_info(captures_market_cursor)")]
        if index_columns[:4]!=["category","symbol","kind","received"]:
            raise ValueError("Unexpected market cursor index")
        rows=db.execute("""SELECT received,status,payload FROM captures
            INDEXED BY captures_market_cursor
            WHERE category=? AND symbol=? AND kind='snapshot'
              AND received>=? AND received<=?
            ORDER BY received LIMIT ?""",
            (scope.category,scope.symbol,_iso(start),_iso(upper),MAX_ROWS+1)).fetchall()
    report["rows"]=len(rows)
    if len(rows)>MAX_ROWS:
        report["status"]="bounded_window_exceeded"
        return report,{},None
    rejected=Counter()
    events={}
    conflicts=set()
    latest=None
    for received,status,raw in rows:
        latest=None
        try:
            q=_normalize(scope,received,status,raw,upper)
            if synthetic:
                # Injected-time verification must never yield forward provenance.
                from dataclasses import replace
                q=replace(q,provenance="synthetic",session_policy=scope.session_policy)
            latest=q
            existing=events.get(q.event_at)
            if existing is None:
                events[q.event_at]=q
            elif _same_market_fields(existing)!=_same_market_fields(q):
                conflicts.add(q.event_at)
                rejected["conflicting_quote_event"]+=1
            else:
                rejected["repeated_quote_event"]+=1
        except Ineligible as exc:
            rejected[str(exc)]+=1
    for event in conflicts:
        events.pop(event,None)
    report["excluded"]=dict(sorted(rejected.items()))
    report["eligible_events"]=len(events)
    report["status"]="snapshot_window_read"
    return report,events,latest


def evaluate(source, scope, *, costs, horizon_minutes, exit_cutoff,
             min_support, lookback, clock=None):
    """One bounded current opportunity assessment and explicit coverage gaps.

    No historical forecast issuance: production clock is real UTC; injected
    clocks are for deterministic verification only. History is restricted to
    actual receipts known at decision time. The caller must independently
    approve and verify the scope; no order authorization is ever returned.
    """
    if (not isinstance(scope,SnapshotScope) or not isinstance(costs,CostEstimate) or
            type(horizon_minutes) is not int or horizon_minutes not in HORIZONS or
            horizon_minutes<=1 or type(min_support) is not int or
            not 1<=min_support<=MAX_PAIRS or
            not isinstance(lookback,timedelta) or not timedelta(0)<lookback<=MAX_LOOKBACK):
        raise ValueError("Bounded research scope and explicit policy required")
    now=utc(clock() if clock is not None else datetime.now(timezone.utc))
    if utc(scope.verified_at)>now:
        raise ValueError("Scope verification not yet available")
    report,events,latest=read_snapshot_window(source,scope,start=now-lookback,
                                                as_of=now,synthetic=clock is not None)
    if report["status"]!="snapshot_window_read":
        return report
    if latest is None or latest.event_at not in events or not latest.available_at<=now<=latest.event_at+FRESH:
        report["status"]="no_fresh_eligible_current_quote"
        return report
    current=events[latest.event_at]
    horizon=timedelta(minutes=horizon_minutes)
    pairs=[]
    for t,entry in sorted(events.items()):
        exit=events.get(t+horizon)
        if (exit is None or entry.session_kind!=current.session_kind or
                entry.session_start!=exit.session_start or entry.session_end!=exit.session_end or
                entry.available_at>=exit.event_at or entry.bid!=current.bid or entry.ask!=current.ask):
            continue
        pairs.append(QuotePair(entry,exit))
    report["matched_pairs"]=len(pairs)
    if len(pairs)>MAX_PAIRS:
        report["status"]="bounded_pair_limit_exceeded"
        return report
    # Do not backdate a proposal after a slow database read. Test-clock
    # assessments remain explicitly synthetic, never actual forecasts.
    decision_time=now if clock is not None else datetime.now(timezone.utc)
    if not current.available_at<=decision_time<=current.event_at+FRESH:
        report["status"]="current_quote_expired_during_read"
        return report
    if not decision_time<utc(exit_cutoff)<=current.session_end:
        report["status"]="no_remaining_verified_exit_window"
        return report
    report["assessment"]=assess(current,pairs,as_of=decision_time,horizon_minutes=horizon_minutes,
                                exit_cutoff=exit_cutoff,costs=costs,min_support=min_support)
    report["status"]=report["assessment"]["status"]
    return report
