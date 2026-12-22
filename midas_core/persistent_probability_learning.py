"""Ben's durable outcome-to-Pi feedback, in the prospective evidence database.

No provider calls, trading, or model promotion. Session ordinals must be
verified exchange-session ordinals, shared by all instruments in this ledger.
"""
from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json

from midas_core.probability_learning import (
    Forecast, LearningKey, estimate_counts, outcome_contribution,
)
from midas_core.prospective_outcome_ledger import (
    Observation, ProspectiveLedger, _iso, _json, _market,
)
from midas_core.pythagoras import utc


def _profile(key):
    if not isinstance(key, LearningKey) or not 1 <= key.window_sessions <= 90:
        raise ValueError('Expected bounded, versioned learning profile')
    return _json(asdict(key))


def _forecast(saved):
    return Forecast(LearningKey(**saved['key']), saved['session'],
                    datetime.fromisoformat(saved['reference_at']),
                    datetime.fromisoformat(saved['decision_at']),
                    datetime.fromisoformat(saved['target_at']), saved['n'],
                    tuple(saved['probabilities']) if saved['probabilities'] is not None else None,
                    saved['mean_abs_bp'])


class PersistentLearning:
    """Update model buckets and outcome cursor in one SQLite transaction.

    Use one authorized common session clock per ledger. The learner stores
    only per-profile, per-session counts and Decimal magnitudes, not another
    copy of raw observations. At most window_sessions rows per profile.
    """
    def __init__(self, ledger):
        if not isinstance(ledger, ProspectiveLedger):
            raise ValueError('Expected prospective evidence ledger')
        self.ledger, self.db = ledger, ledger.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS probability_checkpoint (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                session INTEGER NOT NULL, cursor INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS probability_buckets (
                profile TEXT NOT NULL, session INTEGER NOT NULL,
                window_sessions INTEGER NOT NULL,
                counts TEXT NOT NULL, magnitudes TEXT NOT NULL,
                PRIMARY KEY(profile,session));
        """)

    def _checkpoint(self):
        return self.db.execute(
            'SELECT session,cursor FROM probability_checkpoint WHERE singleton=1'
        ).fetchone() or (-1,0)

    def _add(self, profile, session, window, return_bp):
        row = self.db.execute('SELECT counts,magnitudes FROM probability_buckets WHERE profile=? AND session=?',
                              (profile, session)).fetchone()
        counts = json.loads(row[0]) if row else [0,0,0]
        magnitudes = [Decimal(x) for x in json.loads(row[1])] if row else [Decimal(0)]*3
        direction, magnitude = outcome_contribution(return_bp)
        counts[direction] += 1
        magnitudes[direction] += magnitude
        self.db.execute("""
            INSERT INTO probability_buckets VALUES (?,?,?,?,?)
            ON CONFLICT(profile,session) DO UPDATE SET counts=excluded.counts,magnitudes=excluded.magnitudes
            """, (profile,session,window,_json(counts),_json([str(v) for v in magnitudes])))

    def _consume(self, session, limit, now):
        if type(session) is not int or session < 0 or type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError('Invalid verified session or batch limit')
        previous, cursor = self._checkpoint()
        if session < previous:
            raise ValueError('Learning session cannot move backward')
        if session != previous:
            self.db.execute('DELETE FROM probability_buckets WHERE session < ?-window_sessions+1',
                            (session,))
        rows = self.ledger.outcomes_since(cursor,limit=limit)
        learned = expired = 0
        for event in rows:
            saved = event['forecast']
            key = LearningKey(**saved['key'])
            profile = _profile(key)
            origin = saved['session']
            if (event['provenance'] != self.ledger.provenance or
                    type(origin) is not int or origin < 0 or origin > session or
                    datetime.fromisoformat(event['evaluated_at']) > now):
                raise ValueError('Outcome outside verified learning clock')
            if origin < session-key.window_sessions+1:
                # Ben retains the historical grade; Pi must not resurrect expired evidence.
                expired += 1
            else:
                self._add(profile,origin,key.window_sessions,event['observed_return_bp'])
                learned += 1
            cursor = event['sequence']
        self.db.execute("""
            INSERT INTO probability_checkpoint VALUES (1,?,?)
            ON CONFLICT(singleton) DO UPDATE SET session=excluded.session,cursor=excluded.cursor
            """,(session,cursor))
        more = self.db.execute('SELECT 1 FROM outcomes WHERE sequence>? LIMIT 1',(cursor,)).fetchone() is not None
        return dict(session=session,cursor=cursor,learned=learned,expired=expired,more=more)

    def learn(self, session, *, limit=1000):
        """Advance and apply available outcomes once, including abstentions."""
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            return self._consume(session,limit,self.ledger._now())

    def _estimate(self, key):
        profile = _profile(key)
        counts, magnitudes = [0,0,0], [Decimal(0)]*3
        for c,m in self.db.execute('SELECT counts,magnitudes FROM probability_buckets WHERE profile=?',
                                   (profile,)):
            for i,(n,v) in enumerate(zip(json.loads(c),json.loads(m))):
                counts[i] += n
                magnitudes[i] += Decimal(v)
        return estimate_counts(counts,magnitudes)

    def estimate(self, key):
        """Current committed checkpoint only; no retrospective as-of claim."""
        return self._estimate(key)

    def issue_many(self, keys, reference, *, limit=1000):
        """Freeze a bounded same-market/horizon candidate cohort atomically.

        All candidates use one processing clock and one consumed evidence cursor.
        A retry returns the original cohort. A partial prior cohort cannot be
        supplemented with a different information cutoff and called comparable.
        No new market requests, trading authority, or candidate selection.
        """
        keys=tuple(keys)
        if not 1<=len(keys)<=64:
            raise ValueError('Expected bounded candidate cohort')
        for key in keys:
            _profile(key)
        if (len(set(keys))!=len(keys) or not isinstance(reference,Observation)
                or any(_market(k)!=_market(reference) or k.horizon_minutes!=keys[0].horizon_minutes
                       for k in keys)):
            raise ValueError('Expected distinct same-market, same-horizon profiles')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            now=self.ledger._now()
            ref=utc(reference.event_at)
            if utc(reference.available_at)>now:
                raise ValueError('Reference not yet available')
            target=ref+timedelta(minutes=keys[0].horizon_minutes)
            existing=[]
            for key in keys:
                identity=sha256(_json([asdict(key),reference.session,_iso(target)]).encode()).hexdigest()
                prior=self.db.execute('SELECT payload FROM forecasts WHERE id=?',(identity,)).fetchone()
                if prior:
                    saved=json.loads(prior[0])
                    if saved['reference']!=reference.record():
                        raise ValueError('Reference conflicts with preserved forecast')
                    existing.append(dict(forecast_id=identity,forecast=_forecast(saved)))
            if existing:
                if len(existing)!=len(keys):
                    raise ValueError('Partial prior cohort; do not reconstruct historical comparisons')
                return dict(status='already_recorded',forecasts=existing)
            if now>=target:
                raise ValueError('Cannot issue after target')
            result=self._consume(reference.session,limit,now)
            if result['more']:
                return dict(status='catching_up',forecasts=[],**result)
            forecasts=[]
            for key in keys:
                e=self._estimate(key)
                f=Forecast(key,reference.session,ref,now,target,e['n'],
                           tuple(e['probabilities'].values()) if e['n'] else None,e['mean_abs_bp'])
                ident=self.ledger._record_forecast(f,reference,now=now)
                forecasts.append(dict(forecast_id=ident,forecast=f))
            return dict(status='issued',forecasts=forecasts,**result)

    def issue(self, key, reference, *, limit=1000):
        """Preserve the single-profile API using the shared atomic cohort path."""
        result=self.issue_many((key,),reference,limit=limit)
        forecasts=result.pop('forecasts')
        if forecasts:
            result.update(forecasts[0])
        return result
