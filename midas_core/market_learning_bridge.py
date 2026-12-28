"""Read-only collector-to-Pi/Ben observation bridge; no provider or order calls.

Read the existing Webull evidence captures journal's authorized equity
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
from midas_core.equity_learning_sessions import equity_windows, window_for_close
from midas_core.ben_news_learning import NewsEvidence
from contextlib import ExitStack
import re

MINUTE = timedelta(minutes=1)
DEFAULT_CANDIDATES = ((0,5,15),(1,5,15))
# Owner-approved research windows; opt in after local resource/coverage verification.
ADAPTIVE_CANDIDATES = tuple((lookback,window,15) for window in (5,10,20,60,90)
                            for lookback in (0,1))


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


def _bars(payload, received, feed, basis, bar_time, *, instrument='SPY', policy=None):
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
            kind = window_for_close(end,row.get('trading_sessions'),policy)
            if kind is None:
                continue
            o,h,l,c,v = (_number(row[f]) for f in ('open','high','low','close','volume'))
            if not 0 < l <= min(o,c) <= max(o,c) <= h or v < 0:
                raise ValueError('Invalid OHLCV')
            ordinal = _ordinals()[end.astimezone(ET).date()]
            # Canonical numeric representation and stable logical observation ID.
            price = format(c.normalize(),'f')
            ident = sha256(_json([instrument,feed,basis,kind,ordinal,_iso(end)]).encode()).hexdigest()
            obs = Observation(instrument,feed,basis,kind,ordinal,end,received,price,ident)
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

    Scope: configured equity completed closes in verified sessions; all late valid targets
    remain gradeable. Issue only a current-session reference completed within
    the last minute, never retrospectively fill a missed forecast. The source
    contract is one chronologically committed history capture per receipt key.
    """
    def __init__(self, source, ledger, *, verified_feed, price_basis, bar_time,
                 candidates=DEFAULT_CANDIDATES, instrument='SPY', category='US_ETF',
                 session_policy=None, news=None):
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
        if (category not in ('US_ETF','US_STOCK') or not isinstance(instrument,str) or
                not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,14}',instrument)):
            raise ValueError('Expected verified in-scope US equity identity')
        if instrument=='SPY' and category!='US_ETF':
            raise ValueError('SPY category must remain US_ETF')
        if session_policy is not None and not isinstance(session_policy,dict):
            raise ValueError('Invalid verified session policy')
        self.instrument,self.category,self.policy=instrument,category,session_policy
        self.news=news
        if news is not None and news.ledger is not ledger:
            raise ValueError('News research must share this learning ledger')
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
            self.ledger.db.executescript("""
                CREATE TABLE IF NOT EXISTS market_learning_streams (
                    category TEXT NOT NULL, instrument TEXT NOT NULL UNIQUE,
                    configuration TEXT NOT NULL, received_cursor TEXT NOT NULL,
                    PRIMARY KEY(category,instrument));
                CREATE TABLE IF NOT EXISTS learning_session_windows (
                    market TEXT NOT NULL, session INTEGER NOT NULL,
                    start_at TEXT NOT NULL, end_at TEXT NOT NULL,
                    PRIMARY KEY(market,session));
                """)
            with self.ledger.db:
                self.ledger.db.execute('BEGIN IMMEDIATE')
                legacy=''
                if instrument=='SPY' and self.ledger.db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_learning_bridge'"
                ).fetchone():
                    saved=self.ledger.db.execute(
                        'SELECT configuration,received_cursor FROM market_learning_bridge WHERE singleton=1'
                    ).fetchone()
                    if saved:
                        if saved[0]!=self.config:
                            raise ValueError('Collector identity changed; explicit reconciliation required')
                        legacy=saved[1]
                self.ledger.db.execute('INSERT OR IGNORE INTO market_learning_streams VALUES(?,?,?,?)',
                                       (category,instrument,self.config,legacy))
                saved=self.ledger.db.execute(
                    'SELECT configuration FROM market_learning_streams WHERE category=? AND instrument=?',
                    (category,instrument)).fetchone()
                if saved is None or saved[0]!=self.config:
                    raise ValueError('Collector identity changed; explicit reconciliation required')
        except BaseException:
            self.source.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.source.close()

    def _market(self,kind):
        return _json([self.instrument,self.feed,self.basis,kind])

    def _remember_windows(self,day):
        windows=equity_windows(day,self.policy)
        if not windows:
            return
        with self.ledger.db:
            self.ledger.db.execute('BEGIN IMMEDIATE')
            for kind,(start,end,_) in windows.items():
                market,ordinal=self._market(kind),_ordinals()[day]
                pair=(_iso(start),_iso(end))
                self.ledger.db.execute('INSERT OR IGNORE INTO learning_session_windows VALUES(?,?,?,?)',
                                       (market,ordinal,*pair))
                previous=self.ledger.db.execute(
                    'SELECT start_at,end_at FROM learning_session_windows WHERE market=? AND session=?',
                    (market,ordinal)).fetchone()
                if previous!=pair:
                    raise ValueError('Verified session schedule changed; reconcile before continuing')

    def _set_cursor(self,received):
        with self.ledger.db:
            self.ledger.db.execute(
                'UPDATE market_learning_streams SET received_cursor=? WHERE category=? AND instrument=?',
                (received,self.category,self.instrument))

    def _accept_targets(self,bars):
        # Only touch exact endpoints of already recorded forecasts, including
        # graded endpoints to detect a conflicting correction on redelivery.
        sessions={}
        for obs in bars.values():
            sessions.setdefault((obs.session,obs.session_kind),[]).append(obs)
        graded=0
        for (ordinal,kind),items in sessions.items():
            market=self._market(kind)
            stamps={_iso(o.event_at):o for o in items}
            targets=self.ledger.db.execute("""
                SELECT DISTINCT target_at FROM forecasts
                WHERE market=? AND session=? AND target_at BETWEEN ? AND ?
                ORDER BY target_at
                """,(market,ordinal,min(stamps),max(stamps))).fetchall()
            for (target,) in targets:
                if target in stamps:
                    graded+=len(self.ledger.accept(stamps[target],keep_first_on_price_revision=True))
        return graded

    def _issue(self,bars,now,session):
        if not bars:
            return 0,0
        end=max(bars)
        ref=bars[end]
        if ref.session!=session or not 0<= (now-end).total_seconds()<60:
            return 0,0
        bounds=equity_windows(end.astimezone(ET).date(),self.policy)[ref.session_kind]
        issued,warmup=0,0
        cohorts={}
        for lookback,window,horizon in self.candidates:
            if end+horizon*MINUTE>utc(bounds[1]):
                continue
            previous=[bars.get(end-i*MINUTE) for i in range(max(1,lookback),-1,-1)]
            if any(o is None or o.session!=session or o.session_kind!=ref.session_kind for o in previous):
                warmup+=1
                continue
            pattern='pooled'
            if lookback:
                prices=[Decimal(o.price) for o in previous]
                pattern=''.join('U' if b>a else 'D' if b<a else 'F'
                                for a,b in zip(prices,prices[1:]))
            key=LearningKey(self.instrument,self.feed,self.basis,ref.session_kind,
                            f'lookback={lookback};window={window};session_gap.v1:{pattern}',
                            horizon,window)
            cohorts.setdefault(horizon,[]).append(key)
        for horizon,keys in cohorts.items():
            # One evidence cursor and decision clock per comparable horizon.
            existing=self.ledger.db.execute("""
                SELECT payload FROM forecasts WHERE market=? AND session=? AND target_at=?
                """,(self._market(ref.session_kind),session,_iso(end+horizon*MINUTE)))
            matches={_json(f['key']):f for f in (json.loads(row[0]) for row in existing)}
            found=[matches[_json(asdict(k))] for k in keys if _json(asdict(k)) in matches]
            if any(f['reference']['price']!=ref.price for f in found):
                raise ValueError('Collector reference correction; reconcile')
            if found:
                # Never supplement an earlier cohort with later information,
                # even when a repeated capture now supplies missing context.
                continue
            if utc(self.ledger.clock())>=end+horizon*MINUTE:
                continue
            result=self.learning.issue_many(keys,ref)
            if result['status']=='issued':
                issued+=len(result['forecasts'])
            elif result['status']=='catching_up':
                break
        return issued,warmup

    def tick(self, *, limit=32):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError('Invalid collector batch limit')
        now=utc(self.ledger.clock())
        session=current_session(now)
        self._remember_windows(now.astimezone(ET).date())
        news_scheduled=self.news.prepare(self.instrument,self.feed,self.basis,self.policy,now) if self.news else 0
        news_completed=0
        cursor=self.ledger.db.execute(
            'SELECT received_cursor FROM market_learning_streams WHERE category=? AND instrument=?',
            (self.category,self.instrument)).fetchone()[0]
        captures=self.source.execute("""
            SELECT received,status,payload FROM captures
            WHERE received>? AND received<=? AND category=? AND symbol=?
            AND kind='history' ORDER BY received LIMIT ?
            """,(cursor,_iso(now),self.category,self.instrument,limit+1)).fetchall()
        backlog=len(captures)>limit
        graded=rejected=failures=0
        latest={}
        for received,status,payload in captures[:limit]:
            receipt=_time(received)
            if _iso(receipt)!=received or receipt>now:
                raise ValueError('Collector receipt clock does not meet source contract')
            if status=='received_unverified':
                latest,bad=_bars(json.loads(payload),receipt,self.feed,self.basis,self.bar_time,
                                 instrument=self.instrument,policy=self.policy)
                rejected+=bad
                for day in {o.event_at.astimezone(ET).date() for o in latest.values()}:
                    self._remember_windows(day)
                graded+=self._accept_targets(latest)
                if self.news:
                    news_completed+=self.news.observe(latest,utc(self.ledger.clock()),keep_first_on_price_revision=True)
            else:
                # Failed collection is not an observation.
                latest={}
                failures+=1
            # All grades are durable before advancing the source cursor. If
            # interruption precedes this commit, duplicate grading is harmless.
            # Keep the final capture replayable until issuance is complete.
            if received!=captures[min(len(captures),limit)-1][0]:
                self._set_cursor(received)
        learned=self.learning.learn(session)
        issued=warmup=0
        if not backlog and not learned['more']:
            issued,warmup=self._issue(latest,utc(self.ledger.clock()),session)
        if captures and not learned['more']:
            self._set_cursor(captures[min(len(captures),limit)-1][0])
        return dict(provenance=self.ledger.provenance,session=session,instrument=self.instrument,
                    captures=min(len(captures),limit),collector_backlog=backlog,
                    rejected_bars=rejected,failed_captures=failures,graded=graded,
                    learned=learned['learned'],expired=learned['expired'],
                    learning_backlog=learned['more'],issued=issued,warmup=warmup,
                    news_scheduled=news_scheduled,news_completed=news_completed,
                    order_authorized=False)



