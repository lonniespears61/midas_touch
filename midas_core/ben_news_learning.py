"""Read-only Cronkite-to-Ben event evidence, not a news trading model.

The authorized collector journal supplies the actual observation clock. Reuse
completed equity bars from the existing learning bridge; never call a provider.
Descriptive event windows are fixed by detection time, not subsequent prices.
"""
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from midas_core.equity_learning_sessions import equity_windows
from midas_core.market_archive import cutoff
from midas_core.prospective_outcome_ledger import _iso,_json,Observation, later_price_revision
from midas_core.pythagoras import Snapshot,endpoint_return,utc
from midas_core.session_calendar import ET

MINUTE=timedelta(minutes=1)
STATUSES={'official','reported','unverified','independently corroborated','disputed','debunked'}
HORIZONS=(1,3,5,15,30,60)


def _instant(value):
    return utc(datetime.fromisoformat(value.replace('Z','+00:00')))


def _digest(value):
    return sha256(_json(value).encode()).hexdigest()


def _text(value):
    return ' '.join(str(value or '').split()).casefold()


def _window(seen,policy,horizon):
    """First complete close strictly after detection with a same-session target.

    If the session has insufficient time, use the next verified window. This
    measures subsequent within-session movement, not a gap or total reaction.
    """
    day=seen.astimezone(ET).date()
    for i in range(10):
        for kind,(start,close,_) in sorted(equity_windows(day+timedelta(days=i),policy).items(),
                                           key=lambda pair:pair[1][0]):
            reference=max(start+MINUTE,seen.replace(second=0,microsecond=0)+MINUTE)
            target=reference+horizon*MINUTE
            if reference<target<=close:
                return kind,reference,target
    return None


