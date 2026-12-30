"""Prospective matched news experiment using the existing Pi/Ben ledger.

No provider calls, orders, publication-time proxies, or model promotion.
Caller must verify source-health coverage and authorized minute observations.
"""
from dataclasses import asdict
from datetime import date, timedelta
from hashlib import sha256
import json
import sqlite3
from math import sqrt
from statistics import mean

from midas_core.market_learning_bridge import _ordinals
from midas_core.persistent_probability_learning import PersistentLearning
from midas_core.probability_learning import Forecast, LearningKey, score_forecast
from midas_core.prospective_outcome_ledger import Observation, ProspectiveLedger, _iso, _json, _market, _price
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET, session_hours

MINUTE = timedelta(minutes=1)
HORIZON = 15
WINDOW = 20
MIN_EFFECT = .10
MIN_DAYS = 161  # pilot-based planning floor, not proof of power under dependence
MIN_COVERAGE = .90
LAG = 5


def _digest(value):
    return sha256(_json(value).encode()).hexdigest()


def _slots(day):
    bounds = session_hours(day)
    if not bounds:
        return []
    opening, close = map(utc, bounds)
    ref = opening + 2 * MINUTE
    result = []
    while ref + HORIZON * MINUTE <= close:
        result.append(ref)
        ref += HORIZON * MINUTE
    return result


def _days(first, last):
    if not isinstance(first, date) or not isinstance(last, date) or not 0 <= (last-first).days <= 365:
        raise ValueError('Expected bounded, ordered research dates')
    return [first + timedelta(days=i) for i in range((last-first).days+1)
            if session_hours(first+timedelta(days=i))]


def _uncertainty(day_values):
    """Equal weight per exchange session; Bartlett HAC on actual ordinal gaps.

    A missing session is not silently treated as adjacent or as a zero return.
    Five-session lag is fixed before scoring; longer dependence remains possible.
    """
    n = len(day_values)
    if n < 2:
        return None
    center = mean(day_values.values())
    residual = {k: v-center for k,v in day_values.items()}
    gamma0 = sum(v*v for v in residual.values()) / n
    longrun = gamma0
    for lag in range(1,LAG+1):
        gamma = sum(v*residual.get(k-lag,0) for k,v in residual.items())/n
        longrun += 2*(1-lag/(LAG+1))*gamma
    # Never claim more independent information than observed days.
    # Degenerate variance cannot establish uncertainty.
    if gamma0 <= 0:
        return None
    longrun = max(gamma0,longrun)
    se = sqrt(longrun/(n-1))
    return dict(se=se, lower=center-1.96*se, upper=center+1.96*se,
                effective_days=min(float(n), n*gamma0/longrun), lag_sessions=LAG)


