"""Jimmy's executive daily review with evidenced news reactions. No provider or order calls.

Read verified local evidence, reuse Ben and Barry's existing calculations, and
hand the concise message to the existing private report transport when ready.
Never turn missing evidence or suspension policy into proof of no activity.
"""
import argparse
from contextlib import closing
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal,InvalidOperation
import json
import os
from pathlib import Path
import re
import sqlite3

from midas_core.ben_daily_learning_review import review as ben_review
from midas_core.paper_fill_report import fill_inventory
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET,session_hours

CREDIBILITY={'official','reported','unverified','independently corroborated','disputed','debunked'}
MAX_SUBJECTS=3
MAX_FILLS=5
LIMIT=3800
EXECUTIVE_FORMAT="Executive report v2"


def _clock(value):
    return utc(datetime.fromisoformat(value.replace('Z','+00:00')))


def _clean(value,limit):
    # Plain text only; no internal IDs, URLs, credentials or arbitrary markup.
    value=' '.join(''.join(c if c.isprintable() else ' ' for c in str(value or '')).split())
    return value if len(value)<=limit else value[:limit-1]+'…'


def _read(path):
    return sqlite3.connect(Path(path).resolve(strict=True).as_uri()+'?mode=ro',
                           uri=True,timeout=15)


def cronkite_section(path,day,now):
    if path is None:
        return ['RED | News journal unavailable. Next: verify collection and reporting.'],'unavailable'
    start=utc(datetime.combine(day,time.min,ET))
    end=utc(datetime.combine(day+timedelta(days=1),time.min,ET))
    with closing(_read(path)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        # Cronkite stores UTC ISO timestamps with variable fractional precision.
        # The prefix bounds include both representations; compare actual clocks.
        rows=db.execute("""SELECT story,source,observed_at,payload FROM observations
                WHERE observed_at>=? AND observed_at<?
                ORDER BY id LIMIT 10001""",
                (start.strftime('%Y-%m-%dT%H:%M:%S'),end.strftime('%Y-%m-%dT%H:%M:%S'))).fetchall()
    if len(rows)>10000:
        raise ValueError('Daily news review exceeds bounded input')
    groups={}
    candidates=set()
    for story,source,stamp,payload in rows:
        seen=_clock(stamp)
        if not start<=seen<=now:
            continue
        item=json.loads(payload)
        if item.get('status') not in CREDIBILITY or not isinstance(item.get('title'),str) or not item['title'].strip():
            raise ValueError('Invalid Cronkite story')
        if item.get('relevance_status')=='candidate':
            candidates.add(story)
        # Keep latest observed revision, including a later denial or correction.
        group=groups.get(story)
        if group is None or seen>=group[0]:
            groups[story]=(seen,source,item)
    relevant=sorted((groups[s] for s in candidates),key=lambda x:(x[2]['status'] in ('official','independently corroborated','reported','debunked','disputed'),x[0]),reverse=True)
    if not relevant:
        return ['RED | No relevant news recorded; coverage unverified. Next: verify source coverage.'],'recorded'
    lines=['GREEN | Potentially relevant stories captured. RED | Market impact not established.']
    for seen,source,item in relevant[:MAX_SUBJECTS]:
        label='supplied claim' if source=='manual' else item.get('source_name') or 'recorded source'
        symbols=item.get('affected_symbols',[])
        if not isinstance(symbols,list):
            raise ValueError('Invalid recorded news scope')
        symbols=[s for s in symbols if isinstance(s,str) and re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,14}',s)]
        relevance='; candidate for '+', '.join(sorted(set(symbols))[:4]) if symbols else '; affected market not established'
        lines.append(f"- {_clean(item['title'],140)} ({_clean(label,35)}; {item['status']}{relevance}).")
    lines.append('Next: compare these candidates with observed market outcomes; verify source coverage and news delivery before claiming an effect.')
    return lines,'recorded'


def news_impact_section(path,day,now,provenance):
    """Report actual matched price reactions, not inferred news causation.

    Reuse Ben's frozen reference/target windows and recorded story identity.
    Select by recency, never by largest price move; no unmeasured headlines.
    A price change is not a demonstrated predictive advantage.
    """
    if path is None:
        return ['News impact: Unverified — no learning ledger.']
    start=utc(datetime.combine(day,time.min,ET))
    from midas_core.prospective_outcome_ledger import _iso
    with closing(_read(path)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if db.execute("SELECT value FROM metadata WHERE name='provenance'").fetchone()!=(provenance,):
            raise ValueError('News evidence provenance mismatch')
        if not all(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone()
                   for name in ('news_observations','news_probes')):
            return ['News impact: Unverified — no matched price evidence.']
        rows=db.execute("""SELECT n.story,n.seen_at,n.ingested_at,n.payload,p.market,
                    p.scheduled_at,p.reference_at,p.target_at,p.evaluated_at,p.result,
                    p.reference,p.target
            FROM news_probes p JOIN news_observations n ON n.id=p.news_id
            WHERE p.evaluated_at>=? AND p.evaluated_at<=? AND p.result IS NOT NULL
            ORDER BY n.seen_at DESC,p.evaluated_at DESC,n.id DESC,p.id LIMIT 10001""",
            (_iso(start),_iso(now))).fetchall()
    if len(rows)>10000:
        raise ValueError('News review exceeds bounded input')
    selected=[];seen_stories=set()
    for story,seen,ingested,payload,market,scheduled,reference,target,evaluated,result,ref,tar in rows:
        seen_at,ingested_at,scheduled_at,ref_at,target_at,eval_at=map(_clock,(seen,ingested,scheduled,reference,target,evaluated))
        if not (seen_at<=ingested_at<=scheduled_at<=now and seen_at<ref_at<target_at<=eval_at<=now
                and start<=eval_at):
            raise ValueError('Invalid news evaluation clock')
        item=json.loads(payload);grade=json.loads(result)
        identity=json.loads(market)
        if not isinstance(identity,list) or len(identity)!=3:
            raise ValueError('Invalid news market identity')
        symbol,feed,basis=identity
        if not isinstance(symbol,str) or not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,14}',symbol):
            continue
        if (item.get('source')=='manual' or item.get('clock_consistent') is not True
                or item.get('relevance_status')!='candidate' or item.get('freshness')!='fresh'
                or item.get('status') not in CREDIBILITY
                or (symbol not in item.get('affected_symbols',[]) and
                    not (symbol=='SPY' and symbol in item.get('scope',[])))):
            continue
        if grade.get('status')!='descriptive_only':
            continue
        endpoints=[json.loads(ref),json.loads(tar)]
        for endpoint,expected in zip(endpoints,(ref_at,target_at)):
            if (endpoint['instrument']!=symbol or endpoint['feed']!=feed or endpoint['price_basis']!=basis
                    or _clock(endpoint['event_at'])!=expected
                    or not expected<=_clock(endpoint['available_at'])<=eval_at):
                raise ValueError('Unverified news price endpoint')
        if endpoints[0]['session']!=endpoints[1]['session']:
            raise ValueError('News reaction crossed session boundary')
        p0,p1=map(_amount,(endpoints[0]['price'],endpoints[1]['price']))
        if p0<=0 or p1<=0:
            raise ValueError('Invalid news price')
        bp=_amount(grade['observed_return_bp'])
        direction='up' if p1>p0 else 'down' if p1<p0 else 'unchanged'
        # Existing endpoint_return may round to its declared precision; require
        # the stored direction and sign to agree with the observed endpoints.
        if grade['direction']!=direction or (bp>0)!=(p1>p0) or (bp<0)!=(p1<p0):
            raise ValueError('Conflicting news reaction')
        title=item.get('title')
        if not isinstance(title,str) or not title.strip():
            raise ValueError('Missing news subject')
        key=(story,symbol)
        if key in seen_stories:
            continue
        seen_stories.add(key)
        source=_clean(item.get('source_name') or 'recorded source',35)
        percent=(p1-p0)/p0*100
        duration=int((target_at-ref_at).total_seconds()/60)
        if duration<=0:
            raise ValueError('Invalid news observation window')
        when=target_at.astimezone(ET).strftime('%b %d %H:%M ET')
        earlier='; earlier story' if seen_at.astimezone(ET).date()!=day else ''
        selected.append(f"- {_clean(title,120)} ({source}; {item['status']}{earlier}): "
                        f"{symbol} {percent:+.2f}% over {duration} min, ending {when}.")
        if len(selected)>=MAX_SUBJECTS:
            break
    if not selected:
        return ['News impact: No verified price reaction recorded.']
    return ['News impact — observed price changes, not proven causes:',*selected]


def pattern_lesson(path,day,now,provenance):
    """Read distinct episodes, not duplicated forecast variants or paper fills."""
    start=_clock(datetime.combine(day,time.min,ET).isoformat())
    with closing(_read(path)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if db.execute("SELECT value FROM metadata WHERE name='provenance'").fetchone()!=(provenance,):
            raise ValueError('Pattern evidence provenance mismatch')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pattern_episodes'").fetchone():
            return 'RED | Entry/exit profit learning not evidenced in this ledger.'
        # Current-session entries only; do not present other sessions as today.
        from midas_core.market_learning_bridge import current_session
        rows=db.execute("""SELECT payload FROM pattern_episodes WHERE session=? AND recorded_at<=?
            ORDER BY recorded_at LIMIT 10001""",
            (current_session(now),now.isoformat(timespec='microseconds'))).fetchall()
        if len(rows)>10000:
            raise ValueError('Pattern review exceeds bounded input')
    if not rows:
        return 'RED | No prospective entry/exit profit episodes recorded for this session.'
    signs=set()
    incomplete=False
    for (encoded,) in rows:
        episode=json.loads(encoded)
        if not start<=_clock(episode['recorded_at'])<=now:
            raise ValueError('Episode outside current review')
        terminal=episode.get('terminal')
        if not terminal or _clock(terminal['evaluated_at'])>now or terminal['status']!='resolved':
            incomplete=True
            continue
        net=Decimal(terminal['net'])
        if not net.is_finite():
            raise ValueError('Invalid modeled net')
        signs.add('profitable' if net>0 else 'losing' if net<0 else 'break-even')
    if not signs:
        return 'RED | Entry/exit episodes recorded; no resolved modeled net outcome yet.'
    detail=', '.join(sorted(signs))
    return ('GREEN | Observed entry/exit sequences yielded '+detail+' modeled outcomes after estimated costs. '
            +('Some episodes remain unresolved. ' if incomplete else '')
            +'RED | Independent profit validation and actual fills not established.')


def ben_owner_section(ben,pattern):
    """Translate structured evidence, not technical report text, into decisions."""
    coverage=ben['coverage']
    lines=[]
    if coverage['scored']:
        lines.append('GREEN | Directional forecasts evaluated against observed prices.')
    elif coverage['issued']:
        lines.append('RED | Forecasts recorded but predictive quality not yet evaluable.')
    else:
        lines.append('RED | No prospective forecasts recorded; no supported directional lesson.')
    comparisons=ben['comparisons']
    if comparisons:
        # Use the largest matched cohort, never select the best-performing one.
        comp=sorted(comparisons,key=lambda v:(-v['matched'],v['instrument'],v['candidate']))[0]
        a,b=comp['candidate_brier'],comp['baseline_brier']
        # Round at the same precision as the technical comparison; no tiny-effect claim.
        result=('no measurable difference at reported precision' if round(a,3)==round(b,3)
                else 'lower probability error' if a<b else 'higher probability error')
        lines.append(f"{_clean(comp['instrument'],16)} {_clean(comp['session_kind'],16)} {comp['horizon_minutes']}-minute candidate: {result} versus baseline. Descriptive only; no strategy change justified.")
    elif coverage['scored']:
        lines.append('RED | No matched baseline comparison; predictive advantage unestablished.')
    if coverage['awaiting_data'] or coverage['awaiting_target']:
        lines.append('RED | Some forecast outcomes remain pending; do not treat missing data as losses or wins.')
    lines.append(pattern)
    news=ben['news_research']
    if news is None:
        lines.append('RED | News-impact evidence unavailable.')
    elif news['completed'] or news['prior_completed']:
        lines.append('GREEN | News-linked price outcomes evaluated. RED | No independently demonstrated news advantage or causal effect.')
    else:
        lines.append('RED | No completed news-impact evaluation in this review.')
    lines.append('Next: verify unresolved evidence, evaluate entry/exit net-profit patterns on new sessions and compare news-conditioned results against matched market-only results; no strategy promotion.')
    return lines



def barry_section(path,account_key,day,now):
    if path is None or not account_key:
        return ['GREEN | Order placement prohibited by suspension. RED | Actual order/fill evidence unavailable. Next: reconcile read-only account and order evidence.'],'unavailable'
    inventory=fill_inventory(path,account_key)
    dated=[]
    undated=0
    for fill in inventory['fills']:
        try:
            stamp=_clock(fill['filled_time'])
        except (AttributeError,KeyError,TypeError,ValueError):
            undated+=1
            continue
        if stamp>now:
            undated+=1
            continue
        if stamp.astimezone(ET).date()!=day:
            continue
        if not re.fullmatch(r'[A-Za-z0-9 ._-]{1,40}',fill['contract']):
            raise ValueError('Unexpected contract identifier')
        dated.append((stamp,fill))
    dated.sort(key=lambda pair:pair[0])
    lines=['GREEN | Order placement prohibited by owner directive. RED | Complete account activity and actual net result not verified.']
    for stamp,fill in dated[:MAX_FILLS]:
        action='Bought' if fill['side']=='buy_to_open' else 'Sold'
        lines.append(f"{stamp.astimezone(ET):%H:%M} ET — {action} {fill['contract']}: "
                     f"cumulative recorded fill {fill['quantity']} at ${fill['price']} average; "
                     "not necessarily all filled today.")
    if len(dated)>MAX_FILLS:
        lines.append('Additional recorded fills in private journal.')
    if not dated:
        lines.append('No dated fills found for today in the supplied journal; complete account activity unverified.')
    if undated:
        lines.append('RED | Some fill timestamps missing or inconsistent.')
    if inventory['unresolved']:
        lines.append('RED | Unresolved order records remain; reconcile before release.')
    lines.append('Next: reconcile account activity, outstanding orders and costs; keep order placement blocked.')
    # No recommendation, hypothetical trade or inferred profit in Barry's section.
    return lines,'recorded'


def _amount(value):
    if value is None or isinstance(value,bool):
        raise ValueError('Missing verified amount')
    amount=Decimal(str(value))
    if not amount.is_finite():
        raise ValueError('Nonfinite financial amount')
    return amount


def _money(value):
    return f"${value:,.2f}" if value>=0 else f"-${-value:,.2f}"


def _percent(net,basis):
    return f"{net/basis*100:+.2f}%" if basis>0 else 'unavailable'


def executive_financial(day,now,close,account_key,review,provenance):
    """Render independently reconciled account evidence supplied by accounting.

    This is a read-only presentation interface, not a settlement calculator
    or verifier of broker authenticity. No caller currently supplies a
    reconciled production view; missing evidence stays explicitly unknown.
    """
    if (not account_key or not isinstance(review,dict) or
            review['account_key']!=account_key or review['session']!=day.isoformat() or
            review['provenance']!=provenance or review['mode']!='paper' or
            review['currency']!='USD' or review['coverage_verified'] is not True or
            review['costs_verified'] is not True or close is None or
            not close<=_clock(review['as_of'])<=now):
        raise ValueError('Missing reconciled closing evidence')
    opening,closing,net=map(_amount,(review['opening_bank'],review['closing_bank'],review['daily_true_net']))
    if opening<0 or closing<0:
        raise ValueError('Invalid bank balance')
    trades,positions=review['trades'],review['positions']
    if not isinstance(trades,list) or not isinstance(positions,list):
        raise ValueError('Invalid account inventory')
    lines=['Paper trading','Trades today:']
    if not trades:
        lines.append('None — reconciled.')
    seen=set()
    for item in trades:
        symbol,kind=item['symbol'],item['instrument_type']
        if (kind not in ('stock','etf','option') or not isinstance(symbol,str) or
                not re.fullmatch(r'[A-Z0-9. -]{1,40}',symbol) or (kind,symbol) in seen):
            raise ValueError('Invalid trade identity')
        seen.add((kind,symbol))
        bought,sold=map(_amount,(item['bought_usd'],item['sold_usd']))
        bq,sq=item['bought_quantity'],item['sold_quantity']
        if (bought<0 or sold<0 or type(bq) is not int or type(sq) is not int or
                min(bq,sq)<0 or not bq+sq or bool(bq)!=bool(bought) or bool(sq)!=bool(sold)):
            raise ValueError('Invalid trade totals')
        result='not realized'
        if sq:
            realized,basis=map(_amount,(item['realized_net'],item['realized_cost_basis']))
            if basis<=0:
                raise ValueError('Missing realized cost basis')
            result=f'{_money(realized)} ({_percent(realized,basis)})'
        elif item['realized_net'] is not None or item['realized_cost_basis'] is not None:
            raise ValueError('Unexpected realized amount')
        lines.append(f'{symbol} ({kind}): bought {bq} {_money(bought)}; sold {sq} {_money(sold)}; net {result}.')
    lines.extend((f'Daily net profit: {_money(net)} ({_percent(net,opening)} of opening bank)',
                  f'Closing bank: {_money(closing)}'))
    violations=[]
    if not positions:
        lines.append('Open positions: None — reconciled.')
    else:
        lines.append('Open positions:')
        for item in positions:
            symbol,kind,qty=item['symbol'],item['instrument_type'],item['quantity']
            if (kind not in ('stock','etf','option') or not isinstance(symbol,str) or
                    not re.fullmatch(r'[A-Z0-9. -]{1,40}',symbol) or type(qty) is not int or qty<=0):
                raise ValueError('Invalid closing position')
            reason=item.get('authorization_reason')
            authorized=(kind=='stock' and item.get('overnight_authorized') is True
                        and isinstance(reason,str) and bool(reason.strip()))
            unrealized=_amount(item['unrealized_net'])
            detail=_clean(reason,100) if authorized else 'UNAUTHORIZED — critical exception'
            lines.append(f'{symbol} ×{qty}: {detail}; unrealized {_money(unrealized)}.')
            if not authorized:
                violations.append(symbol)
    return lines,violations


def build(day,*,learning_ledger=None,cronkite_journal=None,barry_journal=None,
          account_key=None,expected_close=None,now=None,provenance='forward_observation',
          account_review=None):
    """Current exchange-day snapshot; no historical broker reconstruction.

    Expected close is the last independently verified supported market window
    for today's approved inventory. Without it the report is a preview.
    A missing source is reportable; malformed evidence is never interpreted.
    """
    now=utc(now if now is not None else datetime.now(timezone.utc))
    if type(day) is not date or day!=now.astimezone(ET).date() or session_hours(day) is None:
        raise ValueError('Expected current eligible exchange day')
    if provenance not in ('forward_observation','synthetic'):
        raise ValueError('Explicit report provenance required')
    if expected_close is not None:
        expected_close=utc(expected_close)
        if (expected_close.astimezone(ET).date()!=day or
                expected_close<utc(session_hours(day)[1])):
            raise ValueError('Invalid verified final session close')
    try:
        cron,cron_status=cronkite_section(cronkite_journal,day,now)
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError):
        cron,cron_status=['RED | News evidence unavailable or inconsistent. Next: verify the news journal and source health.'],'unavailable'
    ben=None
    try:
        if learning_ledger is not None:
            ben=ben_review(learning_ledger,day,as_of=now,clock=lambda:now)
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError):
        ben=None
    if ben is not None and ben['provenance']!=provenance:
        raise ValueError('Do not combine synthetic and operational evidence')
    if ben is None:
        ben_lines=['RED | Learning evidence unavailable; no supported lesson established.',
                   'Next: verify the prospective learning feed and entry/exit evidence.']
        ben_status='unavailable'
    else:
        try:
            pattern=pattern_lesson(learning_ledger,day,now,provenance)
        except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError,InvalidOperation):
            pattern='RED | Entry/exit profit evidence unavailable or inconsistent.'
        ben_lines=ben_owner_section(ben,pattern)
        ben_status='recorded'
    try:
        barry,barry_status=barry_section(barry_journal,account_key,day,now)
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError):
        barry,barry_status=['GREEN | Trading remains suspended. RED | Order evidence unavailable or inconsistent. Next: reconcile account evidence.'],'unavailable'
    ready=(expected_close is not None and now>=expected_close and
           (ben is None or ben['status']!='session_in_progress'))
    label='TEST ONLY' if provenance=='synthetic' else ('Daily review' if ready else 'Interim review')
    # Legacy prefix is required by the existing TelegramAlerts.send_newsboy.
    header=f"MIDAS NEWSBOY | Jimmy | {label} | {day.isoformat()} | {now.astimezone(ET):%H:%M} ET"
    # Routine worker evidence stays out of the executive message.
    violations=[]
    reconciled=False
    try:
        financial,violations=executive_financial(day,now,expected_close,account_key,account_review,provenance)
        reconciled=True
    except (ValueError,TypeError,KeyError,AttributeError,InvalidOperation):
        financial=['Paper trading','Trades today: Actual order/fill evidence unavailable or incomplete.']
        financial.extend(('Daily net profit: Unverified','Closing bank: Unverified',
                          'Open positions: Unverified'))
        # Do not mix cumulative journal fills into the daily transaction list.
        if any(' ET — ' in line for line in barry):
            financial.append('Partial fill records exist; daily quantities and returns not reconciled.')
    try:
        impact=news_impact_section(learning_ledger,day,now,provenance)
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,InvalidOperation,OverflowError):
        impact=['News impact: Unverified — matched price evidence unavailable or inconsistent.']
    status='RED — Trading suspended.'
    action='None.'
    next_action=('Barry: reconcile daily transactions, costs, bank and positions.' if not reconciled
                 else 'Workers: continue authorized learning; trading remains suspended.')
    if violations:
        status='RED — Closing position exception.'
        action='Review unauthorized closing positions immediately.'
        next_action='Operations: escalate and reconcile the closing position exception under existing controls.'
    text='\n'.join([header,EXECUTIVE_FORMAT,'',*financial,'',*impact,'',f'Status: {status}',
                    f'Next action: {next_action}',f'Executive action required: {action}'])
    if len(text)>LIMIT:
        # Fail safely instead of cutting a section, recommendation or limitation.
        raise ValueError('Daily review exceeds private transport limit')
    return dict(day=day.isoformat(),as_of=now.isoformat(),provenance=provenance,
                status='ready' if ready else 'preview',report=text,
                sources=dict(cronkite=cron_status,ben=ben_status,barry=barry_status),
                order_authorized=False)


