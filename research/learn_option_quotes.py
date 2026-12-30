"""Prequential sampled option-price research, not fills or a trading policy.

Uses the installed DBN decoder and existing two-sided movement definition.
The gross-positive target is an UPPER BOUND on net profitability for any
nonnegative costs. Actual fees, slippage and operating costs are NOT zeroed.
Each exact contract learns only from its own earlier completed quote pairs.
"""
import argparse
from collections import defaultdict,namedtuple
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re

from midas_core.trade_pattern_research import movement
from midas_core.session_calendar import session_hours

Quote=namedtuple('Quote','at bid ask')
MINUTE=60_000_000_000
VERSION='option-quote-prequential.v1'


def metric():
    return dict(n=0,positive=0,gross_sum=0.,brier=0.,baseline_brier=0.)


def analyze(streams):
    """Integer-nanounit quotes; exact 60-second cadence only, no interpolation."""
    totals=defaultdict(metric);patterns=defaultdict(metric);gaps=0
    for identity,quotes in streams.items():
        base=[0,0];counts=defaultdict(lambda:[0,0]);history='';previous=None;pending=None
        for q in quotes:
            if previous is not None and q.at<=previous.at:raise ValueError('Unordered exact-contract quotes')
            contiguous=previous is not None and q.at-previous.at==MINUTE
            if contiguous:
                gross=(q.bid-previous.ask)/1e9*100  # standard-contract scenario, not a fill
                win=int(gross>0)
                m=totals['all_pairs'];m['n']+=1;m['positive']+=win;m['gross_sum']+=gross
                band='premium_at_most_10_before_costs' if previous.ask*100<=10_000_000_000 else 'premium_above_10_before_costs'
                m=totals[band];m['n']+=1;m['positive']+=win;m['gross_sum']+=gross
                if pending is not None:
                    for length,key,p,p0 in pending:
                        if p is not None and p0 is not None:
                            m=totals[f'length_{length}'];m['n']+=1;m['positive']+=win
                            m['gross_sum']+=gross;m['brier']+=(p-win)**2;m['baseline_brier']+=(p0-win)**2
                        c=counts[(length,key)];c[0]+=1;c[1]+=win
                        m=patterns[f'{length}:{key}'];m['n']+=1;m['positive']+=win;m['gross_sum']+=gross
                base[0]+=1;base[1]+=win
                history=(history+movement(previous,q))[-3:]
            else:
                if previous is not None:gaps+=1
                history=''
            # Forecast after current observations/settled outcomes, before next quote.
            pending=[]
            for length in (1,2,3):
                if len(history)<length:continue
                key=history[-length:];c=counts[(length,key)]
                pending.append((length,key,c[1]/c[0] if c[0] else None,base[1]/base[0] if base[0] else None))
            previous=q
    return dict(totals=dict(totals),patterns=dict(patterns),sequence_gaps=gaps,contracts=len(streams))