class MatchedNewsExperiment:
    """One precommitted SPY regular-session comparison per private ledger.

    Same preceding one-minute movement, reference, horizon, decision clock and
    rolling window for both candidates. Only difference: observed event vs
    verified covered-no-event context. Unknown coverage never means no news.
    The learner uses the same matched eligible samples for both candidates.
    """
    def __init__(self, ledger, *, feed, basis, start, evaluation_start, end, scope):
        if not isinstance(ledger,ProspectiveLedger):
            raise ValueError('Expected existing prospective ledger')
        if not all(isinstance(x,str) and x.strip() for x in (feed,basis,scope)):
            raise ValueError('Verified market identity and source-coverage scope required')
        days = _days(start,end)
        if evaluation_start not in days or start not in days or end not in days or evaluation_start <= start:
            raise ValueError('Predeclare distinct training and evaluation sessions')
        self.ledger,self.db = ledger,ledger.db
        self.learning = PersistentLearning(ledger)
        self.market = ('SPY',feed,basis,'regular')
        self.scope = scope
        self.start,self.evaluation_start,self.end = start,evaluation_start,end
        self.config = dict(market=self.market,scope=scope,start=start.isoformat(),
                           evaluation_start=evaluation_start.isoformat(),end=end.isoformat(),
                           horizon=HORIZON,window=WINDOW,min_effect=MIN_EFFECT,
                           min_days=MIN_DAYS,min_coverage=MIN_COVERAGE,lag=LAG,
                           method='preceding-minute-sign+binary-covered-news.v1')
        self.plan = _digest(self.config)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS matched_news_plan (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                config TEXT NOT NULL, registered_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS matched_news_pairs (
                reference_at TEXT PRIMARY KEY, session INTEGER NOT NULL,
                market_id TEXT NOT NULL REFERENCES forecasts(id),
                news_id TEXT NOT NULL REFERENCES forecasts(id),
                evidence TEXT NOT NULL);
        """)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            now = self.ledger._now()
            saved = self.db.execute('SELECT config FROM matched_news_plan WHERE singleton=1').fetchone()
            if saved:
                if saved[0]!=_json(self.config):
                    raise ValueError('Frozen research plan cannot be changed')
            else:
                if now >= _slots(start)[0]:
                    raise ValueError('Register before the first planned decision')
                self.db.execute('INSERT INTO matched_news_plan VALUES(1,?,?)',
                                (_json(self.config),_iso(now)))

    def _event_versions(self, start, through, now):
        # Require the existing ingested journal even for covered-no-event slots;
        # verify completeness of the named relevant versions in the covered
        # interval as known at decision time, not just caller-selected stories.
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_observations'").fetchone():
            raise ValueError('No existing Cronkite observation evidence')
        rows = self.db.execute("""
            SELECT id,version,seen_at,ingested_at,payload FROM news_observations
            WHERE seen_at>? AND seen_at<=? AND ingested_at<=? ORDER BY id LIMIT 10001
        """,(_iso(start),_iso(through),_iso(now))).fetchall()
        if len(rows)>10000:
            raise ValueError('Unbounded news context')
        versions = {}
        sources = set()
        for ident,version,seen,ingested,encoded in rows:
            item = json.loads(encoded)
            if (item.get('source')!='manual' and item.get('clock_consistent') is True
                and item.get('relevance_status')=='candidate' and item.get('freshness')=='fresh'
                and ('SPY' in item.get('affected_symbols',[]) or 'SPY' in item.get('scope',[]))):
                versions.setdefault(version,ident)
                sources.add(item['source'])
        return versions, sources

    def _recorded_context(self, adapter, previous, reference, now):
        """Use the existing Cronkite health reader at the frozen decision clock.

        Both event and no-recorded-event samples must have healthy coverage.
        An unfinished poll, journal backlog or out-of-scope relevant source
        cannot certify either population. Only the monitored recorded scope
        is certified, not all news in the world.
        """
        from midas_core.cronkite_trigger_context import CronkiteTriggerContext
        if (not isinstance(adapter, CronkiteTriggerContext)
                or adapter.evidence.ledger is not self.ledger
                or adapter.scope != self.scope):
            raise ValueError('Expected verified same-ledger Cronkite coverage scope')
        start = utc(previous.event_at)
        source = adapter.source
        cursor = self.db.execute(
            'SELECT cursor FROM news_evidence_config WHERE singleton=1').fetchone()[0]
        def pending():
            return source.execute('SELECT 1 FROM observations WHERE id>? LIMIT 1',
                                  (cursor,)).fetchone() is not None
        try:
            if pending():
                return None
            health, receipts = adapter._health(start, now)
            if health != 'recent_success':
                return None
            versions, sources = self._event_versions(start, now, now)
            if not sources <= adapter.sources.keys() or pending():
                return None
        except sqlite3.Error:
            # No valid coverage proof; never issue a no-event pair from it.
            return None
        ids = sorted(versions.values())
        if len(ids) > 256:
            return None
        coverage_id = _digest(['matched-recorded-coverage.v1', self.scope,
                               _iso(start), _iso(now), cursor, ids, receipts])
        return dict(scope=self.scope, coverage_id=coverage_id, start=start,
                    through=now, available_at=now, event_ids=ids,
                    recorded_health=dict(version='matched-recorded-coverage.v1',
                                         cursor=cursor, receipts=receipts))

    def _context(self, context, previous, reference, now):
        # External verifier must establish source health for the entire scope;
        # a successful poll or an empty journal alone is not coverage.
        if context is None:
            return None
        if not isinstance(context,dict) or context.get('scope')!=self.scope:
            raise ValueError('Mismatched coverage scope')
        required = ('coverage_id','start','through','available_at','event_ids')
        if any(k not in context for k in required):
            raise ValueError('Incomplete coverage evidence')
        cid = context['coverage_id']
        if not isinstance(cid,str) or not cid.strip():
            raise ValueError('Retain verified coverage evidence identifier')
        start,through,available = (utc(context[k]) for k in ('start','through','available_at'))
        if not start <= utc(previous.event_at) < utc(reference.event_at) <= through <= available <= now:
            raise ValueError('Coverage incomplete or not yet available')
        ids = context['event_ids']
        if not isinstance(ids,(list,tuple)) or len(ids)>256 or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):
            raise ValueError('Expected bounded distinct Cronkite observation IDs')
        versions, _ = self._event_versions(previous.event_at, through, now)
        if sorted(ids)!=sorted(versions.values()):
            raise ValueError('Context omits or misidentifies known relevant story versions')
        return dict(scope=self.scope,coverage_id=cid,start=_iso(start),through=_iso(through),
                    available_at=_iso(available),event_ids=sorted(ids),
                    state='event' if ids else 'covered_no_event')

    def issue(self, previous, reference, context=None, *, limit=1000,
              recorded_coverage=None):
        """Atomically freeze a pair before the target, or explicitly skip.

        Supply a trusted explicit context or the existing Cronkite coverage
        reader. The latter is evaluated inside the same decision transaction.
        Repeat delivery never overwrites the pair.
        """
        if context is not None and recorded_coverage is not None:
            raise ValueError('Choose one coverage input')
        if not all(isinstance(o,Observation) and _market(o)==self.market for o in (previous,reference)):
            raise ValueError('Expected identical verified SPY regular market')
        ref=utc(reference.event_at)
        day=ref.astimezone(ET).date()
        if (not self.start<=day<=self.end or ref not in _slots(day)
            or reference.session!=_ordinals()[day] or previous.session!=reference.session
            or utc(previous.event_at)!=ref-MINUTE):
            raise ValueError('Not a predeclared eligible contiguous reference')
        target=ref+HORIZON*MINUTE
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            now=self.ledger._now()
            prior=self.db.execute('SELECT market_id,news_id,evidence FROM matched_news_pairs WHERE reference_at=?',(_iso(ref),)).fetchone()
            if prior:
                old=json.loads(prior[2])
                if old['previous']!=previous.record() or old['reference']!=reference.record():
                    raise ValueError('Conflicting retry; original pair immutable')
                return dict(status='already_recorded',market_id=prior[0],news_id=prior[1])
            if not ref<=now<ref+MINUTE or any(utc(o.available_at)>now for o in (previous,reference)):
                raise ValueError('Cannot create stale, future or retrospective forecast')
            if recorded_coverage is not None:
                context=self._recorded_context(recorded_coverage,previous,reference,now)
            evidence=self._context(context,previous,reference,now)
            if evidence is None:
                return dict(status='unknown_news_coverage')
            if recorded_coverage is not None:
                evidence['recorded_health']=context['recorded_health']
            consumed=self.learning._consume(reference.session,limit,now)
            if consumed['more']:
                return dict(status='catching_up')
            delta=_price(reference.price)-_price(previous.price)
            pattern='up' if delta>0 else 'down' if delta<0 else 'unchanged'
            ids=[]
            for feature in ('market', 'news:'+evidence['state']):
                key=LearningKey(*self.market, 'matched-news.v1:'+self.plan+':'+pattern+':'+feature,HORIZON,WINDOW)
                e=self.learning._estimate(key)
                f=Forecast(key,reference.session,ref,now,target,e['n'],
                           tuple(e['probabilities'].values()) if e['n'] else None,e['mean_abs_bp'])
                ids.append(self.ledger._record_forecast(f,reference,now=now))
            evidence.update(previous=previous.record(),reference=reference.record())
            self.db.execute('INSERT INTO matched_news_pairs VALUES(?,?,?,?,?)',
                            (_iso(ref),reference.session,*ids,_json(evidence)))
            return dict(status='issued',market_id=ids[0],news_id=ids[1])

    def report(self, *, as_of):
        """Read immutable paired outcomes as of a cutoff; never adjust weights."""
        now=utc(as_of)
        if now>utc(self.ledger.clock()):
            raise ValueError('Cannot report future outcomes')
        stamp=_iso(now)
        days=_days(self.evaluation_start,self.end)
        planned=sum(ref+HORIZON*MINUTE<=now for d in days for ref in _slots(d))
        start=_iso(_slots(self.evaluation_start)[0])
        end=_iso(_slots(self.end)[-1])
        rows=self.db.execute("""
            SELECT p.session,p.reference_at,p.evidence,f.payload,g.payload,
                   a.payload,b.payload,f.recorded_at,g.recorded_at
            FROM matched_news_pairs p
            JOIN forecasts f ON f.id=p.market_id JOIN forecasts g ON g.id=p.news_id
            LEFT JOIN outcomes a ON a.forecast_id=f.id AND a.evaluated_at<=?
            LEFT JOIN outcomes b ON b.forecast_id=g.id AND b.evaluated_at<=?
            WHERE p.reference_at BETWEEN ? AND ? AND f.recorded_at<=? AND g.recorded_at<=?
            ORDER BY p.reference_at
        """,(stamp,stamp,start,end,stamp,stamp)).fetchall()
        issued=pending=abstained=0
        losses={}
        by_state={'event':0,'covered_no_event':0}
        for session,reference,evidence,fp,gp,ap,bp,recorded_a,recorded_b in rows:
            f,g=json.loads(fp),json.loads(gp)
            if f['target_at']>stamp:
                continue
            issued+=1
            if (recorded_a!=recorded_b or f['decision_at']!=g['decision_at']
                or f['reference']!=g['reference'] or f['target_at']!=g['target_at']):
                raise ValueError('Incompatible paired forecasts')
            if not ap or not bp:
                pending+=1
                continue
            a,b=json.loads(ap),json.loads(bp)
            if (a['target_observation']!=b['target_observation'] or
                a['observed_return_bp']!=b['observed_return_bp']):
                raise ValueError('Incompatible paired outcomes')
            if a['brier'] is None or b['brier'] is None:
                abstained+=1
                continue
            losses.setdefault(session,[]).append((a['brier'],b['brier']))
            by_state[json.loads(evidence)['state']]+=1
        matched=sum(len(v) for v in losses.values())
        day_values={k:mean(a-b for a,b in v) for k,v in losses.items()}
        baseline=mean(mean(a for a,b in v) for v in losses.values()) if losses else None
        news=mean(mean(b for a,b in v) for v in losses.values()) if losses else None
        improvement=mean(day_values.values()) if day_values else None
        u=_uncertainty(day_values)
        coverage=matched/planned if planned else 0
        finished=now>=_slots(self.end)[-1]+HORIZON*MINUTE
        criteria_met=bool(finished and u and u['effective_days']>=MIN_DAYS and coverage>=MIN_COVERAGE
                          and all(by_state.values()) and improvement>=MIN_EFFECT and u['lower']>0)
        return dict(provenance=self.ledger.provenance,plan=self.plan,planned=planned,
                    issued=issued,missing=planned-issued,pending=pending,abstained=abstained,
                    matched=matched,matched_coverage=coverage,matched_days=len(losses),
                    matched_by_news_state=by_state,market_brier=baseline,news_brier=news,
                    improvement=improvement,uncertainty=u,evaluation_finished=finished,
                    exploratory_criteria_met=criteria_met,independently_validated=False,
                    order_authorized=False)