def _pattern_report(service,context):
    return service.tick(news_coverage=context.coverage if context else None,
                        conditions=context.conditions if context else None)


def _observation_pause(service,news,context,*,pause=sleep,emit=None):
    """Use the existing loop to check local news/quotes between broad passes.

    With the explicit recorded-news adapter, check at one-second intervals
    instead of routinely waiting the entire five-second quote freshness
    window. No new network reads or worker. Processing time can still delay
    a check; the cycle never reuses a stale quote.
    """
    if service is None or news is None or context is None:
        pause(5)
        return
    for _ in range(4):
        pause(1)
        news.ingest(utc(service.ledger.clock()))
        report=_pattern_report(service,context)
        if emit is not None and any(s.get("processed") or s.get("reevaluations")
                                     for s in report["streams"]):
            emit(report)
    pause(1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collector',type=Path,required=True)
    parser.add_argument('--ledger',type=Path,required=True)
    parser.add_argument('--verified-feed',required=True,
                        help='Independently verified actual data source and version; sandbox is not automatically market data')
    parser.add_argument('--price-basis',required=True)
    parser.add_argument('--bar-time',choices=('start','end'),required=True)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--candidate',action='append',help='lookback,window_sessions,horizon_minutes')
    group.add_argument('--adaptive-candidates',action='store_true',
                       help='Compare pooled and one-move profiles at 5/10/20/60/90 sessions')
    parser.add_argument('--market-config',type=Path,
                        help='Verified collector equity inventory and supported session policy JSON')
    parser.add_argument('--verified-news-journal',type=Path,
                        help='Existing authorized Cronkite SQLite observation journal, verified locally')
    parser.add_argument('--news-horizon',type=int,default=15)
    parser.add_argument('--cronkite-context-config',type=Path,
                        help='Actual independently verified Cronkite source config for recorded-journal triggers')
    parser.add_argument('--pattern-config',type=Path,
                        help='Explicit independently verified observation-only pattern session manifest')
    parser.add_argument('--run',action='store_true',help='Foreground read-only local polling; no broker calls')
    args=parser.parse_args()
    candidates=(ADAPTIVE_CANDIDATES if args.adaptive_candidates else
                tuple(tuple(map(int,c.split(','))) for c in args.candidate) if args.candidate
                else DEFAULT_CANDIDATES)
    if args.cronkite_context_config and not (args.verified_news_journal and args.pattern_config):
        parser.error('Cronkite trigger context requires the existing news journal and pattern manifest')
    if args.collector.resolve()==args.ledger.resolve():
        parser.error('Collector and learning databases must be separate')
    with ProspectiveLedger(args.ledger,provenance='forward_observation') as ledger:
        with ExitStack() as stack:
            news=stack.enter_context(NewsEvidence(args.verified_news_journal,ledger,horizon=args.news_horizon)) if args.verified_news_journal else None
            streams={}
            last_prune=None
            pattern_service=None
            trigger_context=None
            if args.pattern_config is not None:
                # Lazy import avoids the existing session-clock dependency cycle.
                from midas_core.pattern_learning_service import PatternLearningService
                pattern_service=PatternLearningService(ledger,args.collector,args.pattern_config)
                if args.cronkite_context_config is not None:
                    from midas_core.cronkite_trigger_context import CronkiteTriggerContext
                    trigger_context=CronkiteTriggerContext.from_config(news,args.cronkite_context_config)
            while True:
                if news:
                    now=utc(ledger.clock())
                    if last_prune!=now.date():
                        news.prune(now)
                        last_prune=now.date()
                    news.ingest(now)
                if pattern_service is not None:
                    # Explicitly scoped recorded-journal coverage; no
                    # automatic claim of comprehensive external news coverage.
                    print(json.dumps(_pattern_report(pattern_service,trigger_context)),flush=True)
                if args.market_config:
                    config=json.loads(args.market_config.read_text(encoding='utf-8'))
                    markets=config['markets']
                    if not isinstance(markets,list) or not 1<=len(markets)<=1000:
                        raise ValueError('Expected bounded verified in-scope equity inventory')
                else:
                    markets=[dict(category='US_ETF',instrument='SPY')]
                seen=set()
                for market in markets:
                    identity=(market['category'],market['instrument'])
                    if identity in seen:
                        raise ValueError('Duplicate configured market')
                    seen.add(identity)
                    policy=market.get('session_policy')
                    if identity in streams:
                        if streams[identity].policy!=policy:
                            raise ValueError('Session policy changed; reconcile and restart learning only')
                        continue
                    streams[identity]=stack.enter_context(MarketLearningBridge(
                        args.collector,ledger,verified_feed=args.verified_feed,
                        price_basis=args.price_basis,bar_time=args.bar_time,candidates=candidates,
                        instrument=identity[1],category=identity[0],session_policy=policy,news=news))
                # Retain previously admitted streams during this run so late
                # endpoints remain gradeable even after scanner disqualification.
                for stream in streams.values():
                    print(json.dumps(stream.tick()),flush=True)
                if not args.run:
                    break
                _observation_pause(pattern_service,news,trigger_context,
                                   emit=lambda report: print(json.dumps(report),flush=True))


if __name__=='__main__':
    main()
