"""Jimmy's three-section private daily review. No provider or order calls.

Read verified local evidence, reuse Ben and Barry's existing calculations, and
hand the concise message to the existing private report transport when ready.
Never turn missing evidence or suspension policy into proof of no activity.
"""
import argparse
from contextlib import closing
from datetime import date,datetime,time,timedelta,timezone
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
MAX_SUBJECTS=5
MAX_FILLS=5
LIMIT=3800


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
        return ['News journal unavailable; discoveries and reporting unverified.'],'unavailable'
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
    relevant=sorted((groups[s] for s in candidates),key=lambda x:x[0],reverse=True)
    if not relevant:
        return ['No potentially market-moving subjects recorded in the supplied journal today; source coverage unverified.'],'recorded'
    lines=[]
    for seen,source,item in relevant[:MAX_SUBJECTS]:
        label='supplied claim' if source=='manual' else item.get('source_name') or 'recorded source'
        lines.append(f"{seen.astimezone(ET):%H:%M} ET — {_clean(item['title'],150)} "
                     f"({_clean(label,40)}; {item['status']}).")
    if len(relevant)>MAX_SUBJECTS:
        lines.append(f"{len(relevant)-MAX_SUBJECTS} additional subjects in private records.")
    lines.append('Recorded candidate findings, not proven market impact; outbound delivery of individual findings unverified.')
    return lines,'recorded'


def barry_section(path,account_key,day,now):
    if path is None or not account_key:
        return ['No order placement authorized while trading is suspended. Actual order/fill evidence unavailable.'],'unavailable'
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
    lines=['Trading remains suspended by owner directive.']
    for stamp,fill in dated[:MAX_FILLS]:
        action='Bought' if fill['side']=='buy_to_open' else 'Sold'
        lines.append(f"{stamp.astimezone(ET):%H:%M} ET — {action} {fill['contract']}: "
                     f"cumulative recorded fill {fill['quantity']} at ${fill['price']} average; "
                     "not necessarily all filled today.")
    if len(dated)>MAX_FILLS:
        lines.append(f"{len(dated)-MAX_FILLS} additional fill records in private journal.")
    if not dated:
        lines.append('No dated fills found for today in the supplied journal; complete account activity unverified.')
    if undated:
        lines.append(f"{undated} fill records have missing or inconsistent timestamps.")
    if inventory['unresolved']:
        lines.append(f"{len(inventory['unresolved'])} unresolved order records (all dates).")
    # No recommendation, hypothetical trade or inferred profit in Barry's section.
    return lines,'recorded'


def build(day,*,learning_ledger=None,cronkite_journal=None,barry_journal=None,
          account_key=None,expected_close=None,now=None,provenance='forward_observation'):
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
        cron,cron_status=['News evidence unavailable or inconsistent; review required.'],'unavailable'
    ben=None
    try:
        if learning_ledger is not None:
            ben=ben_review(learning_ledger,day,as_of=now,clock=lambda:now)
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError):
        ben=None
    if ben is not None and ben['provenance']!=provenance:
        raise ValueError('Do not combine synthetic and operational evidence')
    if ben is None:
        ben_lines=['Learning evidence unavailable; no supported lesson established.',
                   'Next session: verify the prospective learning feed.']
        ben_status='unavailable'
    else:
        ben_lines=[line for line in ben['report'].splitlines()
                   if line not in ('Ben — What did we learn?','TEST ONLY — SYNTHETIC EVIDENCE')]
        ben_status='recorded'
    try:
        barry,barry_status=barry_section(barry_journal,account_key,day,now)
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError):
        barry,barry_status=['Trading remains suspended. Order evidence unavailable or inconsistent.'],'unavailable'
    ready=(expected_close is not None and now>=expected_close and
           (ben is None or ben['status']!='session_in_progress'))
    label='TEST ONLY' if provenance=='synthetic' else ('Daily review' if ready else 'Interim review')
    # Legacy prefix is required by the existing TelegramAlerts.send_newsboy.
    header=f"MIDAS NEWSBOY | Jimmy | {label} | {day.isoformat()} | {now.astimezone(ET):%H:%M} ET"
    text='\n'.join([header,'','Cronkite — What did we find?',*cron,'',
                    'Ben — What did we learn, and what should we do next session?',*ben_lines,'',
                    'Barry — What did we actually do?',*barry])
    if len(text)>LIMIT:
        # Fail safely instead of cutting a section, recommendation or limitation.
        raise ValueError('Daily review exceeds private transport limit')
    return dict(day=day.isoformat(),as_of=now.isoformat(),provenance=provenance,
                status='ready' if ready else 'preview',report=text,
                sources=dict(cronkite=cron_status,ben=ben_status,barry=barry_status),
                order_authorized=False)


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