def read_day(directory):
    import databento_dbn as dbn
    manifest=json.loads((directory/'manifest.json').read_text())
    metadata=json.loads((directory/'metadata.json').read_text());query=metadata['query']
    if query['dataset']!='OPRA.PILLAR' or query['schema']!='cbbo-1m':raise ValueError('Wrong source schema')
    entries={e['filename']:e for e in manifest['files']}
    datafiles=[directory/n for n in entries if n.endswith('.dbn.zst')]
    if len(datafiles)!=1:raise ValueError('Expected daily bounded file')
    file=datafiles[0];raw=file.read_bytes();entry=entries[file.name]
    if len(raw)!=entry['size'] or 'sha256:'+hashlib.sha256(raw).hexdigest()!=entry['hash']:raise ValueError('Manifest mismatch')
    decoder=dbn.DBNDecoder(compression=dbn.Compression.ZSTD)
    records=decoder.write_and_decode(raw)
    if decoder.buffer():raise ValueError('Undecoded source bytes')
    meta=next(r for r in records if isinstance(r,dbn.Metadata))
    day=datetime.fromtimestamp(meta.start/1e9,timezone.utc).date();bounds=session_hours(day)
    if bounds is None:raise ValueError('Unexpected non-session file')
    opening,closing=(int(t.timestamp())*1_000_000_000 for t in bounds)
    identities={}
    for symbol,intervals in meta.mappings.items():
        match=re.fullmatch(r'SPY\s*(\d{6})([CP])(\d{8})',symbol)
        if not match or match[1]!=day.strftime('%y%m%d'):raise ValueError('Non-same-day SPY mapping')
        for interval in intervals:
            if interval['start_date']<=day<interval['end_date']:
                ident=int(interval['symbol'])
                if ident in identities and identities[ident]!=symbol:raise ValueError('Ambiguous contract mapping')
                identities[ident]=symbol
    streams=defaultdict(list);rejected=defaultdict(int);last_time={}
    for r in records:
        if isinstance(r,dbn.Metadata):continue
        if not isinstance(r,dbn.CBBOMsg):raise ValueError('Unexpected record type')
        if r.instrument_id not in identities:raise ValueError('Unknown instrument')
        if not opening<r.ts_recv<=closing:rejected['outside_regular_interval']+=1;continue
        if r.ts_recv%MINUTE:raise ValueError('Off-grid interval end')
        if r.ts_recv<=last_time.get(r.instrument_id,-1):raise ValueError('Duplicate or unordered interval')
        last_time[r.instrument_id]=r.ts_recv
        level=r.levels[0]
        if r.flags&(dbn.F_BAD_TS_RECV|dbn.F_MAYBE_BAD_BOOK):rejected['flagged_quality']+=1;continue
        if not 0<level.bid_px<=level.ask_px<dbn.UNDEF_PRICE or not level.bid_sz or not level.ask_sz:
            rejected['invalid_quote']+=1;continue
        streams[identities[r.instrument_id]].append(Quote(r.ts_recv,level.bid_px,level.ask_px))
    return day,streams,dict(rejected),entry['hash']


def run(root,output,limit=None):
    jobs=[]
    for p in root.glob('*/metadata.json'):
        q=json.loads(p.read_text())['query'];jobs.append((q['start'],p.parent))
    jobs=sorted(jobs)[:limit];output.mkdir(parents=True,exist_ok=True)
    aggregate=defaultdict(metric);days=[];rejections=defaultdict(int)
    for _,directory in jobs:
        day,streams,rejected,digest=read_day(directory);result=analyze(streams)
        for reason,n in rejected.items():rejections[reason]+=n
        for label,m in result['totals'].items():
            for key,value in m.items():aggregate[label][key]+=value
        record=dict(day=day.isoformat(),source_sha256=digest,rejected=rejected,**result)
        (output/(day.isoformat()+'.json')).write_text(json.dumps(record,sort_keys=True),encoding='utf-8')
        days.append(dict(day=day.isoformat(),contracts=result['contracts'],pairs=result['totals'].get('all_pairs',{}).get('n',0)))
        print(json.dumps(days[-1]),flush=True)
    summary=dict(version=VERSION,days=days,metrics={},rejected=dict(rejections),actual_fills=False,
        net_profit_probability=False,cost_basis='gross before all charges; positive rate is a net-profit upper bound only',
        timing='CBBO interval end as historical availability proxy; actual receipt and within-minute quote age unknown',
        adaptive_change='none; no rule promotion or runtime modification')
    for label,m in aggregate.items():
        n=m['n'];summary['metrics'][label]=dict(**m,positive_fraction=m['positive']/n if n else None,
            mean_gross_standard_contract=m['gross_sum']/n if n else None,
            mean_brier=m['brier']/n if n and label.startswith('length_') else None,
            matched_baseline_brier=m['baseline_brier']/n if n and label.startswith('length_') else None)
    (output/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--limit',type=int);a=p.parse_args();run(a.root,a.output,a.limit)
