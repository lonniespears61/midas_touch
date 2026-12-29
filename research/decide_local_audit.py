"""Offline DECIDE input audit and explicit abstention ledger; never simulates fills.

This is a prerequisite result, not a completed decision-policy backtest.
Reads only the supplied collector snapshot interval. Does not access a broker,
modify source journals, or use OHLC bars as executable option quotes.
"""
import argparse
from collections import Counter,defaultdict
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
import importlib.util
import json
from pathlib import Path
import sqlite3

from midas_core.initial_decisions import decide
from midas_core.session_calendar import ET


def screening(row,receipt):
    """Check observable fields only; this does NOT certify provider size units."""
    reasons=[]
    try:
        event=datetime.fromtimestamp(row['quote_time']/1000,timezone.utc)
        if not 0<=(receipt-event).total_seconds()<=5:reasons.append('stale_quote')
        if type(row.get('delay_minutes')) is not int or row['delay_minutes']!=0:reasons.append('unknown_or_nonzero_delay')
        bid,ask=Decimal(row['bid']),Decimal(row['ask'])
        if not bid.is_finite() or not ask.is_finite() or not 0<bid<=ask:reasons.append('invalid_quote_sides')
        for field in ('bid_size','ask_size'):
            value=Decimal(row[field])
            if not value.is_finite() or value<=0 or value!=value.to_integral_value():reasons.append('invalid_displayed_size');break
        contract=row.get('contract')
        if contract:
            from midas_core.option_premium_learning import OptionContract
            c=OptionContract(row['symbol'],contract['underlying_symbol'],
                datetime.strptime(contract['expiration_date'],'%Y-%m-%d').date(),
                contract['strike_price'],contract['option_type'].lower(),int(Decimal(contract['multiplier'])))
            if (Decimal(contract['multiplier'])!=100 or c.expiration!=event.astimezone(ET).date()
                    or str(contract['instrument_id'])!=str(row['instrument_id'])
                    or contract['currency']!='USD'):reasons.append('contract_metadata_mismatch')
        else:reasons.append('missing_contract_metadata')
        return sorted(set(reasons)),event,ask
    except (KeyError,TypeError,ValueError,InvalidOperation,OverflowError):
        return sorted(set(reasons+['invalid_or_missing_fields'])),None,None


def run(source,output,start,end):
    output.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('decide_existing_risk',Path(__file__).resolve().parents[1]/'agents/agent_03_warren/risk.py')
    riskmodule=importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name]=riskmodule;spec.loader.exec_module(riskmodule)
    # Approved planned replay bank, not a claim about the actual brokerage account.
    bank=Decimal('500');risk=riskmodule.Warren()
    days=defaultdict(Counter);issues=Counter();identities=set();events=set();gaps=[];last={};examples=[]
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True,timeout=15)) as db:
        with (output/'abstention-ledger.jsonl').open('w',encoding='utf-8') as ledger:
            query="SELECT rowid,received,category,symbol,payload FROM captures WHERE kind='snapshot' AND received>=? AND received<? ORDER BY received,rowid"
            for ident,received,category,symbol,payload in db.execute(query,(start,end)):
                receipt=datetime.fromisoformat(received);day=receipt.astimezone(ET).date().isoformat()
                raw=json.loads(payload);reasons,event,ask=screening(raw,receipt)
                d=days[day];d['snapshots']+=1;d[category]+=1
                identities.add((category,symbol))
                if category=='US_OPTION':
                    for reason in reasons:issues[reason]+=1
                    if not reasons:
                        d['option_field_screen_pass']+=1
                        key=(symbol,event.isoformat())
                        if key not in events:
                            events.add(key);d['unique_option_events']+=1
                            previous=last.get(symbol)
                            if previous is not None:gaps.append((event-previous).total_seconds())
                            last[symbol]=event
                        # Zero fees here is an optimistic lower-bound rejection test,
                        # never a fee model or eligibility approval for a transaction.
                        verdict=risk.assess(bank,0,ask*100,daily_realized_pnl=0,fees=0)
                        d['risk_lower_bound_'+('pass' if verdict.approved else verdict.reason)]+=1
                        if len(examples)<5:examples.append(dict(received=received,symbol=symbol,ask=str(ask),risk_lower_bound=verdict.reason))
                trade_type='spy_0dte' if category=='US_OPTION' else 'buy_hold'
                decision=decide(trade_type,[],as_of=receipt,provenance='forward_observation',position=None,scope_id='local-input-audit')
                # No VerifiedQuote is manufactured from an uncertified scope.
                record=dict(timestamp=received,instrument=symbol,source_row=ident,
                    action=decision['action'],quantity=0,price=None,probability_net_profit=None,
                    reason=decision['reason'],field_gaps=reasons,
                    unresolved=['independent_size_units','current_validated_net_profit_forecast','versioned_costs_and_cutoff'],
                    modeled_fill_status='not_submitted',actual_fills=False,
                    trade_costs='0',realized_trading_net='0',bank_before=str(bank),bank_after=str(bank))
                ledger.write(json.dumps(record,sort_keys=True)+'\n')
    daily=[dict(date=day,**counts,modeled_trading_net='0',daily_true_net=None,
                operating_cost='unreconciled',closing_simulated_cash=str(bank),closing_positions=[],
                status='ABSTENTION_ONLY_NOT_POLICY_ACCEPTANCE') for day,counts in sorted(days.items())]
    gaps.sort()
    report=dict(status='RED',scope='actual-data input/abstention audit; not a completed profit-policy replay',
        source=str(source),start=start,end_exclusive=end,starting_simulated_cash='500',
        starting_bank_reference='docs/INVESTMENT_RULES.md',actual_broker_balance=None,
        actual_fills=False,order_authorized=False,daily=daily,field_rejections=dict(issues),
        distinct_instruments=len(identities),option_event_gap_seconds={
            'count':len(gaps),'median':gaps[len(gaps)//2] if gaps else None,
            'maximum':max(gaps) if gaps else None},examples=examples,
        limitations=['Displayed-size units lack independent verification.',
            'Field screening does not establish an eligible quote or current probability.',
            'No certified cost/cutoff/session manifest or net-profit forecasts were supplied.',
            'Zero modeled trading P&L is an abstention result, not proof of profitability.',
            'True net remains unknown without operating costs; broker bank is not inferred.',
            'Full 26-lesson action replay and independent evaluation remain pending.'])
    (output/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--start',required=True);p.add_argument('--end',required=True)
    a=p.parse_args();run(a.source,a.output,a.start,a.end)