class NewsEvidence:
    """Private durable event research attached to the existing learning ledger.

    The source path is explicitly verified locally. Neither article credibility
    labels nor journal location alone prove a claim or real feed provenance.
    One process owns this consumer; source IDs must be append-only.
    """
    def __init__(self,path,ledger,*,horizon=15):
        if type(horizon) is not int or horizon not in HORIZONS:
            raise ValueError('Expected bounded research horizon')
        self.ledger,self.db,self.horizon=ledger,ledger.db,horizon
        path=Path(path).resolve(strict=True)
        for _,_,name in self.db.execute('PRAGMA database_list'):
            if name and Path(name).resolve()==path:
                raise ValueError('News source and learning ledger must be separate')
        self.source=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=15)
        try:
            self.source.execute('PRAGMA query_only=ON')
            columns={row[1] for row in self.source.execute('PRAGMA table_info(observations)')}
            if not {'id','story','source','identity','fingerprint','observed_at','payload'}<=columns:
                raise ValueError('Unknown Cronkite journal schema')
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS news_evidence_config(
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    source TEXT NOT NULL,horizon INTEGER NOT NULL,cursor INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS news_observations(
                    id INTEGER PRIMARY KEY,story TEXT NOT NULL,version TEXT NOT NULL,
                    seen_at TEXT NOT NULL,ingested_at TEXT NOT NULL,payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS news_seen ON news_observations(seen_at);
                CREATE TABLE IF NOT EXISTS news_stream_cursor(
                    market TEXT PRIMARY KEY,cursor INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS news_probes(
                    id TEXT PRIMARY KEY,news_id INTEGER NOT NULL REFERENCES news_observations(id),
                    market TEXT NOT NULL,kind TEXT NOT NULL,reference_at TEXT NOT NULL,target_at TEXT NOT NULL,
                    scheduled_at TEXT NOT NULL,reference TEXT,target TEXT,evaluated_at TEXT,result TEXT);
                CREATE INDEX IF NOT EXISTS news_reference ON news_probes(market,reference_at);
                CREATE INDEX IF NOT EXISTS news_target ON news_probes(market,target_at);
                CREATE INDEX IF NOT EXISTS news_evaluated ON news_probes(evaluated_at);
                """)
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                self.db.execute('INSERT OR IGNORE INTO news_evidence_config VALUES(1,?,?,0)',(str(path),horizon))
                actual=self.db.execute('SELECT source,horizon FROM news_evidence_config').fetchone()
                if actual!=(str(path),horizon):
                    raise ValueError('News source or research horizon changed; reconcile')
        except BaseException:
            self.source.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.source.close()

    def ingest(self,now,*,limit=256):
        """Retain source records, including corrections and repeated coverage."""
        now=utc(now)
        boundary=_instant(cutoff(now))
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError('Invalid news batch size')
        cursor=self.db.execute('SELECT cursor FROM news_evidence_config').fetchone()[0]
        rows=self.source.execute("""SELECT id,story,source,identity,fingerprint,observed_at,payload
             FROM observations WHERE id>? ORDER BY id LIMIT ?""",(cursor,limit)).fetchall()
        inserted=0
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for ident,story,source,url,fingerprint,observed,payload in rows:
                seen=_instant(observed)
                if seen>now:
                    break
                if seen<boundary:
                    cursor=ident
                    continue
                item=json.loads(payload)
                if not all(isinstance(x,str) and x.strip() for x in
                           (story,source,url,fingerprint,item.get('title'))) or item.get('status') not in STATUSES:
                    raise ValueError('Incomplete Cronkite evidence')
                clocks={}
                for name in ('published_at','effective_updated_at','source_updated_at'):
                    value=item.get(name)
                    clocks[name]=_iso(_instant(value)) if value else None
                consistent=all(t is None or t<=_iso(seen) for t in clocks.values())
                symbols=item.get('affected_symbols',[])
                scope=item.get('scope',[])
                if not all(isinstance(x,list) and all(isinstance(s,str) for s in x)
                           for x in (symbols,scope)):
                    raise ValueError('Invalid news instrument scope')
                version=_digest([story,_text(item['title']),_text(item.get('excerpt')),
                                 item['status'],item.get('linked_article')])
                # Manual supplied claims are retained, not treated as live news
                # feed detections. Repeated wording from other sources shares
                # a version; changed content/status is only a candidate update.
                record=dict(title=item['title'],source=source,source_name=item.get('source_name'),
                            url=url,source_fingerprint=fingerprint,status=item['status'],
                            relevance_status=item.get('relevance_status'),
                            relevance=item.get('relevance'),freshness=item.get('freshness_status'),
                            affected_symbols=sorted(set(symbols)),scope=sorted(set(scope)),
                            clock_consistent=consistent,**clocks)
                self.db.execute('INSERT INTO news_observations VALUES(?,?,?,?,?,?)',
                                (ident,story,version,_iso(seen),_iso(now),_json(record)))
                cursor=ident
                inserted+=1
            self.db.execute('UPDATE news_evidence_config SET cursor=? WHERE singleton=1',(cursor,))
        return inserted

    def prepare(self,instrument,feed,basis,policy,now,*,limit=256):
        """Freeze each eligible story-version/instrument research window once.

        Scope is explicit affected symbols, plus SPY broad monitored scope for
        candidate stories. Do not assign a company-specific effect from an
        unrelated scope list. Unknown/filtered claims stay in observation history.
        """
        now=utc(now)
        market=_json([instrument,feed,basis])
        row=self.db.execute('SELECT cursor FROM news_stream_cursor WHERE market=?',(market,)).fetchone()
        cursor=row[0] if row else 0
        rows=self.db.execute("""SELECT id,version,seen_at,payload FROM news_observations
                                WHERE id>? ORDER BY id LIMIT ?""",(cursor,limit)).fetchall()
        added=0
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for ident,version,seen,encoded in rows:
                item=json.loads(encoded)
                cursor=ident
                if (item['source']=='manual' or not item['clock_consistent'] or
                    item['relevance_status']!='candidate' or item['freshness']!='fresh' or
                    (instrument not in item['affected_symbols'] and
                     not (instrument=='SPY' and instrument in item['scope']))):
                    continue
                if _instant(seen)<_instant(cutoff(now)):
                    continue
                window=_window(_instant(seen),policy,self.horizon)
                if window is None:
                    continue
                kind,ref,target=window
                ident_key=_digest([version,market,self.horizon])
                result=self.db.execute("""INSERT OR IGNORE INTO news_probes
                    (id,news_id,market,kind,reference_at,target_at,scheduled_at)
                    VALUES(?,?,?,?,?,?,?)""",(ident_key,ident,market,kind,_iso(ref),_iso(target),_iso(now)))
                added+=result.rowcount
            self.db.execute("""INSERT INTO news_stream_cursor VALUES(?,?)
                ON CONFLICT(market) DO UPDATE SET cursor=excluded.cursor""",(market,cursor))
        return added

    def observe(self,bars,now,*,keep_first_on_price_revision=False):
        """Use the same normalized market observations; exact timestamps only."""
        if not bars:
            return 0
        now=utc(now)
        sample=next(iter(bars.values()))
        market=_json([sample.instrument,sample.feed,sample.price_basis])
        stamps={_iso(at):o for at,o in bars.items()}
        if any(not isinstance(o,Observation) or _json([o.instrument,o.feed,o.price_basis])!=market
               or _iso(o.event_at)!=at or utc(o.available_at)>now for at,o in stamps.items()):
            raise ValueError('News study received incompatible or unavailable market evidence')
        first,last=min(stamps),max(stamps)
        completed=0
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            rows=self.db.execute("""SELECT id,kind,reference_at,target_at,reference,target,result
                FROM news_probes WHERE market=? AND
                (reference_at BETWEEN ? AND ? OR target_at BETWEEN ? AND ?)""",
                (market,first,last,first,last)).fetchall()
            for ident,kind,ref_at,target_at,ref_encoded,target_encoded,result in rows:
                old=[ref_encoded,target_encoded]
                evidence=[]
                for at,encoded in zip((ref_at,target_at),old):
                    prior=json.loads(encoded) if encoded else None
                    obs=stamps.get(at)
                    if obs is not None and obs.session_kind==kind:
                        new=obs.record()
                        if prior:
                            if ({k:v for k,v in prior.items() if k!='available_at'}!=
                                {k:v for k,v in new.items() if k!='available_at'}):
                                if not (keep_first_on_price_revision and later_price_revision(prior,new)):
                                    raise ValueError('Conflicting news-study endpoint; reconcile')
                                # Keep the original research observation; the
                                # raw collector retains the revised capture.
                        else:
                            prior=new
                    evidence.append(prior)
                reference,target=evidence
                if result is not None:
                    continue
                if reference is not None and target is not None:
                    if reference['session']!=target['session']:
                        raise ValueError('News window crossed session boundary')
                    avail=max(_instant(reference['available_at']),_instant(target['available_at']))
                    snap=Snapshot(ident,_instant(target_at),max(avail,_instant(target_at)),now)
                    value=endpoint_return(reference['price'],target['price'],'basis_points',snap).value
                    grade=dict(direction='up' if value>0 else 'down' if value<0 else 'unchanged',
                               observed_return_bp=str(value),status='descriptive_only')
                    self.db.execute('UPDATE news_probes SET reference=?,target=?,evaluated_at=?,result=? WHERE id=?',
                        (_json(reference),_json(target),_iso(now),_json(grade),ident))
                    completed+=1
                else:
                    self.db.execute('UPDATE news_probes SET reference=?,target=? WHERE id=?',
                        (_json(reference) if reference is not None else None,
                         _json(target) if target is not None else None,ident))
        return completed

    def prune(self,now):
        """Six-calendar-month maximum for this added evidence; preserve cursors."""
        boundary=_iso(_instant(cutoff(utc(now))))
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('DELETE FROM news_probes WHERE news_id IN (SELECT id FROM news_observations WHERE seen_at<?)',(boundary,))
            self.db.execute('DELETE FROM news_observations WHERE seen_at<?',(boundary,))


def daily_news_summary(db,day,cutoff_at):
    """As-of descriptive research coverage; no inferred news causation."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_observations'").fetchone():
        return None
    from datetime import time
    midnight=datetime.combine(day,time.min,ET)
    start,end=_iso(midnight),_iso(cutoff_at)
    counts=db.execute("""SELECT COUNT(*),COUNT(DISTINCT story),COUNT(DISTINCT version)
       FROM news_observations WHERE seen_at>=? AND seen_at<=? AND ingested_at<=?""",(start,end,end)).fetchone()
    pending,completed,up,down,unchanged=0,0,0,0,0
    for result,when in db.execute("""SELECT p.result,p.evaluated_at FROM news_probes p
            JOIN news_observations n ON n.id=p.news_id
            WHERE n.seen_at>=? AND n.seen_at<=? AND p.scheduled_at<=?""",(start,end,end)):
        if result is None or when>end:
            pending+=1
        else:
            completed+=1
            direction=json.loads(result)['direction']
            up+=int(direction=='up')
            down+=int(direction=='down')
            unchanged+=int(direction=='unchanged')
    prior=db.execute("""SELECT COUNT(*) FROM news_probes p JOIN news_observations n ON n.id=p.news_id
           WHERE n.seen_at<? AND p.evaluated_at BETWEEN ? AND ?""",(start,start,end)).fetchone()[0]
    return dict(observations=counts[0],stories=counts[1],versions=counts[2],completed=completed,
                pending=pending,up=up,down=down,unchanged=unchanged,prior_completed=prior,
                causal_effect_established=False)
