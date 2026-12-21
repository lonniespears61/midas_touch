"""Read-only collector-to-Pi/Ben observation bridge; no provider or order calls.

Initial adapter consumes the existing Webull evidence captures journal's SPY
minute-history rows. Feed identity, bar clock convention and price basis must
be independently verified before using forward_observation provenance.
"""
import argparse
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from time import sleep

from midas_core.persistent_probability_learning import PersistentLearning
from midas_core.probability_learning import LearningKey
from midas_core.probability_replay import HORIZONS
from midas_core.prospective_outcome_ledger import Observation, ProspectiveLedger, _iso, _json
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET, session_hours

MINUTE = timedelta(minutes=1)
DEFAULT_CANDIDATES = ((0,5,15),(1,5,15))


@lru_cache(maxsize=1)
def _ordinals():
    # Same origin and calendar as the existing verified XNYS session table.
    day, end, result = date(2000,1,1), date(2028,12,31), {}
    while day <= end:
        if session_hours(day) is not None:
            result[day] = len(result)
        day += timedelta(days=1)
    return result


def current_session(now):
    day = utc(now).astimezone(ET).date()
    # Check table coverage before stepping back across a nontrading date.
    session_hours(day)
    while day not in _ordinals():
        day -= timedelta(days=1)
        session_hours(day)
    return _ordinals()[day]


def _time(value):
    if type(value) is int or isinstance(value,str) and value.isdigit():
        number = int(value)
        if number < 0:
            raise ValueError('Invalid provider timestamp')
        return datetime.fromtimestamp(number/1000 if number > 10_000_000_000 else number,
                                      timezone.utc)
    if not isinstance(value,str):
        raise ValueError('Expected provider timestamp')
    return utc(datetime.fromisoformat(value.replace('Z','+00:00')))


