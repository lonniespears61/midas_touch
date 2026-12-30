"""Read-only matched evaluation of the existing immutable directional forecasts."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from midas_core.session_calendar import ET


def evaluate(source,cutoff):
    pairs=defaultdict(dict)
    with closing(sqlite3.connect(Path(source).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute('SELECT f.id,f.payload,o.payload FROM forecasts f JOIN outcomes o ON o.forecast_id=f.id WHERE f.recorded_at<? AND o.evaluated_at<? ORDER BY f.target_at,f.id',(cutoff,cutoff))
        for fid,fp,op in rows:
            f,o=json.loads(fp),json.loads(op)
            if o['status']!='scored':continue
            key=f['key'];method=key['method']
            if not method.startswith(('lookback=0;','lookback=1;')):continue
            label='pooled' if method.startswith('lookback=0;') else 'one_move'
            truth=('up','down','unchanged').index(o['direction'])
            score=sum((x-int(i==truth))**2 for i,x in enumerate(f['probabilities']))
            if abs(score-o['brier'])>1e-10:raise ValueError('Stored score mismatch')
            if not (f['reference']['available_at']<=f['decision_at']<f['target_at']
                    and o['target_observation']['event_at']==f['target_at']
                    and o['target_observation']['available_at']<=o['evaluated_at']):
                raise ValueError('Invalid causal clocks')
            ident=(key['instrument'],key['feed'],key['price_basis'],key['session_kind'],
                   key['horizon_minutes'],key['window_sessions'],f['session'],f['target_at'])
            if label in pairs[ident]:raise ValueError('Duplicate profile in pair')
            pairs[ident][label]=dict(id=fid,brier=score,prior_support=f['n'],
                direction=o['direction'],probabilities=f['probabilities'],
                reference=f['reference']['observation_id'],target=o['target_observation']['observation_id'])
    matched=[];excluded=defaultdict(int)
    for key,p in pairs.items():
        if set(p)!={'pooled','one_move'}:
            excluded['missing_scored_comparator']+=1;continue
        a,b=p['pooled'],p['one_move']
        if (a['reference'],a['target'])!=(b['reference'],b['target']):
            excluded['different_observations']+=1;continue
        day=datetime.fromisoformat(key[-1]).astimezone(ET).date().isoformat()
        matched.append(dict(day=day,session_kind=key[3],target_at=key[-1],**p,difference=b['brier']-a['brier']))
    def metrics(rows):
        return dict(pairs=len(rows),pooled_brier=sum(r['pooled']['brier'] for r in rows)/len(rows),
            one_move_brier=sum(r['one_move']['brier'] for r in rows)/len(rows),
            mean_difference=sum(r['difference'] for r in rows)/len(rows)) if rows else dict(pairs=0)
    daily=defaultdict(list)
    for r in matched:daily[r['day']].append(r)
    evidence=json.dumps(matched,sort_keys=True).encode()
    summary=dict(version='paired-prequential-one-move.v1',cutoff=cutoff,
        created_at=datetime.now(timezone.utc).isoformat(),**metrics(matched),
        days=[dict(day=d,**metrics(v)) for d,v in sorted(daily.items())],
        excluded=dict(excluded),
        session_kinds=[dict(session_kind=k,**metrics([r for r in matched if r['session_kind']==k]))
                       for k in sorted({r['session_kind'] for r in matched})],
        evidence_sha256=hashlib.sha256(evidence).hexdigest(),actual_fills=False,
        net_profit_probability=False,change='none; preserve original forecasts and parameters',
        limitation='Descriptive matched actual forecasts; overlapping targets and few sessions limit inference.')
    return summary,evidence


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('--cutoff',required=True)
    a=p.parse_args();s,e=evaluate(a.source,a.cutoff);a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'paired-directional-evidence.json').write_bytes(e)
    (a.output/'paired-directional-summary.json').write_text(json.dumps(s,indent=2),encoding='utf-8')
    print(json.dumps(s),flush=True)