def executive_format(text):
    """Reject the superseded technical daily-review format before sending."""
    lines=text.splitlines()
    required=('Trades today:', 'Daily net profit:', 'Closing bank:', 'Open positions:',
              'Status:', 'Next action:', 'Executive action required:')
    return (len(lines)>1 and lines[1]==EXECUTIVE_FORMAT
            and all(any(line.startswith(field) for line in lines) for field in required)
            and not any(line.startswith(('Cronkite —','Ben —','Barry —')) for line in lines))


def deliver(report,db,now,sender,deliver_once):
    """Use the existing approved sender and durable daily-delivery helper.

    The operations caller supplies its established newsboy table, sender and
    deliver_once implementation; this does not create a parallel notification
    journal or alter critical alert behavior.
    """
    now=utc(now)
    if (report['provenance']!='forward_observation' or report['status']!='ready'
            or report['day']!=now.astimezone(ET).date().isoformat()
            or _clock(report['as_of'])>now
            or not report['report'].startswith('MIDAS NEWSBOY | Jimmy | Daily review | ')
            or not executive_format(report['report'])
            or len(report['report'])>LIMIT or report['order_authorized'] is not False):
        raise ValueError('Only a current ready operational Jimmy report may be delivered')
    return deliver_once(db,now,'jimmy-daily',report['report'],sender)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path)
    parser.add_argument('--cronkite-journal',type=Path)
    parser.add_argument('--barry-journal',type=Path)
    parser.add_argument('--expected-close',type=datetime.fromisoformat,
                        help='Verified latest supported close, with UTC offset; omit for preview')
    parser.add_argument('--test-only',action='store_true')
    parser.add_argument('--send',action='store_true',help='Send once via the existing private operations journal')
    parser.add_argument('--delivery-journal',type=Path)
    args=parser.parse_args()
    if args.send and (args.test_only or args.delivery_journal is None or args.expected_close is None):
        parser.error('Send requires existing delivery journal, verified close and operational evidence')
    now=datetime.now(timezone.utc)
    result=build(now.astimezone(ET).date(),learning_ledger=args.ledger,
                 cronkite_journal=args.cronkite_journal,barry_journal=args.barry_journal,
                 account_key=os.environ.get('MIDAS_REPORT_ACCOUNT_KEY'),
                 expected_close=args.expected_close,now=now,
                 provenance='synthetic' if args.test_only else 'forward_observation')
    if args.send:
        from midas_core.report_delivery import send_current
        try:
            state=send_current(result,args.delivery_journal,now)
        except (OSError,sqlite3.Error,ValueError):
            print('Report delivery unavailable; verify local configuration.')
            return 1
        print(state)
        return 0 if state=='sent' else 1
    print(result['report'])
    return 0


if __name__=='__main__':
    raise SystemExit(main())