def _number(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError('Nonfinite market field')
    return result


def _bars(payload, received, feed, basis, bar_time):
    """Normalize completed RTH closes, keeping the actual history receipt."""
    if not isinstance(payload,dict) or not isinstance(payload.get('bars'),list):
        raise ValueError('Unknown collector history shape')
    if len(payload['bars']) > 10000:
        raise ValueError('Unbounded collector history response')
    found, rejected = {}, 0
    for row in payload['bars']:
        try:
            raw = _time(row['time'])
            end = raw+MINUTE if bar_time=='start' else raw
            if end.second or end.microsecond:
                raise ValueError('Not a minute boundary')
            if end > received:
                # The provider may include an unfinished current bar.
                continue
            bounds = session_hours(end.astimezone(ET).date())
            if not bounds or not utc(bounds[0]) < end <= utc(bounds[1]):
                continue
            if row.get('trading_sessions') not in (None,'RTH'):
                continue
            o,h,l,c,v = (_number(row[f]) for f in ('open','high','low','close','volume'))
            if not 0 < l <= min(o,c) <= max(o,c) <= h or v < 0:
                raise ValueError('Invalid OHLCV')
            ordinal = _ordinals()[end.astimezone(ET).date()]
            # Canonical numeric representation and stable logical observation ID.
            price = format(c.normalize(),'f')
            ident = sha256(_json(['SPY',feed,basis,'regular',ordinal,_iso(end)]).encode()).hexdigest()
            obs = Observation('SPY',feed,basis,'regular',ordinal,end,received,price,ident)
        except (KeyError,TypeError,ValueError,InvalidOperation,OverflowError,OSError):
            rejected += 1
            continue
        previous = found.get(end)
        if previous is not None and previous != obs:
            raise ValueError('Conflicting bars in one history response')
        found[end] = obs
    return found,rejected


class MarketLearningBridge:
    """Read existing collector rows by receipt cursor; never modify the source.

    Initial scope: SPY regular-session completed closes; all late valid targets
    remain gradeable. Issue only a current-session reference completed within
    the last minute, never retrospectively fill a missed forecast. The source
    contract is one chronologically committed history capture per receipt key.
    """
    def __init__(self, source, ledger, *, verified_feed, price_basis, bar_time,
                 candidates=DEFAULT_CANDIDATES):
        if not isinstance(ledger,ProspectiveLedger):
            raise ValueError('Expected prospective ledger')
        if (not isinstance(verified_feed,str) or not verified_feed.strip() or
            not isinstance(price_basis,str) or not price_basis.strip() or
            bar_time not in ('start','end')):
            raise ValueError('Verified feed, price basis and bar timestamp convention required')
        self.candidates=tuple(tuple(c) for c in candidates)
        if (not self.candidates or len(self.candidates)>64 or len(set(self.candidates))!=len(self.candidates)
            or any(len(c)!=3 or any(type(v) is not int for v in c) or
                   not 0<=c[0]<=60 or not 1<=c[1]<=90 or c[2] not in HORIZONS
                   for c in self.candidates)):
            raise ValueError('Invalid bounded exploratory candidate set')
        self.ledger=ledger
        self.learning=PersistentLearning(ledger)
        self.feed,self.basis,self.bar_time=verified_feed,price_basis,bar_time
        source=Path(source).resolve(strict=True)
        for _,_,name in ledger.db.execute('PRAGMA database_list'):
            if name and Path(name).resolve()==source:
                raise ValueError('Collector and learning databases must be separate')
        self.source=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=15)
        try:
            self.source.execute('PRAGMA query_only=ON')
            columns={r[1] for r in self.source.execute('PRAGMA table_info(captures)')}
            if not {'received','category','symbol','kind','status','payload'} <= columns:
                raise ValueError('Collector journal schema not supported')
            self.config=_json(dict(source=str(source),feed=verified_feed,basis=price_basis,
                                   bar_time=bar_time))
            self.ledger.db.execute("""
                CREATE TABLE IF NOT EXISTS market_learning_bridge (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    configuration TEXT NOT NULL, received_cursor TEXT NOT NULL)
                """)
            with self.ledger.db:
                self.ledger.db.execute('BEGIN IMMEDIATE')
                self.ledger.db.execute('INSERT OR IGNORE INTO market_learning_bridge VALUES(1,?,?)',
                                       (self.config,''))
                saved=self.ledger.db.execute('SELECT configuration FROM market_learning_bridge').fetchone()[0]
                if saved!=self.config:
                    raise ValueError('Collector identity changed; explicit reconciliation required')
        except BaseException:
            self.source.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.source.close()

    def _accept_targets(self,bars):
        # Only touch exact endpoints of already recorded forecasts, including
        # graded endpoints to detect a conflicting correction on redelivery.
        sessions={}
        for obs in bars.values():
            sessions.setdefault(obs.session,[]).append(obs)
        graded=0
        market=_json(['SPY',self.feed,self.basis,'regular'])
        for ordinal,items in sessions.items():
            stamps={_iso(o.event_at):o for o in items}
            targets=self.ledger.db.execute("""
                SELECT DISTINCT target_at FROM forecasts
                WHERE market=? AND session=? AND target_at BETWEEN ? AND ?
                ORDER BY target_at
                """,(market,ordinal,min(stamps),max(stamps))).fetchall()
            for (target,) in targets:
                if target in stamps:
                    graded+=len(self.ledger.accept(stamps[target]))
        return graded

    def _issue(self,bars,now,session):
        if not bars:
            return 0,0
        end=max(bars)
        ref=bars[end]
        if ref.session!=session or not 0<= (now-end).total_seconds()<60:
            return 0,0
        bounds=session_hours(end.astimezone(ET).date())
        issued,warmup=0,0
        for lookback,window,horizon in self.candidates:
            if end+horizon*MINUTE>utc(bounds[1]):
                continue
            previous=[bars.get(end-i*MINUTE) for i in range(max(1,lookback),-1,-1)]
            if any(o is None or o.session!=session for o in previous):
                warmup+=1
                continue
            pattern='pooled'
            if lookback:
                prices=[Decimal(o.price) for o in previous]
                pattern=''.join('U' if b>a else 'D' if b<a else 'F'
                                for a,b in zip(prices,prices[1:]))
            key=LearningKey('SPY',self.feed,self.basis,'regular',
                            f'lookback={lookback};window={window};session_gap.v1:{pattern}',
                            horizon,window)
            # A subsequent history response can repeat this completed close
            # with a later receipt. Do not replace the original forecast.
            existing=self.ledger.db.execute("""
                SELECT payload FROM forecasts WHERE market=? AND session=? AND target_at=?
                """,(_json(['SPY',self.feed,self.basis,'regular']),session,_iso(end+horizon*MINUTE)))
            matches=[json.loads(row[0]) for row in existing]
            match=next((f for f in matches if f['key']==asdict(key)),None)
            if match:
                if match['reference']['price']!=ref.price:
                    raise ValueError('Collector reference correction; reconcile')
                continue
            if utc(self.ledger.clock())>=end+horizon*MINUTE:
                continue
            result=self.learning.issue(key,ref)
            if result['status']=='issued':
                issued+=1
            elif result['status']=='catching_up':
                break
        return issued,warmup

    def tick(self, *, limit=32):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError('Invalid collector batch limit')
        now=utc(self.ledger.clock())
        session=current_session(now)
        cursor=self.ledger.db.execute('SELECT received_cursor FROM market_learning_bridge').fetchone()[0]
        captures=self.source.execute("""
            SELECT received,status,payload FROM captures
            WHERE received>? AND received<=? AND category='US_ETF' AND symbol='SPY'
            AND kind='history' ORDER BY received LIMIT ?
            """,(cursor,_iso(now),limit+1)).fetchall()
        backlog=len(captures)>limit
        graded=rejected=failures=0
        latest={}
        for received,status,payload in captures[:limit]:
            receipt=_time(received)
            if _iso(receipt)!=received or receipt>now:
                raise ValueError('Collector receipt clock does not meet source contract')
            if status=='received_unverified':
                latest,bad=_bars(json.loads(payload),receipt,self.feed,self.basis,self.bar_time)
                rejected+=bad
                graded+=self._accept_targets(latest)
            else:
                # Failed collection is not an observation.
                latest={}
                failures+=1
            # All grades are durable before advancing the source cursor. If
            # interruption precedes this commit, duplicate grading is harmless.
            # Keep the final capture replayable until issuance is complete.
            if received!=captures[min(len(captures),limit)-1][0]:
                with self.ledger.db:
                    self.ledger.db.execute('UPDATE market_learning_bridge SET received_cursor=? WHERE singleton=1',(received,))
        learned=self.learning.learn(session)
        issued=warmup=0
        if not backlog and not learned['more']:
            issued,warmup=self._issue(latest,utc(self.ledger.clock()),session)
        if captures and not learned['more']:
            with self.ledger.db:
                self.ledger.db.execute('UPDATE market_learning_bridge SET received_cursor=? WHERE singleton=1',
                                       (captures[min(len(captures),limit)-1][0],))
        return dict(provenance=self.ledger.provenance,session=session,
                    captures=min(len(captures),limit),collector_backlog=backlog,
                    rejected_bars=rejected,failed_captures=failures,graded=graded,
                    learned=learned['learned'],expired=learned['expired'],
                    learning_backlog=learned['more'],issued=issued,warmup=warmup,
                    order_authorized=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collector',type=Path,required=True)
    parser.add_argument('--ledger',type=Path,required=True)
    parser.add_argument('--verified-feed',required=True,
                        help='Independently verified actual data source and version; sandbox is not automatically market data')
    parser.add_argument('--price-basis',required=True)
    parser.add_argument('--bar-time',choices=('start','end'),required=True)
    parser.add_argument('--candidate',action='append',help='lookback,window_sessions,horizon_minutes')
    parser.add_argument('--run',action='store_true',help='Foreground read-only local polling; no broker calls')
    args=parser.parse_args()
    candidates=tuple(tuple(map(int,c.split(','))) for c in args.candidate) if args.candidate else DEFAULT_CANDIDATES
    if args.collector.resolve()==args.ledger.resolve():
        parser.error('Collector and learning databases must be separate')
    with ProspectiveLedger(args.ledger,provenance='forward_observation') as ledger:
        with MarketLearningBridge(args.collector,ledger,verified_feed=args.verified_feed,
                                  price_basis=args.price_basis,bar_time=args.bar_time,
                                  candidates=candidates) as bridge:
            while True:
                print(json.dumps(bridge.tick()),flush=True)
                if not args.run:
                    break
                sleep(5)


if __name__=='__main__':
    main()
